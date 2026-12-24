"""Scheduled imports, with a simulated S3."""
from datetime import timedelta

import boto3
import pandas as pd
import pytest
from moto import mock_aws

BUCKET = "drop-bucket"


def csv(n=30, **extra) -> bytes:
    return pd.DataFrame({"n": [*range(n), 0], "city": [" Pune"] * (n + 1), **extra}).to_csv(index=False).encode()


def tick():
    """What the worker does every few seconds."""
    from enhancex import imports
    from enhancex.db import SessionLocal

    with SessionLocal() as db:
        return imports.run_due(db)


def make_due():
    from enhancex.db import ImportSchedule, SessionLocal

    with SessionLocal() as db:
        db.query(ImportSchedule).update({ImportSchedule.next_run_at: ImportSchedule.next_run_at - timedelta(days=2)})
        db.commit()


@pytest.fixture
def s3(world):
    """A project with a connected bucket. `put` adds a file to it."""
    w = world
    with mock_aws():
        client = boto3.client("s3", region_name="us-east-1")
        client.create_bucket(Bucket=BUCKET)
        pid = w["mgr"].post("/projects", {"name": "Drops", "bronze": [w["bron"].id], "silver": [w["silv"].id], "gold": [w["gold"].id]}, 201)["id"]
        c = w["mgr"].post(f"/projects/{pid}/s3-connections", {"name": "Drop", "bucket": BUCKET, "prefix": "in/"}, 201)["id"]
        yield pid, c, lambda key, body=None: client.put_object(Bucket=BUCKET, Key=key, Body=csv() if body is None else body)
        if w["mgr"].get(f"/projects/{pid}")["status"] == "active":
            w["mgr"].post(f"/projects/{pid}/complete")


def names(w, pid):
    return [d["name"] for d in reversed(w["bron"].get(f"/projects/{pid}/datasets"))]


def test_new_files_come_in_once(world, s3):
    w, (pid, c, put) = world, s3
    put("in/sales/old.csv")
    path, body = f"/projects/{pid}/imports", {"name": "Sales", "connection_id": c, "folder": "/sales", "name_contains": "SALE"}
    put("in/sales/old_sale.csv")
    sid = w["mgr"].post(path, body, 201)["id"]
    assert tick() == 0  # files from before the schedule are left alone

    put("in/sales/sale_1.csv")
    for elsewhere in ("in/sale_2.csv", "secret/sales/sale_3.csv", "in/sales/other.csv", "in/sales/sale.txt", "in/salesmen/sale_4.csv", "in/sales/enhancex/0a1b2c3d/sale_5.csv"):
        put(elsewhere)
    assert tick() == 0  # not due yet
    w["mgr"].post(f"/imports/{sid}/run")
    assert tick() == 1 and names(w, pid) == ["sale_1.csv"]
    make_due()
    assert tick() == 0  # already here
    put("in/sales/sale_1.csv", csv(40))
    make_due()
    assert tick() == 1  # a changed file is a new version
    d = w["silv"].get(f"/projects/{pid}/datasets")
    assert [(x["version"], x["automatic"], x["handoff"]["status"]) for x in d] == [("latest", True, "pending"), ("previous", True, "pending")]
    assert w["silv"].unlock(d[0]["id"])  # the key file was mailed

    seen = w["silv"].get(path)
    assert seen["schedules"][0]["imported"] == 2 and seen["schedules"][0]["place"] == f"{BUCKET}/in/sales/"
    events = [b["event"] for b in w["mgr"].get(f"/projects/{pid}/ledger")]
    assert events.count("AUTO_IMPORTED") == 2 and "IMPORT_SCHEDULE_CHANGED" in events
    assert w["mgr"].post(f"/projects/{pid}/ledger/verify")["ok"]

    w["mgr"].call("DELETE", f"/imports/{sid}")
    w["mgr"].post(path, {**body, "include_existing": True}, 201)
    assert tick() == 1 and names(w, pid)[-1] == "old_sale.csv"  # what came in before does not come in twice


def test_recipe_runs_on_unlock(world, s3):
    w, (pid, c, put) = world, s3
    silver = w["silv"]
    put("in/a.csv")
    schedule = w["mgr"].post(f"/projects/{pid}/imports", {"name": "All", "connection_id": c, "include_existing": True}, 201)["id"]
    assert tick() == 1
    d = silver.get(f"/projects/{pid}/datasets")[0]["id"]
    s = silver.unlock(d)
    assert silver.get(f"/sessions/{s}")["steps"] == []
    for f, columns in (("remove_duplicates", {}), ("trim_spaces", {"columns": ["city"]}), ("fill_missing", {"columns": ["n"], "method": "median"})):
        silver.post(f"/sessions/{s}/filters/apply", {"filter": f, "params": columns})
    recipe = silver.post(f"/sessions/{s}/recipes", {"name": "Tidy"}, 201)["id"]
    w["mgr"].call("PATCH", f"/imports/{schedule}", 404, json={"recipe_id": "nope"})
    w["mgr"].call("PATCH", f"/imports/{schedule}", json={"recipe_id": recipe})

    put("in/b.csv")
    put("in/c.csv", pd.DataFrame({"n": [1, 1]}).to_csv(index=False).encode())  # no city column
    make_due()
    assert tick() == 2
    ids = {x["name"]: x["id"] for x in silver.get(f"/projects/{pid}/datasets")}

    def opened(name):
        return silver.post(f"/datasets/{ids[name]}/unlock", {"key": silver.open_key(silver.key_file(ids[name]))})

    r = opened("b.csv")
    st = silver.get(f"/sessions/{r['session_id']}")
    assert (r["recipe"], r["skipped"], st["current"], st["profile"]["duplicates"]) == ("Tidy", [], 3, 0)
    assert silver.post(f"/sessions/{r['session_id']}/goto/0")["profile"]["duplicates"] == 1  # the raw data is still there
    r = opened("c.csv")
    assert len(r["skipped"]) == 1 and silver.get(f"/sessions/{r['session_id']}")["current"] == 2


def test_bad_files_and_outages(world, s3, monkeypatch):
    from enhancex import imports, service

    w, (pid, c, put) = world, s3
    sid = w["mgr"].post(f"/projects/{pid}/imports", {"name": "All", "connection_id": c}, 201)["id"]
    put("in/1_empty.csv", b"")
    put("in/2_fake.xlsx", b"not excel")
    put("in/3_good.csv")
    make_due()
    assert tick() == 1 and names(w, pid) == ["3_good.csv"]  # bad files do not hold up good ones
    files = w["bron"].get(f"/projects/{pid}/imports")["files"]
    assert {f["file"]: f["error"] for f in files if f["status"] == "failed"} == {"1_empty.csv": "The file is empty", "2_fake.xlsx": "The content of this file is not xlsx"}

    def alerts():
        return [a["message"] for a in w["bron"].get("/alerts") if "Drops" in a["message"]]

    assert sum("1_empty.csv" in a for a in alerts()) == 1
    make_due()
    tick()
    assert sum("1_empty.csv" in a for a in alerts()) == 1  # a bad file is not tried again

    real = service.s3_client
    put("in/4_later.csv")

    class Broken:
        def get_paginator(self, _):
            from botocore.exceptions import EndpointConnectionError

            raise EndpointConnectionError(endpoint_url="https://s3")

    monkeypatch.setattr(service, "s3_client", lambda *_: Broken())
    for _ in range(2):
        make_due()
        assert tick() == 0
    assert "AWS refused" in w["mgr"].get(f"/projects/{pid}/imports")["schedules"][0]["error"]
    assert sum("is not working" in a for a in alerts()) == 1  # told once, not every time
    monkeypatch.setattr(service, "s3_client", real)
    monkeypatch.setattr(imports, "FILES_PER_RUN", 2)
    for n in (5, 6):
        put(f"in/{n}.csv", csv(n))
    make_due()
    assert tick() == 2 and tick() == 1  # recovers, and the rest follow straight away
    assert w["mgr"].get(f"/projects/{pid}/imports")["schedules"][0]["error"] == ""

    put("in/7.csv")
    w["mgr"].call("PATCH", f"/imports/{sid}", json={"active": False})
    w["mgr"].post(f"/imports/{sid}/run", expect=409)
    make_due()
    assert tick() == 0


def test_who_may_schedule(world, s3):
    w, (pid, c, _) = world, s3
    path, body = f"/projects/{pid}/imports", {"name": "X", "connection_id": c}
    for who, status in ((w["bron"], 403), (w["acme"], 403), (w["rival_mgr"], 404)):
        who.post(path, body, status)
    w["mgr"].post(path, {**body, "connection_id": "other"}, 404)
    w["mgr"].post(path, {**body, "every_minutes": 1}, 422)
    gone = w["mgr"].post(f"/projects/{pid}/s3-connections", {"name": "Gone", "bucket": "no-such-bucket"}, 201)["id"]
    assert "AWS refused" in w["mgr"].post(path, {**body, "connection_id": gone}, 502)["detail"]
    sid = w["mgr"].post(path, body, 201)["id"]
    w["rival_mgr"].call("PATCH", f"/imports/{sid}", 404, json={"active": False})
    w["bron"].call("DELETE", f"/imports/{sid}", 403)
    w["rival_silv"].get(path, 404)


def test_connections_can_be_changed_and_deleted(world, s3):
    w, (pid, c, put) = world, s3
    url, right = f"/s3-connections/{c}", {"name": "Drop", "bucket": BUCKET, "prefix": "in/"}

    def connections(who="mgr"):
        return w[who].get(f"/projects/{pid}")["connections"]

    put("in/a.csv")
    w["mgr"].call("PUT", url, json={**right, "name": "Typo", "prefix": "Folder in/"})
    assert connections()[0]["prefix"] == "Folder in/" and w["bron"].get(f"{url}/files")["files"] == []
    w["mgr"].call("PUT", url, json=right)
    assert [f["key"] for f in w["bron"].get(f"{url}/files")["files"]] == ["in/a.csv"]
    assert "role_arn" in connections()[0] and "role_arn" not in connections("bron")[0]
    for who, status in (("bron", 403), ("acme", 403), ("rival_mgr", 404)):
        w[who].call("PUT", url, status, json=right)
        w[who].call("DELETE", url, status)
    w["mgr"].call("PUT", url, 422, json={**right, "bucket": "Not A Bucket"})

    # a schedule keeps its folder, but the name, region and role can change
    sid = w["mgr"].post(f"/projects/{pid}/imports", {"name": "Nightly", "connection_id": c, "include_existing": True}, 201)["id"]
    assert tick() == 1
    assert "Nightly" in w["mgr"].call("PUT", url, 409, json={**right, "prefix": "other/"})["detail"]
    assert "Nightly" in w["mgr"].call("DELETE", url, 409)["detail"]
    w["mgr"].call("PUT", url, json={**right, "name": "Renamed"})
    w["mgr"].call("DELETE", f"/imports/{sid}")

    w["mgr"].call("DELETE", url)
    assert connections() == [] and names(w, pid) == ["a.csv"]
    assert [f["file"] for f in w["bron"].get(f"/projects/{pid}/imports")["files"]] == ["a.csv"]  # the history stays
    w["bron"].get(f"{url}/files", 404)
    w["mgr"].call("PUT", url, 404, json=right)
    w["mgr"].call("DELETE", url, 404)
    w["bron"].post(f"/projects/{pid}/datasets/import", {"connection_id": c, "key": "in/a.csv"}, 404)
    w["mgr"].post(f"/projects/{pid}/imports", {"name": "X", "connection_id": c}, 404)


def test_nothing_comes_in_when_the_project_or_subscription_ended(world, s3, monkeypatch):
    from enhancex import auth

    w, (pid, c, put) = world, s3
    w["mgr"].post(f"/projects/{pid}/imports", {"name": "X", "connection_id": c}, 201)
    put("in/a.csv")
    monkeypatch.setattr(auth, "subscription_active", lambda *_: False)
    make_due()
    assert tick() == 0
    monkeypatch.undo()
    make_due()
    assert tick() == 1
    put("in/b.csv")
    w["mgr"].post(f"/projects/{pid}/complete")
    make_due()
    assert tick() == 0
