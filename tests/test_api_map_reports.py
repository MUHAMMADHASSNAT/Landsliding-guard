import io

from PIL import Image

from api.app import risk
from conftest import admin_headers, make_user


def _png(size=(64, 64)) -> bytes:
    b = io.BytesIO()
    im = Image.new("RGB", size, (120, 90, 60))
    im.save(b, "PNG")
    return b.getvalue()


def test_segments_have_level_reasons_time_confidence(client):
    fc = client.get("/api/segments").json()
    assert len(fc["features"]) == 4
    p = next(f["properties"] for f in fc["features"] if f["properties"]["name"] == "test steep")
    assert p["level"] == "red" and p["confidence"] == "low" and p["data_time"]
    assert any(r["code"] == "slope" for r in p["reasons"])
    assert fc["meta"]["experimental"] is True                      # far fewer than 30 verified sites
    lite = client.get("/api/segments?lite=true").json()
    assert set(lite["features"][0]["properties"]) == {"id", "level", "closed"}


def test_rain_raises_level(client):
    risk.rain.set_cells([risk.RainCell(33.9, 73.4, past_mm=80, forecast_mm=40, hourly_max=5)])
    fc = client.get("/api/segments").json()
    flat = [f["properties"] for f in fc["features"] if f["properties"]["name"] == "test flat"]
    assert all(p["level"] == "yellow" and p["rain_bump"] == 1 for p in flat)   # rain bump 2, capped to +1 on green
    risk.rain.set_cells([])


def test_route_fastest_vs_lower_risk(client):
    r = client.get("/api/route", params=dict(from_lat=33.900, from_lon=73.390, to_lat=33.900, to_lon=73.400)).json()
    assert r["fastest"]["distance_km"] == 0.9 and r["fastest"]["worst_level"] == "red"
    assert r["lower_risk"]["distance_km"] == 5.3 and r["lower_risk"]["worst_level"] == "green"
    assert r["same_route"] is False
    assert r["note"].startswith("Neither route is guaranteed safe")
    labels = {k: v for k, v in r.items() if k != "note"}
    assert "safe" not in str(labels).lower()          # no route is ever labelled "safe"
    # the route comes in stretches by level that cover it end to end, in order
    for name in ("fastest", "lower_risk"):
        st = r[name]["stretches"]
        assert st[0]["from_km"] == 0 and abs(st[-1]["to_km"] - r[name]["distance_km"]) < 0.02
        assert all(a["to_km"] == b["from_km"] for a, b in zip(st, st[1:]))
        assert all(a["level"] != b["level"] for a, b in zip(st, st[1:]))
    assert "red" in {s["level"] for s in r["fastest"]["stretches"]}


def test_route_outside_area_rejected(client):
    assert client.get("/api/route", params=dict(from_lat=31.5, from_lon=74.3, to_lat=33.9,
                                                to_lon=73.4)).status_code == 422


def test_closure_removes_road_from_routing(client):
    a = admin_headers(client)
    r = client.post("/api/admin/closures", json={"segment_ids": ["1-4-0-0"], "reason": "debris on road",
                                                 "source": "test"}, headers=a)
    assert r.status_code == 200
    rt = client.get("/api/route", params=dict(from_lat=33.900, from_lon=73.390, to_lat=33.880, to_lon=73.390)).json()
    assert rt["fastest"]["distance_km"] == 4.0          # A-B-C-D detour (0.9+2.2+0.9), not the closed A-D road
    closed = [f for f in client.get("/api/segments").json()["features"] if f["properties"]["closed"]]
    assert [f["properties"]["id"] for f in closed] == ["1-4-0-0"]
    cid = client.get("/api/admin/closures", headers=a).json()[0]["id"]
    client.post(f"/api/admin/closures/{cid}/reopen", headers=a)
    assert not any(f["properties"]["closed"] for f in client.get("/api/segments").json()["features"])


def test_citizen_report_with_photo_needs_admin_verification(client):
    r = client.post("/api/reports", data={"lat": "33.91", "lon": "73.40", "description": "Mud and rocks on road"},
                    files={"photo": ("p.png", _png(), "image/png")})
    assert r.status_code == 200, r.text
    rid = r.json()["id"]
    assert all(x["id"] != rid for x in client.get("/api/reports/public").json())
    a = admin_headers(client)
    pend = client.get("/api/admin/reports", headers=a).json()
    rep = next(x for x in pend if x["id"] == rid)
    assert rep["photo"].endswith(".jpg")
    assert client.get(rep["photo"]).status_code == 404            # not public while pending
    assert client.get(rep["photo"], headers=a).status_code == 200
    client.post(f"/api/admin/reports/{rid}/review", json={"decision": "verified"}, headers=a)
    pub = next(x for x in client.get("/api/reports/public").json() if x["id"] == rid)
    img = client.get(pub["photo"])
    assert img.status_code == 200 and img.headers["content-type"] == "image/jpeg"
    assert Image.open(io.BytesIO(img.content)).format == "JPEG"   # re-encoded


def test_upload_rejects_non_images_and_big_files(client):
    bad = client.post("/api/reports", data={"lat": "33.91", "lon": "73.40", "description": "this is a test file"},
                      files={"photo": ("x.jpg", b"<?php echo 1; ?>", "image/jpeg")})
    assert bad.status_code == 415
    big = client.post("/api/reports", data={"lat": "33.91", "lon": "73.40", "description": "this is a test file"},
                      files={"photo": ("x.png", b"\x89PNG" + b"0" * (1024 * 1024 + 10), "image/png")})
    assert big.status_code == 413
    short = client.post("/api/reports", data={"lat": "33.91", "lon": "73.40", "description": "hi"})
    assert short.status_code == 422
    outside = client.post("/api/reports", data={"lat": "24.8", "lon": "67.0", "description": "far away report"})
    assert outside.status_code == 422


def test_alert_without_channels_is_recorded_not_faked(client):
    client.post("/api/subscriptions", json={"channel": "email", "target": "sub@x.org", "min_level": "yellow"})
    assert client.post("/api/subscriptions", json={"channel": "email", "target": "not-an-email"}).status_code == 422
    a = admin_headers(client)
    al = client.post("/api/admin/alerts", json={"level": "orange", "title_en": "Test alert",
                                                "body_en": "Heavy rain expected"}, headers=a).json()
    assert al["status"] == "draft"
    sent = client.post(f"/api/admin/alerts/{al['id']}/send", headers=a).json()
    assert sent["status"] == "sent" and sent["delivery"]["email"]["skipped"] == 1
    assert sent["delivery"]["email"]["sent"] == 0
    assert client.post(f"/api/admin/alerts/{al['id']}/send", headers=a).status_code == 409


def test_role_change_by_admin(client):
    make_user(client, "promote@x.org")
    a = admin_headers(client)
    users = client.get("/api/admin/users", headers=a).json()
    uid = next(u["id"] for u in users if u["email"] == "promote@x.org")
    assert client.post(f"/api/admin/users/{uid}/role", json={"role": "labeller"}, headers=a).status_code == 200
    me = next(u for u in users if u["email"] == "admin@example.org")
    assert client.post(f"/api/admin/users/{me['id']}/role", json={"role": "citizen"}, headers=a).status_code == 409


def test_public_alerts_only_sent_and_push_key(client):
    a = admin_headers(client)
    d = client.post("/api/admin/alerts", json={"level": "red", "title_en": "Draft only", "body_en": "not sent"},
                    headers=a).json()
    titles = [x["title_en"] for x in client.get("/api/alerts/public").json()]
    assert "Draft only" not in titles and "Test alert" in titles
    assert client.get("/api/push/key").json() == {"public_key": None}
    assert d["status"] == "draft"


def test_reload_data_keeps_closures_and_updates_segments(client):
    """Regression: reloading pipeline data used to delete all segments, which fails while a
    road closure still references one (foreign key)."""
    a = admin_headers(client)
    r = client.post("/api/admin/closures", json={"segment_ids": ["1-2-0-0"], "reason": "rockfall reported",
                                                 "source": "test"}, headers=a)
    assert r.status_code == 200
    r = client.post("/api/admin/reload-data", headers=a)
    assert r.status_code == 200, r.text
    assert r.json()["segments"] == 4
    closures = client.get("/api/admin/closures", headers=a).json()
    assert any(c["segment_id"] == "1-2-0-0" and c["active"] for c in closures)
    for c in closures:
        client.post(f"/api/admin/closures/{c['id']}/reopen", headers=a)
