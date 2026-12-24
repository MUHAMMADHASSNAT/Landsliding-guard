from datetime import datetime, timezone

from api.app import risk

RULE = risk.load_rule()


def test_static_classes():
    assert [risk.static_class(s, RULE) for s in (0.0, 0.24, 0.25, 0.5, 0.74, 0.75, 1.0)] == [0, 0, 1, 2, 2, 3, 3]


def test_rain_bump_thresholds():
    assert risk.rain_bump(None, None, RULE) == 0
    assert risk.rain_bump(10, 2, RULE) == 0
    assert risk.rain_bump(50, 0, RULE) == 1
    assert risk.rain_bump(5, 10, RULE) == 1        # one intense hour is enough
    assert risk.rain_bump(100, 0, RULE) == 2
    assert risk.rain_bump(0, 25, RULE) == 2


def test_combine_caps_and_green_limit():
    assert risk.combine(0.9, 200, 30, RULE)["level"] == "red"        # capped at red
    assert risk.combine(0.6, 60, 0, RULE)["level"] == "red"          # orange + 1
    assert risk.combine(0.1, 200, 30, RULE)["level"] == "yellow"     # green gets at most +1
    assert risk.combine(0.3, 0, 0, RULE)["level"] == "yellow"
    assert risk.combine(0.3, None, None, RULE)["rain_bump"] == 0     # no rain data -> static only


def test_parse_open_meteo_splits_past_and_future():
    times = [f"2026-12-24T{h:02d}:00" for h in range(24)]
    precip = [1.0] * 12 + [2.0] * 12
    data = {"hourly": {"time": times, "precipitation": precip}}
    cells = risk.parse_open_meteo(data, [(33.9, 73.4)], RULE, datetime(2026, 12, 24, 12, tzinfo=timezone.utc))
    c = cells[0]
    assert c.past_mm == 12.0 and c.forecast_mm == 24.0 and c.hourly_max == 2.0 and c.total == 36.0


def test_grid_covers_study_area():
    pts = risk.grid_points()
    assert len(pts) == 8 * 9
    assert min(p[0] for p in pts) > 33.75 and max(p[0] for p in pts) < 34.15
    assert min(p[1] for p in pts) > 73.20 and max(p[1] for p in pts) < 73.65


def test_reasons_use_stream_distance_and_model_factors():
    from api.app.state import reasons_for
    seg = {"reasons": {"slope_p90": 41.6, "dist_stream": 60.0, "dist_fault": 5000.0,
                       "top_factors": [{"feature": "slope", "effect": "raises"},
                                       {"feature": "twi", "effect": "raises"}]}}
    codes = [r["code"] for r in reasons_for(seg, None)]
    assert codes == ["slope", "model_factor", "model_factor", "near_river"]   # fault far away: not listed
    assert reasons_for(seg, None)[0]["value"] == 42
    old = {"reasons": {"dist_river": 100.0}}                                    # older files: OSM river distance
    assert [r["code"] for r in reasons_for(old, None)] == ["near_river"]
