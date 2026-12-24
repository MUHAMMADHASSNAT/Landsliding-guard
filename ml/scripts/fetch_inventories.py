"""Download the public landslide inventories used by the project.

Run:  .venv\\Scripts\\python ml\\scripts\\fetch_inventories.py [usgs cpec kkh kaghan muzaffarabad nasa_lsm]
Each source is tried on its own. Failures are printed and logged; no fake data is
ever written in place of a failed download.
"""
from __future__ import annotations

import json
import sys
import zipfile
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lsg.config import RAW  # noqa: E402
from lsg.download import download  # noqa: E402

UA = {"User-Agent": "Mozilla/5.0 (LandslideGuard student research)"}


def usgs_gfdb() -> None:
    """USGS Open Repository of Earthquake-Triggered Ground-Failure Inventories, v4 (public domain)."""
    item = "583f4114e4b04fc80e3c4a1a"
    meta = requests.get(f"https://www.sciencebase.gov/catalog/item/{item}?format=json&fields=files",
                        timeout=60).json()
    out = RAW / "usgs_kashmir"
    for f in meta["files"]:
        if f["name"] in ("GFDB_V4.zip", "README.txt", "ground_failure_events_V4.csv",
                         "Inventory_methods_V4.csv", "summary_of_changes_v4.txt"):
            download(f["url"], out / f["name"], expected_size=f["size"], timeout=900)
    if not (out / "Ground_Failure_Database_v4.gdb").exists():
        with zipfile.ZipFile(out / "GFDB_V4.zip") as z:
            z.extractall(out)


def _scidb(ds: str, out: Path) -> None:
    """Download every file of a PUBLIC Science Data Bank dataset (latest version)."""
    api = "https://www.scidb.cn/api/gin-sdb-filetree/public/file/childrenFileListByPath"

    def ls(path: str, version: str) -> list[dict]:
        r = requests.post(api, json={"dataSetId": ds, "version": version, "path": path,
                                     "lastIndex": 0, "pageSize": 200}, headers=UA, timeout=60)
        return r.json()["data"]

    version = next(v for v in ("V3", "V2", "V1") if ls(f"/{v}", v))
    files: list[dict] = []

    def walk(path: str) -> None:
        for f in ls(path, version):
            (walk(f["path"]) if f["dir"] else files.append(f))

    walk(f"/{version}")
    out.mkdir(parents=True, exist_ok=True)
    (out / "filelist.json").write_text(json.dumps(files, indent=1, ensure_ascii=False), encoding="utf-8")
    for f in files:
        if f["fileName"].endswith((".sbn", ".sbx")):
            continue
        dest = download(f"https://china.scidb.cn/download?fileId={f['id']}", out / f["fileName"],
                        expected_size=f["size"], headers=UA)
        if dest.suffix == ".zip":
            with zipfile.ZipFile(dest) as z:
                z.extractall(out)


def cpec() -> None:
    """Yi et al. 2021, CPEC rockfalls and landslides 1970-2020, Science Data Bank, CC BY 4.0."""
    _scidb("daadc1ed65ec4c3c9a8c0e028204a928", RAW / "cpec")


def kkh() -> None:
    """Su et al. 2022, Karakoram Highway landslides (2017 InSAR), Science Data Bank, CC BY 4.0."""
    _scidb("9e53f75e66b840b1ba388707a41de361", RAW / "kkh")


def kaghan() -> None:
    """BGR/GSP GANP LSAT test data (Torizin et al. 2017 inventory), Zenodo 5109621, CC BY-SA 4.0."""
    out = RAW / "kaghan_bgr"
    download("https://zenodo.org/api/records/5109621/files/BGR-EGHA/LSAT-TestData-1.0.0.zip/content",
             out / "LSAT-TestData-1.0.0.zip", expected_size=5069761)
    with zipfile.ZipFile(out / "LSAT-TestData-1.0.0.zip") as z:
        z.extractall(out)


def muzaffarabad_csv() -> None:
    """opendata.com.pk 'landslide prediction of Muzaffarabad' (no licence stated -> checked, not used)."""
    url = ("https://opendata.com.pk/dataset/b6f38165-26f7-4b73-9d1c-fcd1aebf9f22/resource/"
           "758434c7-d40c-449d-aa27-5e4900526ff1/download/landslide-prediction-of-muzaffarabad-pakistan..csv")
    download(url, RAW / "opendata_pk" / "muzaffarabad_landslide.csv", headers=UA)


def nasa_susceptibility() -> None:
    """NASA global landslide susceptibility map (Stanley & Kirschbaum 2017); baseline comparison only."""
    url = "https://gpm.nasa.gov/sites/default/files/downloads/global-landslide-susceptibility-map-2-27-23.tif"
    download(url, RAW / "nasa_lsm" / "global-landslide-susceptibility-map-2-27-23.tif", headers=UA, timeout=900)


SOURCES = {"usgs": usgs_gfdb, "cpec": cpec, "kkh": kkh, "kaghan": kaghan,
           "muzaffarabad": muzaffarabad_csv, "nasa_lsm": nasa_susceptibility}

if __name__ == "__main__":
    wanted = sys.argv[1:] or list(SOURCES)
    status = {}
    for name in wanted:
        try:
            SOURCES[name]()
            status[name] = "ok"
        except Exception as e:  # noqa: BLE001
            status[name] = f"FAILED: {e}"
        print(f"{name}: {status[name]}", flush=True)
    sys.exit(0 if all(v == "ok" for v in status.values()) else 1)
