"""Every example dataset and every experiment in it must really work."""
import pytest

from enhancex import data, features, filters, practice

ALL = [(s, e) for s, x in practice.SAMPLES.items() for e in x["experiments"]]


def table(sample):
    return data.read_raw(practice.file_of(sample), practice.SAMPLES[sample]["name"].rsplit(".", 1)[1])


def test_each_layer_has_examples():
    assert sorted(x["layer"] for x in practice.SAMPLES.values()) == [1, 1, 2, 2, 3, 3]
    assert all(len(x["experiments"]) >= 5 for x in practice.SAMPLES.values())


@pytest.mark.parametrize("sample,e", [(s, e) for s, e in ALL if e["filter"]], ids=lambda v: v if isinstance(v, str) else v["id"])
def test_filter_experiments(sample, e):
    before = table(sample)
    after, _, params = filters.run(e["filter"], e["params"], before)
    assert not after.equals(before)
    assert practice.finished(sample, [{"filter": e["filter"], "params": params}]) == [e["id"]]


def test_what_the_texts_promise():
    orders, sales, people = table("orders"), table("house_sales"), table("customers")
    copies = orders.duplicated(keep=False).sum()
    assert 0 < copies < orders["order_id"].duplicated(keep=False).sum()
    assert orders["city"].nunique() > orders["city"].str.strip().str.lower().nunique()
    assert sales["price"].mean() > 1.1 * sales["price"].median()
    assert data.profile(people)["missing_cells"] > 0 and (people["email"] == "not given").any()
    t = table("sensors")["temperature_c"]
    assert t.mean() - t[t < 60].mean() > 10 and abs(t.median() - t[t < 60].median()) < 0.5


def test_gold_examples():
    prices = features.suggest(table("house_prices"), "price", "linear", 5)
    assert [x["column"] for x in prices["leakage"]] == ["registration_tax"] and prices["sets"][0]["score"] > 0.6
    assert {x["column"]: x["vif"] for x in prices["scores"]}["area_sqm"] > 10
    churn = features.suggest(table("churn"), "left_company", "logistic", 4)
    assert [x["column"] for x in churn["leakage"]] == ["exit_refund"] and 0.65 < churn["sets"][0]["score"] < 0.97
    assert {"support_calls", "months_with_us"} <= {x["column"] for x in churn["scores"][:4]}


def test_practice_workspace(project):
    w, p = project, project["gold"]
    listed = p.get("/practice")
    assert len(listed) == 6 and not any(x["session_id"] for x in listed)
    w["mgr"].get("/practice", 403)
    p.post("/practice/nothing/start", expect=404)
    blocks = len(p.get(f"/projects/{w['pid']}/ledger"))
    sid = p.post("/practice/house_sales/start")["session_id"]  # any layer is open to everyone
    p.get(f"/sessions/{sid}/features", 403)
    w["silv"].get(f"/sessions/{sid}", 404)
    st = p.post(f"/sessions/{sid}/filters/apply", {"filter": "remove_duplicates", "params": {}})
    assert st["practice"]["finished"] == ["copies"] and st["profile"]["duplicates"] == 0
    for path, body in (("save", {"category": "gold_layer", "name": "x", "acknowledge": True}), ("recipes", {"name": "x"}), ("replay", {"recipe_id": "x"})):
        p.post(f"/sessions/{sid}/{path}", body, 409)
    again = p.post("/practice/house_sales/start")["session_id"]
    p.get(f"/sessions/{sid}", 410)
    assert p.get(f"/sessions/{again}")["profile"]["duplicates"] > 0
    assert p.call("GET", "/practice/orders/file").startswith(b"order_id,")
    assert len(p.get(f"/projects/{w['pid']}/ledger")) == blocks  # practice leaves no trace on the ledger
    p.call("DELETE", f"/sessions/{again}")


def test_notebook_experiments(project):
    p = project["gold"]
    for sample, e in ALL:
        if e["code"]:
            sid = p.post(f"/practice/{sample}/start")["session_id"]
            r = p.post(f"/sessions/{sid}/cells/run", {"code": e["code"]})
            assert r["ok"] and r["outputs"], (sample, r["outputs"])
            p.call("DELETE", f"/sessions/{sid}")
