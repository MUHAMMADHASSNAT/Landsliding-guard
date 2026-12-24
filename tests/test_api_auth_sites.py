from conftest import admin_headers, make_user


def test_health_and_status(client):
    assert client.get("/api/health").json() == {"ok": True}
    s = client.get("/api/status").json()
    assert s["segments"] == 4
    assert "not an official warning" in s["disclaimer"]
    assert s["rain"]["error"].startswith("offline")


def test_register_login_and_bad_password(client):
    r = client.post("/api/auth/register", json={"email": "a@x.org", "name": "Ali", "password": "short"})
    assert r.status_code == 422                                   # password too short
    h = make_user(client, "a@x.org")
    assert client.get("/api/auth/me", headers=h).json()["role"] == "citizen"
    r = client.post("/api/auth/login", json={"email": "a@x.org", "password": "wrong-password"})
    assert r.status_code == 401
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer junk"}).status_code == 401


def test_login_rate_limit(client):
    codes = [client.post("/api/auth/login", json={"email": "nobody@x.org", "password": "x"}).status_code
             for _ in range(12)]
    assert codes[:10] == [401] * 10 and 429 in codes[10:]


def test_only_labellers_can_see_or_change_sites(client):
    assert client.get("/api/sites").status_code == 401
    h = make_user(client, "citizen@x.org")
    assert client.get("/api/sites", headers=h).status_code == 403
    assert client.post("/api/sites/MUR-NEWS-T1/verify", json={}, headers=h).status_code == 403


def test_pipeline_rows_load_as_unverified(client):
    h = make_user(client, "lab1@x.org", "labeller")
    rows = client.get("/api/sites", headers=h).json()
    t1 = next(r for r in rows if r["id"] == "MUR-NEWS-T1")
    assert t1["status"] == "Unverified" and t1["origin"] == "news" and t1["trigger"] == "rainfall"


def test_label_verify_and_second_check_flow(client):
    h1 = make_user(client, "lab1@x.org", "labeller")
    h2 = make_user(client, "lab2@x.org", "labeller")
    poly = {"type": "Polygon", "coordinates": [[[73.40, 33.90], [73.401, 33.90], [73.401, 33.901], [73.40, 33.90]]]}
    r = client.post("/api/sites", json={"geometry": poly, "date": "2025-07", "confidence": "medium",
                                        "trigger": "rainfall"}, headers=h1)
    assert r.status_code == 200, r.text
    s = r.json()
    assert s["status"] == "Unverified" and s["labelled_by"] == "lab1@x.org" and s["origin"] == "human"
    sid = s["id"]
    # second check before a first decision is refused
    assert client.post(f"/api/sites/{sid}/second-check", json={"agree": True}, headers=h2).status_code == 409
    assert client.post(f"/api/sites/{sid}/verify", json={"comment": "clear scar"}, headers=h1).json()["status"] == "Verified"
    # the same person cannot do the second check
    assert client.post(f"/api/sites/{sid}/second-check", json={"agree": True}, headers=h1).status_code == 409
    r = client.post(f"/api/sites/{sid}/second-check", json={"agree": True}, headers=h2).json()
    assert r["second_check_result"] == "agree" and r["second_check_by"] == "lab2@x.org"
    assert client.get("/api/sites/stats").json()["verified_and_second_checked"] >= 1
    # editing a verified site sends it back for checking
    r = client.patch(f"/api/sites/{sid}", json={"notes": "moved"}, headers=h1).json()
    assert r["status"] == "Unverified" and r["second_check_result"] == ""


def test_second_check_disagree_returns_to_queue(client):
    h1 = make_user(client, "lab1@x.org", "labeller")
    h2 = make_user(client, "lab2@x.org", "labeller")
    sid = client.post("/api/sites", json={"geometry": {"type": "Point", "coordinates": [73.41, 33.91]}},
                      headers=h1).json()["id"]
    client.post(f"/api/sites/{sid}/verify", json={}, headers=h1)
    r = client.post(f"/api/sites/{sid}/second-check", json={"agree": False, "comment": "road cut"}, headers=h2).json()
    assert r["status"] == "Unverified" and r["second_check_result"] == "disagree"


def test_geometry_validation(client):
    h = make_user(client, "lab1@x.org", "labeller")
    far = {"type": "Point", "coordinates": [67.0, 24.8]}          # Karachi: outside study area
    assert client.post("/api/sites", json={"geometry": far}, headers=h).status_code == 422
    bad = {"type": "Polygon", "coordinates": [[[73.4, 33.9], [73.41, 33.91], [73.4, 33.91], [73.41, 33.9], [73.4, 33.9]]]}
    assert client.post("/api/sites", json={"geometry": bad}, headers=h).status_code == 422   # self-intersecting
    assert client.post("/api/sites", json={"geometry": {"type": "Point", "coordinates": [73.4, 33.9]},
                                           "source_url": "javascript:alert(1)"}, headers=h).status_code == 422


def test_exports_and_formula_injection(client):
    h = make_user(client, "lab1@x.org", "labeller")
    client.post("/api/sites", json={"geometry": {"type": "Point", "coordinates": [73.42, 33.92]},
                                    "notes": "=HYPERLINK(\"http://evil\")"}, headers=h)
    csv_text = client.get("/api/sites/export.csv", headers=h).text
    assert "'=HYPERLINK" in csv_text and "\n=HYPERLINK" not in csv_text
    gj = client.get("/api/sites/export.geojson", headers=h).json()
    assert gj["type"] == "FeatureCollection" and len(gj["features"]) >= 2


def test_admin_only_endpoints(client):
    h = make_user(client, "lab1@x.org", "labeller")
    assert client.get("/api/admin/audit", headers=h).status_code == 403
    a = admin_headers(client)
    log = client.get("/api/admin/audit", headers=a).json()
    assert any(e["action"] == "site_verified" for e in log)
