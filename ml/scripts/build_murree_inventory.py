"""Build data/murree/inventory.csv from public news reports (all rows Unverified).

Every report below was opened and read on 2026-12-24; summaries are in our own words.
Place names are geocoded with OpenStreetMap Nominatim. A geocoded point is the
centroid of a named place, NOT the landslide itself, so location_accuracy is always
stated and confidence is "low". Reports without a geocodable place are kept only in
data/murree/news_reports.csv; no point is invented for them.

Pages that returned HTTP 403 when read (PTV 58889, SAMAA 2087336511, Daily Times
1338227) were not read and are not used.
"""
from __future__ import annotations

import csv
import json
import re
import sys
import time
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lsg.config import MURREE, STUDY_BBOX  # noqa: E402
from lsg.inventory import merge_rows  # noqa: E402

NOMINATIM = "https://nominatim.openstreetmap.org/search"
HEADERS = {"User-Agent": "landslide-student-research/0.1 (open-data geocoding)"}
CACHE = MURREE / "geocode_cache.json"
PLACE_TYPES = {"village", "hamlet", "town", "suburb", "neighbourhood", "locality", "isolated_dwelling",
               "city", "quarter", "road"}

REPORTS = [
    dict(rid="N01", date="2026-04-12", date_accuracy="day (report date; slide on or before)",
         place="Dariyagali Road", geocode=["Dariya Gali, Murree", "Darya Gali, Murree", "Dariyagali"],
         type="landslide (unspecified)", trigger="rainfall (reported rain)", source="Dunya News",
         url="https://www.dunyanews.tv/en/Pakistan/945558-buildings-destroyed-in-murree-landslide-no-casualties-reported",
         summary="Slope failure on Dariyagali Road destroyed two evacuated buildings and damaged the road; traffic suspended."),
    dict(rid="N02", date="2025-08-19", date_accuracy="day",
         place="Murree Expressway (exact point not stated)", geocode=[],
         type="rockfall/debris", trigger="rainfall", source="Daily Pakistan; ICCI",
         url="https://en.dailypakistan.com.pk/19-Aug-2025/murree-expressway-closed-for-traffic-after-landslide-amid-heavy-rainfall",
         summary="Heavy rain brought rocks onto one lane of the Murree Expressway; the section was closed while cleared."),
    dict(rid="N03", date="2025-07-17", date_accuracy="day (report date)",
         place="Salgran, Murree GT Road", geocode=["Salgran, Murree", "Salgran"],
         type="landslide + rockfall", trigger="rainfall (monsoon)", source="ProPakistani; Pakistan Observer",
         url="https://propakistani.pk/2025/07/17/murree-gt-road-closed-for-all-traffic/",
         summary="A monsoon slide carried away a large part of the GT Road near Salgran; further rockfall injured an official."),
    dict(rid="N04", date="2024-04-30", date_accuracy="week (clearance began night of 30 Apr)",
         place="Aliot, Murree-Kohala Road", geocode=["Aliot, Murree", "Aliot"],
         type="rockfall", trigger="rainfall (reported rain)", source="Radio Pakistan",
         url="https://www.radio.gov.pk/01-05-2024/pak-army-highways-dept-vigorously-undertaking-road-clearance-in-murree",
         summary="A large rock blocked the Murree-Kohala road at Aliot after rain; reopened one-way during clearance."),
    dict(rid="N05", date="2022-08-01", date_accuracy="week (rain 31 Jul-1 Aug 2022)",
         place="Barian, Murree-Galiyat road", geocode=["Barian, Murree", "Barian", "Bariyan", "Barian, Abbottabad"],
         type="landslide (multiple)", trigger="rainfall", source="Express Tribune",
         url="https://tribune.com.pk/story/2369190/rain-induced-landslides-block-roads",
         summary="Several rain-triggered slides blocked the Murree-Galiyat road; the road at Barian was destroyed, closed three days."),
    dict(rid="N06", date="2022-09-10", date_accuracy="week (weekend before 11 Sep 2022)",
         place="20 km point, Murree Expressway", geocode=[],
         type="landslide (unspecified)", trigger="unknown", source="Express Tribune",
         url="https://tribune.com.pk/story/2376008/landslide-hits-murree-expressway",
         summary="A slide at the 20-km point closed the Expressway briefly; one lane stayed closed and a protective wall was planned."),
    dict(rid="N07", date="2026-07-22", date_accuracy="week (relief began 22 Jul 2026)",
         place="Jhika Gali, Murree", geocode=["Jhika Gali, Murree", "Jhika Gali"],
         type="landslide (unspecified)", trigger="rainfall (monsoon)", source="UrduPoint / APP",
         url="https://www.urdupoint.com/en/pakistan/post-landslide-relief-operations-at-jhika-gal-2224762.html",
         summary="Monsoon slide at Jhika Gali; households evacuated and debris/utility clearance under way."),
    dict(rid="N08", date="2026-04-09", date_accuracy="month (rain 1-9 Apr 2026)",
         place="Jhika Gali, Murree (one of several high-risk zones)", geocode=["Jhika Gali, Murree", "Jhika Gali"],
         type="landslide (multiple, unspecified)", trigger="rainfall", source="The Nation; PakWheels blog (11 Apr 2026)",
         url="https://www.nation.com.pk/09-Apr-2026/murree-high-alert-torrential-rains-trigger-landslides",
         summary="Prolonged April rain caused repeated slides and rockfall; a Jhika Gali slide damaged houses and a mosque (PakWheels)."),
    dict(rid="N09", date="2024-07-27", date_accuracy="day",
         place="Dolai, Kohala-Muzaffarabad Road (AJK)", geocode=["Dolai, Muzaffarabad", "Dulai, Azad Kashmir", "Dolai", "Dulai"],
         type="landslide (unspecified)", trigger="unknown", source="24 News HD",
         url="https://www.24newshd.tv/27-Jul-2024/passengers-jump-for-life-as-bus-caught-up-in-ajk-landslide",
         summary="A slide struck a passenger bus on the Kohala-Muzaffarabad road at Dolai; passengers escaped, road closed."),
    # Added 2026-12-24 from articles read in full; only what they state explicitly.
    dict(rid="N10", date="2024-04-30", date_accuracy="week (article 30 Apr 2024; after 'Monday's heavy rain')",
         place="Barori, Rawalpindi-Murree-Kashmir Road", geocode=["Barori, Murree", "Barori"],
         type="landslide (unspecified)", trigger="rainfall (reported rain)", source="UrduPoint / APP",
         url="https://www.urdupoint.com/en/pakistan/barori-aliot-landslide-incident-joint-relie-1820466.html",
         summary="Landslide at Barori after Monday's heavy rain; district administration relief work; road opened for minor traffic."),
    dict(rid="N11", date="2025-08-18", date_accuracy="week (article 18-19 Aug 2025)",
         place="Road to Sanj Morri, New Murree", geocode=["Sanj Morri, Murree", "Sanj Morri", "Sanj Mori"],
         type="mudslide", trigger="rainfall (continuous heavy rain)", source="GTV News",
         url="https://gtvnewshd.com/education/2025/08/18/murree-schools-closed-for-two-days-amid-heavy-rains-and-landslides/",
         summary="The road to Sanj Morri (New Murree) was closed after mudslides and fallen trees during continuous heavy rain."),
    dict(rid="N12", date="2025-08-18", date_accuracy="week (article 18-19 Aug 2025)",
         place="Murree-Abbottabad highway, Galiyat (exact point not stated)", geocode=[],
         type="landslide (multiple, unspecified)", trigger="rainfall (torrential rain)", source="GTV News",
         url="https://gtvnewshd.com/education/2025/08/18/murree-schools-closed-for-two-days-amid-heavy-rains-and-landslides/",
         summary="Landslides blocked the Murree-Abbottabad highway in Galiyat during torrential rain; no location given."),
]


def _norm(t: str) -> str:
    return re.sub(r"[^a-z]", "", t.lower())


def acceptable(q: str, hit: dict | None) -> bool:
    """Reject shops/POIs and results whose name does not match the queried place name."""
    if not hit:
        return False
    if (hit.get("addresstype") or "").lower() not in PLACE_TYPES:
        return False
    want = _norm(q.split(",")[0])
    names = [hit.get("name") or "", hit.get("display_name", "").split(",")[0]]
    names += list((hit.get("namedetails") or {}).values())
    got = "|".join(_norm(n) for n in names)
    return bool(want) and want in got


def geocode(q: str, cache: dict) -> dict | None:
    if q in cache:
        return cache[q] if acceptable(q, cache[q]) else None
    x0, y0, x1, y1 = STUDY_BBOX
    pad = 0.12  # allow nearby AJK/Galiyat places just outside the box
    r = requests.get(NOMINATIM, params={"q": q, "format": "jsonv2", "limit": 1, "countrycodes": "pk",
                                        "viewbox": f"{x0 - pad},{y1 + pad},{x1 + pad},{y0 - pad}", "bounded": 1,
                                        "featureType": "settlement", "namedetails": 1},
                     headers=HEADERS, timeout=60)
    time.sleep(1.1)  # Nominatim usage policy: max 1 request per second
    res = r.json()
    cache[q] = res[0] if res else None
    CACHE.write_text(json.dumps(cache, indent=1, ensure_ascii=False), encoding="utf-8")
    return cache[q] if acceptable(q, cache[q]) else None


def accuracy(hit: dict) -> str:
    t = (hit.get("addresstype") or hit.get("type") or "").lower()
    if t in ("road", "highway"):
        return "named-road centroid; slide could be anywhere along it (>1 km)"
    if t in ("hamlet", "isolated_dwelling", "neighbourhood", "locality"):
        return "named-place centroid (~0.5-2 km)"
    return f"named-place centroid ({t or 'unknown type'}; ~1-5 km)"


def main() -> None:
    cache = json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else {}
    news_rows, inv_rows = [], []
    x0, y0, x1, y1 = STUDY_BBOX
    for rep in REPORTS:
        hit, used = None, ""
        for q in rep["geocode"]:
            hit = geocode(q, cache)
            if hit:
                used = q
                break
        lat = round(float(hit["lat"]), 5) if hit else ""
        lon = round(float(hit["lon"]), 5) if hit else ""
        inside = bool(hit) and (y0 <= lat <= y1 and x0 <= lon <= x1)
        news_rows.append({**{k: rep[k] for k in ("rid", "date", "date_accuracy", "place", "type", "trigger",
                                                  "source", "url", "summary")},
                          "geocode_query": used, "geocoded": bool(hit), "lat": lat, "lon": lon,
                          "inside_study_area": inside})
        if hit:
            inv_rows.append(dict(
                id=f"MUR-NEWS-{rep['rid']}", lat=lat, lon=lon, date=rep["date"], date_accuracy=rep["date_accuracy"],
                type=rep["type"], source=f"news: {rep['source']}", source_url=rep["url"], confidence="low",
                status="Unverified", labelled_by="script:news-geocode", verified_by="",
                location_accuracy=accuracy(hit),
                notes=(f"{rep['summary']} Trigger per report: {rep['trigger']}. Point = Nominatim result for "
                       f"'{used}' ({hit.get('display_name', '')[:80]}).{'' if inside else ' Outside study bbox.'}")))
    with (MURREE / "news_reports.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(news_rows[0]))
        w.writeheader()
        w.writerows(news_rows)
    merge_rows(inv_rows, replace_prefix="MUR-NEWS-")
    print(f"reports: {len(news_rows)}, geocoded: {len(inv_rows)}")
    for r in news_rows:
        print(f"  {r['rid']} {r['date']} {r['place'][:45]:45s} -> {r['lat']},{r['lon']} inside={r['inside_study_area']}")


if __name__ == "__main__":
    main()
