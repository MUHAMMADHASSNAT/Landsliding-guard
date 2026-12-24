"""U-Net for landslide segmentation on Landslide4Sense-style 128x128 patches.

Band layout of a Landslide4Sense patch (14 channels): Sentinel-2 B1..B12 incl. B8A
order as distributed by the dataset authors, channel 13 = ALOS PALSAR slope,
channel 14 = ALOS PALSAR DEM. We drop channel index 9 (B10, cirrus) because
Sentinel-2 L2A products (what we can get for Murree) do not contain B10.
"""
from __future__ import annotations

import re
from pathlib import Path

import h5py
import numpy as np
import torch
from torch import nn
from torch.utils.data import Dataset

DROP = [9]                      # B10 cirrus: not in Sentinel-2 L2A
KEEP = [i for i in range(14) if i not in DROP]
N_IN = len(KEEP)


def patch_id(p: Path) -> int:
    return int(re.findall(r"(\d+)", p.stem)[-1])


def list_pairs(root: Path) -> list[tuple[Path, Path]]:
    imgs = {patch_id(p): p for p in (root / "img").glob("*.h5")}
    masks = {patch_id(p): p for p in (root / "mask").glob("*.h5")}
    return [(imgs[i], masks[i]) for i in sorted(imgs) if i in masks]


def split_pairs(pairs, seed=42, chunk=50, frac=(0.7, 0.15, 0.15)):
    """Chunk-wise split: consecutive patch ids (likely spatial neighbours) stay together."""
    chunks: dict[int, list] = {}
    for p in pairs:
        chunks.setdefault((patch_id(p[0]) - 1) // chunk, []).append(p)
    keys = list(chunks)
    np.random.default_rng(seed).shuffle(keys)
    n = len(keys)
    a, b = int(round(frac[0] * n)), int(round((frac[0] + frac[1]) * n))
    if n >= 3:  # tiny samples: make sure every split gets at least one chunk
        a, b = min(max(a, 1), n - 2), min(max(b, a + 1), n - 1)
    pick = lambda ks: [p for k in ks for p in chunks[k]]  # noqa: E731
    return pick(keys[:a]), pick(keys[a:b]), pick(keys[b:])


def read_img(p: Path) -> np.ndarray:
    with h5py.File(p, "r") as f:
        a = np.asarray(f["img"], dtype="float32")  # (128,128,14)
    return a[..., KEEP].transpose(2, 0, 1)


def read_mask(p: Path) -> np.ndarray:
    with h5py.File(p, "r") as f:
        return (np.asarray(f["mask"]) > 0).astype("float32")


def band_stats(pairs) -> tuple[np.ndarray, np.ndarray]:
    s = np.zeros(N_IN); s2 = np.zeros(N_IN); n = 0
    for ip, _ in pairs:
        x = read_img(ip).reshape(N_IN, -1).astype("float64")
        s += x.sum(1); s2 += (x ** 2).sum(1); n += x.shape[1]
    mean = s / n
    return mean.astype("float32"), np.sqrt(np.maximum(s2 / n - mean ** 2, 1e-12)).astype("float32")


class L4S(Dataset):
    def __init__(self, pairs, mean, std, augment=False):
        self.pairs, self.augment = pairs, augment
        self.mean, self.std = mean[:, None, None], std[:, None, None]

    def __len__(self):
        return len(self.pairs)

    def __getitem__(self, i):
        x = (read_img(self.pairs[i][0]) - self.mean) / self.std
        y = read_mask(self.pairs[i][1])[None]
        if self.augment:
            k = np.random.randint(4)
            x, y = np.rot90(x, k, (1, 2)), np.rot90(y, k, (1, 2))
            if np.random.rand() < 0.5:
                x, y = x[:, :, ::-1], y[:, :, ::-1]
        return torch.from_numpy(np.ascontiguousarray(x)), torch.from_numpy(np.ascontiguousarray(y))


def block(i, o):
    return nn.Sequential(nn.Conv2d(i, o, 3, padding=1, bias=False), nn.BatchNorm2d(o), nn.ReLU(inplace=True),
                         nn.Conv2d(o, o, 3, padding=1, bias=False), nn.BatchNorm2d(o), nn.ReLU(inplace=True))


class UNet(nn.Module):
    def __init__(self, n_in=N_IN, base=32, dropout=0.1):
        super().__init__()
        c = [base, base * 2, base * 4, base * 8, base * 16]
        self.downs = nn.ModuleList([block(n_in, c[0])] + [block(c[i], c[i + 1]) for i in range(4)])
        self.ups = nn.ModuleList([nn.ConvTranspose2d(c[i + 1], c[i], 2, stride=2) for i in reversed(range(4))])
        self.decs = nn.ModuleList([block(c[i] * 2, c[i]) for i in reversed(range(4))])
        self.drop = nn.Dropout2d(dropout)
        self.head = nn.Conv2d(c[0], 1, 1)

    def forward(self, x):
        skips = []
        for i, d in enumerate(self.downs):
            x = d(x if i == 0 else nn.functional.max_pool2d(x, 2))
            skips.append(x)
        x = self.drop(skips.pop())
        for up, dec in zip(self.ups, self.decs):
            x = dec(torch.cat([up(x), skips.pop()], 1))
        return self.head(x)


class BCEDice(nn.Module):
    """Weighted BCE + soft Dice: the landslide class is a few % of pixels."""

    def __init__(self, pos_weight: float):
        super().__init__()
        self.bce = nn.BCEWithLogitsLoss(pos_weight=torch.tensor([pos_weight]))

    def forward(self, logits, y):
        p = torch.sigmoid(logits)
        inter = (p * y).sum((1, 2, 3)); den = p.sum((1, 2, 3)) + y.sum((1, 2, 3))
        dice = 1 - (2 * inter + 1) / (den + 1)
        return self.bce(logits, y) + dice.mean()


def confusion(p: np.ndarray, y: np.ndarray, thr: float) -> np.ndarray:
    yhat = p >= thr
    y = y > 0.5
    return np.array([(yhat & y).sum(), (yhat & ~y).sum(), (~yhat & y).sum()], dtype="int64")  # tp fp fn


def scores(tp_fp_fn) -> dict:
    tp, fp, fn = (float(v) for v in tp_fp_fn)
    prec = tp / (tp + fp) if tp + fp else 0.0
    rec = tp / (tp + fn) if tp + fn else 0.0
    return {"iou": tp / (tp + fp + fn) if tp + fp + fn else 0.0, "precision": prec, "recall": rec,
            "f1": 2 * prec * rec / (prec + rec) if prec + rec else 0.0}
