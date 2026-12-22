"""Quality rules: set by the manager, enforced by the server."""
import pandas as pd
import pytest

from enhancex import data, filters
from enhancex.quality import Rules, check


def results(df, **rules):
    return [r["ok"] for r in check(Rules(**rules), data.profile(df))]


def test_each_rule():
    good = pd.DataFrame({"a": range(100), "b": ["x", "y"] * 50})
    bad = pd.concat([good.assign(b=[None] * 6 + ["x"] * 94), good.assign(b="x").tail(3)])
    everything = {"min_score": 99.9, "no_duplicates": True, "max_missing_pct": 5, "min_rows": 100, "required_columns": ["a", "b"]}
    assert results(good, **everything) == [True] * 5
    assert results(bad.drop(columns="a"), **everything | {"min_rows": 104}) == [False] * 5
    assert check(Rules(), data.profile(good)) == [] and not Rules().used() and not Rules(min_rows=5, applies_to=[]).used()


def test_limits_are_exact():
    df = pd.DataFrame({"a": [None] * 501 + [1.0] * 9499})  # 5.01% missing is shown as 5.0%
    assert results(df, max_missing_pct=5) == [False]
    assert results(df.iloc[1:], max_missing_pct=5.001) == [True]
    assert results(pd.DataFrame({"a": ["-", "x"]}), max_missing_pct=10) == [False]  # hidden blanks count


def test_masking_satisfies_the_personal_details_rule():
    df = pd.DataFrame({"phone": [f"98{i:08d}" for i in range(50)], "email": [f"p{i}@example.com" for i in range(50)]})
    assert results(df.astype("str"), no_personal_details=True) == [False]
    masked = filters.run("mask_column", {"columns": ["phone", "email"], "visible": 2}, df)[0]
    assert results(masked, no_personal_details=True) == [True]


@pytest.fixture
def small(world):
    """A project of its own, so the rules do not affect the other tests."""
    w = world
    pid = w["mgr"].post("/projects", {"name": "Rules", "bronze": [w["bron"].id], "silver": [w["silv"].id], "gold": [w["gold"].id]}, 201)["id"]
    body = pd.DataFrame({"n": [*range(60), 0], "city": ["Pune", "Delhi", "Mumbai"] * 20 + ["Pune"]}).to_csv(index=False).encode()
    raw = w["bron"].call("POST", f"/projects/{pid}/datasets/upload?filename=r.csv", 201, content=body)["id"]
    sid = w["silv"].unlock(raw)
    d = next(x for x in w["silv"].get(f"/projects/{pid}/datasets") if x["id"] == raw)
    w["silv"].decide(d["handoff"], d)
    return pid, sid


def test_rules_stop_a_handoff(world, small):
    w, (pid, sid) = world, small
    path, rules = f"/projects/{pid}/quality-rules", {"no_duplicates": True, "required_columns": [" n ", "n", "city"], "applies_to": ["gold_layer"]}
    for who, status in ((w["silv"], 403), (w["acme"], 403), (w["rival_mgr"], 404)):
        who.call("PUT", path, status, json=rules)
    for wrong in ({"min_score": 101}, {"min_rows": 0}, {"applies_to": ["raw"]}):
        w["mgr"].call("PUT", path, 422, json=wrong)
    saved = w["mgr"].call("PUT", path, json=rules)
    assert saved["required_columns"] == ["n", "city"] and w["silv"].get(f"/projects/{pid}")["quality_rules"] == saved
    assert any("quality rules" in a["message"] for a in w["silv"].get("/alerts"))
    assert w["mgr"].get(f"/projects/{pid}/ledger")[-1]["event"] == "QUALITY_RULES_SET"

    silver = w["silv"]
    q = silver.get(f"/sessions/{sid}")["quality"]
    assert q["applies_to"] == ["gold_layer"] and [c["ok"] for c in q["checks"]] == [False, True]
    gold = {"category": "gold_layer", "name": "For Gold", "acknowledge": True}
    before = len(silver.get(f"/projects/{pid}/datasets"))
    assert "No duplicate rows" in silver.post(f"/sessions/{sid}/save", gold, 422)["detail"]  # "save anyway" does not help
    assert len(silver.get(f"/projects/{pid}/datasets")) == before
    silver.post(f"/sessions/{sid}/save", {**gold, "category": "business_ready"}, 201)  # the rules do not cover this kind

    st = silver.post(f"/sessions/{sid}/filters/apply", {"filter": "remove_duplicates", "params": {}})
    assert all(c["ok"] for c in st["quality"]["checks"])
    assert "Not found: city" in silver.post(f"/sessions/{sid}/save", {**gold, "columns": ["n"]}, 422)["detail"]  # checked on what is really saved
    new = silver.post(f"/sessions/{sid}/save", gold, 201)["id"]
    assert next(x for x in silver.get(f"/projects/{pid}/datasets") if x["id"] == new)["summary"]["rules_passed"] == 2

    w["mgr"].call("PUT", path, json={})
    assert silver.get(f"/sessions/{sid}")["quality"] is None
    w["mgr"].post(f"/projects/{pid}/complete")
    w["mgr"].call("PUT", path, 409, json=rules)
