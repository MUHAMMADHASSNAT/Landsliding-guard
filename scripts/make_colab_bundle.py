"""Zip the code the U-Net notebook needs: upload colab_bundle.zip to Colab/Kaggle.

  python scripts/make_colab_bundle.py   ->  dist/colab_bundle.zip
"""
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILES = ["ml/lsg/__init__.py", "ml/lsg/config.py", "ml/lsg/unet.py", "ml/scripts/train_unet.py"]
out = ROOT / "dist" / "colab_bundle.zip"
out.parent.mkdir(exist_ok=True)
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
    for f in FILES:
        z.write(ROOT / f, f)
print("written", out)
