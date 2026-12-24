"""History snapshots, today's summary and report confirmations."""
from __future__ import annotations

from conftest import EDGES, admin_headers, make_user


def _clear_snapshots():
    from api.app.db import SessionLocal
    from api.app.models import RiskSnapshot

    with SessionLocal() as db:
        db.query(RiskSnapshot).delete()
        db.commit()


def test_no_snapshot_without_real_rain(client):
    """Offline (no rain) and simulated rain must never be written into the history."""
    from api.app import risk

    _clear_snapshots()
    risk.rain.cells = []
    assert client.get("/api/history").json()["snapshots"] == []
    risk.rain.set_cells([risk.RainCell(33.89, 73.395, 200.0, 50.0, 40.0)])     # simulated
    try:
        assert client.get("/api/history").json()["snapshots"] == []
    finally:
        risk.rain.cells = []


def test_snapshot_records_km_per_level_and_is_rate_limited(client):
    from api.app import risk
    from api.app.settings import settings

    _clear_snapshots()
    risk.rain.cells = [risk.RainCell(33.89, 73.395, 0.0, 0.0, 0.0)]
    risk.rain.simulated = False                # behave like a real (dry) fetch
    old = settings.offline_rain
    settings.offline_rain = True               # refresh() must not hit the network
    try:
        snaps = client.get("/api/history").json()["snapshots"]
        assert len(snaps) == 1
        total = sum(snaps[0]["km"].values())
        assert abs(total - sum(L for _u, _v, L, _k in EDGES) / 1000) < 0.2
        assert snaps[0]["km"]["red"] > 0      # the steep test road is very high even when dry
        assert len(client.get("/api/history").json()["snapshots"]) == 1   # not again within snapshot_hours
    finally:
        settings.offline_rain = old
        risk.rain.cells = []


def test_cron_snapshot_needs_secret(client, monkeypatch):
    assert client.get("/api/cron/snapshot").status_code == 401
    monkeypatch.setenv("CRON_SECRET", "cron-test-secret")
    assert client.get("/api/cron/snapshot", headers={"Authorization": "Bearer wrong"}).status_code == 401
    r = client.get("/api/cron/snapshot", headers={"Authorization": "Bearer cron-test-secret"})
    assert r.status_code == 200


def test_today_lists_places_and_worst_roads(client):
    d = client.get("/api/today").json()
    assert {p["name"] for p in d["places"]} >= {"Murree", "Kohala"}
    assert set(d["summary"]["km"]) == {"green", "yellow", "orange", "red"}
    assert "not an official warning" in d["disclaimer"]


def test_confirm_only_verified_reports_once_and_not_own(client):
    from test_api_map_reports import _png  # noqa: F401  (keeps helper import style consistent)

    owner = make_user(client, "reporter-confirm@example.org")
    other = make_user(client, "witness@example.org")
    r = client.post("/api/reports", data={"lat": "33.91", "lon": "73.40", "description": "Boulders on the road near bend"},
                    headers=owner)
    rid = r.json()["id"]
    assert client.post(f"/api/reports/{rid}/confirm", headers=other).status_code == 404     # still pending
    assert client.post(f"/api/reports/{rid}/confirm").status_code == 401                    # login needed
    client.post(f"/api/admin/reports/{rid}/review", json={"decision": "verified"}, headers=admin_headers(client))
    assert client.post(f"/api/reports/{rid}/confirm", headers=owner).status_code == 409     # own report
    ok = client.post(f"/api/reports/{rid}/confirm", headers=other)
    assert ok.status_code == 200 and ok.json()["confirmations"] == 1
    assert client.post(f"/api/reports/{rid}/confirm", headers=other).status_code == 409     # only once
    pub = next(x for x in client.get("/api/reports/public").json() if x["id"] == rid)
    assert pub["confirmations"] == 1
