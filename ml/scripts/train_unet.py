"""Train / evaluate the Landslide4Sense U-Net (13 bands: B10 cirrus dropped).

GPU (Colab/Kaggle, full data, see notebooks/unet_landslide4sense.ipynb):
  python ml/scripts/train_unet.py --data /content/TrainData --epochs 40 --batch 16
CPU smoke test (small sample from fetch_l4s_sample.py):
  python ml/scripts/train_unet.py --data data/raw/l4s_sample --epochs 2 --batch 4 --tag smoke

Only the Landslide4Sense *training* split has public masks, so we split it
chunk-wise (50 consecutive patch ids per chunk) into 70/15/15 train/val/test.
The probability threshold is chosen on validation, then applied once to test.
Writes models/unet_l4s[_tag].pt and results/unet_metrics[_tag].json.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import torch
from torch.utils.data import DataLoader

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lsg.unet import L4S, BCEDice, UNet, band_stats, confusion, list_pairs, read_img, read_mask, scores, split_pairs  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
THRESHOLDS = [round(t, 2) for t in np.arange(0.2, 0.81, 0.05)]


@torch.no_grad()
def evaluate(model, loader, device) -> dict[float, np.ndarray]:
    model.eval()
    conf = {t: np.zeros(3, dtype="int64") for t in THRESHOLDS}
    for x, y in loader:
        p = torch.sigmoid(model(x.to(device))).cpu().numpy()
        for t in THRESHOLDS:
            conf[t] += confusion(p, y.numpy(), t)
    return conf


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--epochs", type=int, default=40)
    ap.add_argument("--batch", type=int, default=16)
    ap.add_argument("--lr", type=float, default=1e-3)
    ap.add_argument("--base", type=int, default=32)
    ap.add_argument("--tag", default="")
    ap.add_argument("--workers", type=int, default=2)
    a = ap.parse_args()
    torch.manual_seed(42); np.random.seed(42)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    pairs = list_pairs(Path(a.data))
    if len(pairs) < 10:
        raise SystemExit(f"only {len(pairs)} image/mask pairs found in {a.data}")
    tr, va, te = split_pairs(pairs)
    print(f"device {device}; pairs {len(pairs)}: train {len(tr)} val {len(va)} test {len(te)}", flush=True)
    mean, std = band_stats(tr)
    # per-band percentiles of training imagery: Murree scenes are quantile-matched to these
    sub = [tr[i] for i in np.linspace(0, len(tr) - 1, min(200, len(tr))).astype(int)]
    vals = np.concatenate([read_img(ip).reshape(len(mean), -1)[:, ::7] for ip, _ in sub], axis=1)
    quantiles = np.percentile(vals, np.arange(101), axis=1).T.astype("float32")  # (bands, 101)
    pos = np.mean([read_mask(m).mean() for _, m in tr])
    pos_weight = float(min(20.0, (1 - pos) / max(pos, 1e-6)))
    print(f"landslide pixel fraction (train) {pos:.4f}; BCE pos_weight {pos_weight:.1f}", flush=True)
    dl = lambda ps, aug, sh: DataLoader(L4S(ps, mean, std, aug), batch_size=a.batch, shuffle=sh,  # noqa: E731
                                        num_workers=a.workers, pin_memory=device == "cuda")
    tr_dl, va_dl, te_dl = dl(tr, True, True), dl(va, False, False), dl(te, False, False)
    model = UNet(base=a.base).to(device)
    loss_fn = BCEDice(pos_weight).to(device)
    opt = torch.optim.AdamW(model.parameters(), lr=a.lr, weight_decay=1e-4)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, max_lr=a.lr, total_steps=a.epochs * len(tr_dl))
    suffix = f"_{a.tag}" if a.tag else ""
    ckpt = ROOT / "models" / f"unet_l4s{suffix}.pt"
    ckpt.parent.mkdir(exist_ok=True)
    best, history = -1.0, []
    for ep in range(a.epochs):
        model.train(); t0 = time.time(); tot = 0.0
        for x, y in tr_dl:
            x, y = x.to(device), y.to(device)
            opt.zero_grad()
            loss = loss_fn(model(x), y)
            loss.backward(); opt.step(); sched.step()
            tot += loss.item() * len(x)
        conf = evaluate(model, va_dl, device)
        f1s = {t: scores(c)["f1"] for t, c in conf.items()}
        thr = max(f1s, key=f1s.get)
        history.append({"epoch": ep + 1, "loss": tot / len(tr), "val_f1": f1s[thr], "val_thr": thr})
        print(f"epoch {ep + 1}/{a.epochs} loss {tot / len(tr):.4f} val F1 {f1s[thr]:.3f} @thr {thr} "
              f"({time.time() - t0:.0f}s)", flush=True)
        if f1s[thr] > best:
            best = f1s[thr]
            torch.save({"state": model.state_dict(), "mean": mean, "std": std, "quantiles": quantiles, "thr": thr, "base": a.base,
                        "bands_kept": "L4S channels 1-14 without 10 (B10)", "epoch": ep + 1}, ckpt)
    saved = torch.load(ckpt, weights_only=False)
    model.load_state_dict(saved["state"])
    test = scores(evaluate(model, te_dl, device)[saved["thr"]])
    val = scores(evaluate(model, va_dl, device)[saved["thr"]])
    out = {"tag": a.tag or "full", "device": device, "pairs": len(pairs),
           "split": {"train": len(tr), "val": len(va), "test": len(te), "method": "chunks of 50 consecutive ids"},
           "epochs": a.epochs, "best_epoch": saved["epoch"], "threshold_from_val": saved["thr"],
           "val": val, "test_heldout": test, "murree": "not evaluated: no human-verified Murree landslide masks yet",
           "history": history}
    res = ROOT / "results" / f"unet_metrics{suffix}.json"
    res.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print("held-out test:", {k: round(v, 3) for k, v in test.items()}, "->", res)


if __name__ == "__main__":
    main()
