"""Download a small, evenly spread sample of Landslide4Sense training patches.

Landslide4Sense (Ghorbanzadeh et al. 2022), CC BY 4.0, Zenodo record 10463239.
The full TrainData.zip is ~2.5 GB; this pulls only N image/mask pairs using HTTP
Range requests, for the CPU smoke test. Full training uses the notebook
(notebooks/unet_landslide4sense.ipynb) on Colab/Kaggle, which downloads all of it.

  python ml/scripts/fetch_l4s_sample.py 160
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lsg.config import RAW  # noqa: E402
from lsg.remotezip import open_remote_zip  # noqa: E402

URL = "https://zenodo.org/api/records/10463239/files/TrainData.zip/content"


def main(n: int) -> None:
    out = RAW / "l4s_sample"
    (out / "img").mkdir(parents=True, exist_ok=True)
    (out / "mask").mkdir(parents=True, exist_ok=True)
    z = open_remote_zip(URL)
    names = set(z.namelist())
    total = sum(1 for x in names if x.startswith("TrainData/img/image_"))
    ids = sorted({1 + round(i * (total - 1) / (n - 1)) for i in range(n)})
    got = 0
    for i in ids:
        pairs = [(f"TrainData/img/image_{i}.h5", out / "img" / f"image_{i}.h5"),
                 (f"TrainData/mask/mask_{i}.h5", out / "mask" / f"mask_{i}.h5")]
        if not all(m in names for m, _ in pairs):
            continue
        for member, dest in pairs:
            if dest.exists() and dest.stat().st_size == z.getinfo(member).file_size:
                continue
            tmp = dest.with_suffix(".part")
            tmp.write_bytes(z.read(member))
            tmp.replace(dest)
        got += 1
        if got % 20 == 0:
            print(f"  {got}/{len(ids)}", flush=True)
    print(f"l4s sample: {got} pairs in {out} (of {total} training patches)")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 160)
