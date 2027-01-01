"""The complete flow of PROJECT.md section 13, plus the attacks that must fail."""
import threading

import boto3
import pyotp
import pytest
from fastapi import HTTPException
from moto import mock_aws
from sqlalchemy import select, text

from .conftest import Person, mails, raw_csv, worker


def dataset(person, w, id_):
    return next(d for d in person.get(f"/projects/{w['pid']}/datasets") if d["id"] == id_)


def test_access_rules(project):
    w = project
    assert any("Bronze" in a["message"] for a in w["bron"].get("/alerts"))
    for outsider in (w["rival"], w["rival_mgr"], w["rival_silv"]):
        for path in ("", "/datasets", "/ledger"):
            outsider.get(f"/projects/{w['pid']}{path}", 404)
    w["root"].get("/projects", 403)
    w["mgr"].get("/companies", 403)
    w["bron"].get("/users", 403)
    w["silv"].call("POST", f"/projects/{w['pid']}/datasets/upload?filename=x.csv", 403, content=b"a\n1\n")
    w["mgr"].post("/projects", {"name": "Bad", "bronze": [w["bron"].id], "silver": [w["bron"].id], "gold": [w["gold"].id]}, 422)
    w["mgr"].post("/projects", {"name": "Bad", "bronze": [w["rival_bron"].id], "silver": [w["silv"].id], "gold": [w["gold"].id]}, 422)
    from fastapi.testclient import TestClient

    assert TestClient(w["app"]).post("/api/v1/auth/logout").status_code == 403  # no CSRF header
    assert TestClient(w["app"]).get("/api/v1/projects").status_code == 401


def test_bad_uploads(project):
    w = project
    for name, body in (("a.exe", b"MZ"), ("a.csv", b""), ("a.xlsx", b"not a zip"), ("a.csv", b"a\0b")):
        w["bron"].call("POST", f"/projects/{w['pid']}/datasets/upload?filename={name}", 422, content=body)


def test_stored_file_is_encrypted_and_keys_are_guarded(project):
    from enhancex import service
    from enhancex.db import Dataset, SessionLocal

    w = project
    with SessionLocal() as db:
        body = service.path_of(db.get(Dataset, w["raw"])).read_bytes()
    assert b"Delhi" not in body and b"price" not in body
    file = w["silv"].key_file(w["raw"])
    key = w["silv"].open_key(file)
    with pytest.raises(ValueError):
        w["silv2"].open_key(file)  # a leaked email is useless to anyone else
    for thief in (w["gold"], w["bron"]):  # even with the opened key, the wrong team is refused
        thief.post(f"/datasets/{w['raw']}/unlock", {"key": key}, 403)
    w["rival_silv"].post(f"/datasets/{w['raw']}/unlock", {"key": key}, 404)
    w["mgr"].post(f"/datasets/{w['raw']}/unlock", {"key": key}, 403)
    w["silv"].post(f"/datasets/{w['raw']}/unlock", {"key": "A" * 43 + "="}, 403)
    assert not any("wrappedKey" not in str(m) and "@" not in m["To"] for m in mails("silv@acme.com"))


def test_full_flow(project):
    w, pid = project, project["pid"]
    silver = w["silv"]
    sid = silver.unlock(w["raw"])
    w["silv2"].get(f"/sessions/{sid}", 404)
    d = dataset(silver, w, w["raw"])
    silver.post(f"/sessions/{sid}/save", {"category": "gold_layer", "name": "early", "acknowledge": True}, 409)  # not accepted yet
    silver.post(f"/handoffs/{d['handoff']['id']}/decide", {"accept": True, "signature": w["gold"].sign("x")}, 400)
    silver.decide(d["handoff"], d)

    st = silver.get(f"/sessions/{sid}")
    assert st["profile"]["duplicates"] == 3 and st["profile"]["fixes"]
    for f, params in (("standardise_blanks", {"columns": ["city"]}), ("trim_spaces", {"columns": ["city"]}), ("remove_duplicates", {}),
                      ("fill_missing", {"columns": ["size"], "method": "median"}), ("fill_missing", {"columns": ["city"], "method": "mode"})):
        p = silver.post(f"/sessions/{sid}/filters/preview", {"filter": f, "params": params})
        assert p["code"] and p["charts"]
        st = silver.post(f"/sessions/{sid}/filters/apply", {"filter": f, "params": params})
        assert silver.get(f"/sessions/{sid}/steps/{st['current']}")["code"] == p["code"]
    assert st["steps"][-1]["measures"]["score"] == 100
    assert silver.post(f"/sessions/{sid}/goto/2")["profile"]["duplicates"] == 3
    assert silver.post(f"/sessions/{sid}/goto/5")["profile"]["duplicates"] == 0
    for c in ({"kind": "bar", "x": "city"}, {"kind": "histogram", "x": "size"}, {"kind": "scatter", "x": "size", "y": "price"}, {"kind": "box", "x": "city", "y": "size"}, {"kind": "line", "x": "rooms", "y": "price", "agg": "mean"}):
        assert silver.post(f"/sessions/{sid}/chart", c)["type"] == c["kind"]
    silver.post(f"/sessions/{sid}/recipes", {"name": "House clean-up"}, 201)
    business = silver.post(f"/sessions/{sid}/save", {"category": "business_ready", "name": "Houses clean"}, 201)["id"]

    silver.post(f"/sessions/{sid}/filters/apply", {"filter": "outliers", "params": {"columns": ["price"], "action": "remove"}})
    gold_id = silver.post(f"/sessions/{sid}/save", {"category": "gold_layer", "name": "Houses for models"}, 201)["id"]
    silver.post(f"/sessions/{sid}/save", {"category": "final", "name": "x"}, 403)
    silver.get(f"/sessions/{sid}/features", 403)

    gold = w["gold"]
    gs = gold.unlock(gold_id)
    d = dataset(gold, w, gold_id)
    gold.decide(d["handoff"], d)
    o = gold.get(f"/sessions/{gs}/features")
    assert o["correlation"] and {t["task"] for t in o["targets"]} == {"linear", "logistic"}
    lin = gold.post(f"/sessions/{gs}/features/suggest", {"target": "price", "task": "linear", "k": 2})
    # `sold` was worked out from the price, so it must not be suggested. Without it, the noise in the data limits R² to about 0.74.
    assert [x["column"] for x in lin["leakage"]] == ["sold"] and all("sold" not in s["columns"] for s in lin["sets"])
    assert "size" in lin["sets"][0]["columns"] and 0.65 < lin["sets"][0]["score"] < 0.85
    gold.post(f"/sessions/{gs}/features/suggest", {"target": "sold", "task": "logistic"})
    final = gold.post(f"/sessions/{gs}/save", {"category": "final", "name": "house_prices", "tag": "Linear Regression", "columns": [*lin["sets"][0]["columns"], "price"]}, 201)["id"]
    d = dataset(gold, w, final)
    assert d["tag"] == "Linear Regression"

    e = gold.post(f"/datasets/{final}/exports", {"destination": "download", "format": "csv"}, 201)["id"]
    gold.get(f"/exports/{e}/download", 403)
    gold.post(f"/exports/{e}/decide", {"accept": True, "signature": "x"}, 403)
    w["mgr"].decide_export(e, d["sha256"])
    body = gold.get(f"/exports/{e}/download")
    assert body.startswith(b"size") or b"price" in body.splitlines()[0]
    w["bron"].get(f"/exports/{e}/download", 404)
    silver.post(f"/datasets/{w['raw']}/exports", {"destination": "download"}, 409)

    with mock_aws():
        s3 = boto3.client("s3", region_name="us-east-1")
        s3.create_bucket(Bucket="client-bucket")
        s3.put_object(Bucket="client-bucket", Key="in/more.csv", Body=raw_csv())
        s3.put_object(Bucket="client-bucket", Key="secret/other.csv", Body=raw_csv())
        c = w["mgr"].post(f"/projects/{pid}/s3-connections", {"name": "Client", "bucket": "client-bucket", "prefix": "in/"}, 201)["id"]
        assert [f["key"] for f in w["bron"].get(f"/s3-connections/{c}/files")["files"]] == ["in/more.csv"]
        w["bron"].post(f"/projects/{pid}/datasets/import", {"connection_id": c, "key": "secret/other.csv"}, 403)
        w["second"] = w["bron"].post(f"/projects/{pid}/datasets/import", {"connection_id": c, "key": "in/more.csv"}, 201)["id"]
        e = silver.post(f"/datasets/{business}/exports", {"destination": "s3", "connection_id": c, "format": "xlsx"}, 201)["id"]
        for call in (("DELETE", {}), ("PUT", {"json": {"name": "Client", "bucket": "elsewhere"}})):  # the approval must reach the place that was asked for
            assert "export" in w["mgr"].call(call[0], f"/s3-connections/{c}", 409, **call[1])["detail"]
        assert w["mgr"].decide_export(e, dataset(silver, w, business)["sha256"])["status"] == "completed"
        assert any(o["Key"].endswith("Houses_clean.xlsx") for o in s3.list_objects_v2(Bucket="client-bucket")["Contents"])

    s2 = silver.unlock(w["second"])
    recipe = silver.get(f"/projects/{pid}/recipes")[0]
    r = silver.post(f"/sessions/{s2}/replay", {"recipe_id": recipe["id"]})
    assert r["current"] == 5 and not r["skipped"] and r["profile"]["score"] == 100
    d = dataset(silver, w, w["second"])
    silver.decide(d["handoff"], d, accept=False, reason="Wrong month")
    assert w["mgr"].get(f"/projects/{pid}")["progress"][0]["state"] == "needs_rework"
    silver.call("DELETE", f"/sessions/{s2}")
    silver.get(f"/sessions/{s2}", 410)


def test_ledger_matches_blockchain_and_detects_changes(project):
    from enhancex import service
    from enhancex.db import Dataset, SessionLocal, engine

    w = project
    worker()
    v = w["mgr"].post(f"/projects/{w['pid']}/ledger/verify")
    assert v["ok"], v
    assert v["on_chain"] == v["blocks"] > 10 and v["waiting"] == 0
    assert all(b["tx_hash"].startswith("0x") for b in w["mgr"].get(f"/projects/{w['pid']}/ledger"))
    for sql in ("update ledger_blocks set occurred_at = occurred_at + 1 where index = 2 and project_id = :p", "update peer_data set data_sha256 = repeat('0', 64) where id = :d"):
        with engine.connect() as c:
            args = {"p": w["pid"], "d": w["raw"]}
            old = c.execute(text("select data_sha256 from peer_data where id = :d"), args).scalar()
            c.execute(text(sql), {k: v for k, v in args.items() if ":" + k in sql})
            c.commit()
            assert not w["mgr"].post(f"/projects/{w['pid']}/ledger/verify")["ok"]
            c.execute(text("update peer_data set data_sha256 = :o where id = :d"), {"o": old, "d": w["raw"]})
            if "ledger" in sql:
                c.execute(text(sql.replace("+ 1", "- 1")), {"p": w["pid"]})
            c.commit()
    with SessionLocal() as db:
        path = service.path_of(db.get(Dataset, w["raw"]))
    original = path.read_bytes()
    path.write_bytes(original[:100] + bytes([original[100] ^ 1]) + original[101:])
    assert "changed" in str(w["mgr"].post(f"/projects/{w['pid']}/ledger/verify")["problems"])
    w["silv"].unlock(w["raw"], 422)
    path.write_bytes(original)
    assert w["mgr"].post(f"/projects/{w['pid']}/ledger/verify")["ok"]


def test_lost_and_stolen_keys(project):
    w, raw = project, project["raw"]
    old = w["silv"].open_key(w["silv"].key_file(raw))
    w["silv"].make_keys()  # lost everything: old key files no longer open
    with pytest.raises(ValueError):
        w["silv"].open_key(w["silv"].key_file(raw))
    r = w["silv"].post(f"/datasets/{raw}/recovery-requests", {"kind": "lost"}, 201)["id"]
    w["silv"].post(f"/recovery-requests/{r}/decide", {"approve": True}, 403)
    w["mgr"].post(f"/recovery-requests/{r}/decide", {"approve": True})
    w["silv"].unlock(raw)
    r = w["silv"].post(f"/datasets/{raw}/recovery-requests", {"kind": "stolen"}, 201)["id"]
    w["mgr"].post(f"/recovery-requests/{r}/decide", {"approve": True})
    w["silv"].post(f"/datasets/{raw}/unlock", {"key": old}, 403)
    w["silv"].unlock(raw)
    w["silv2"].unlock(raw)
    worker()
    assert w["mgr"].post(f"/projects/{w['pid']}/ledger/verify")["ok"]


def test_old_key_cannot_be_brought_back(project, monkeypatch):
    """Someone with access to the storage and database undoes the replacement of a stolen key."""
    from sqlalchemy import delete

    from enhancex import crypto, ledger, service
    from enhancex.config import settings
    from enhancex.db import Dataset, KeyRecord, LedgerBlock, SessionLocal

    w, silver, s = project, project["silv"], settings()
    raw = w["bron"].call("POST", f"/projects/{w['pid']}/datasets/upload?filename=rollback.csv", 201, content=raw_csv())["id"]
    old_key = silver.open_key(silver.key_file(raw))
    with SessionLocal() as db:
        d, k = db.get(Dataset, raw), service.active_key(db, db.get(Dataset, raw))
        before = (d.storage_path, d.ciphertext_sha256, k.id, service.path_of(d).read_bytes())
        start = db.query(LedgerBlock).filter_by(project_id=w["pid"]).count()
    r = silver.post(f"/datasets/{raw}/recovery-requests", {"kind": "stolen"}, 201)["id"]
    w["mgr"].post(f"/recovery-requests/{r}/decide", {"approve": True})
    worker()
    silver.unlock(raw)
    worker()

    def put(path, sha, key_id):
        with SessionLocal() as db:
            d = db.get(Dataset, raw)
            now = (d.storage_path, d.ciphertext_sha256, service.active_key(db, d).id)
            db.get(KeyRecord, now[2]).status = "revoked"
            db.flush()
            d.storage_path, d.ciphertext_sha256, db.get(KeyRecord, key_id).status = path, sha, "active"
            db.commit()
        return now

    (s.data_dir / before[0]).write_bytes(before[3])
    now = put(*before[:3])
    assert "Check now" in silver.post(f"/datasets/{raw}/unlock", {"key": old_key}, 409)["detail"]
    with monkeypatch.context() as m:  # the database's own ledger is enough while Besu is down
        m.setattr(s, "chain_rpc_urls", "http://127.0.0.1:1")
        silver.post(f"/datasets/{raw}/unlock", {"key": old_key}, 409)
    # Or they invent an entry that says the old key is the right one again.
    with SessionLocal() as db:
        fake = ledger.append(db, w["pid"], "KEY_ROTATED", {"dataset": raw, "old_fingerprint": "", "key_fingerprint": crypto.fingerprint(service.decode_key(old_key)), "ciphertext_sha256": before[1]}).id
        db.commit()
    silver.post(f"/datasets/{raw}/unlock", {"key": old_key}, 409)
    with SessionLocal() as db:
        db.delete(db.get(LedgerBlock, fake))
        db.commit()
    # A more careful attacker also removes the newest entries, which only the blockchain can show.
    with SessionLocal() as db:
        cut = list(db.scalars(select(LedgerBlock).where(LedgerBlock.project_id == w["pid"], LedgerBlock.index >= start)))
        rows = [{c.key: getattr(b, c.key) for c in LedgerBlock.__mapper__.column_attrs} for b in cut]
        db.execute(delete(LedgerBlock).where(LedgerBlock.id.in_([b.id for b in cut])))
        db.commit()
    silver.post(f"/datasets/{raw}/unlock", {"key": old_key}, 409)
    # Put everything right again: the new key works, and so does unlocking while Besu is down.
    with SessionLocal() as db:
        db.add_all([LedgerBlock(**r) for r in rows])
        db.commit()
    put(*now)
    (s.data_dir / before[0]).unlink()
    silver.post(f"/datasets/{raw}/unlock", {"key": old_key}, 403)
    silver.unlock(raw)
    new_key = silver.open_key(silver.key_file(raw))
    with monkeypatch.context() as m:
        m.setattr(s, "chain_rpc_urls", "http://127.0.0.1:1")
        silver.post(f"/datasets/{raw}/unlock", {"key": new_key})
    worker()
    assert w["mgr"].post(f"/projects/{w['pid']}/ledger/verify")["ok"]


def test_removed_key_entry_is_reported(project):
    from enhancex.db import engine

    w = project
    swap = "update ledger_blocks set event = :b where event = :a and project_id = :p"
    for a, b in (("KEY_ISSUED", "KEY_USED?"), ("DATASET_SAVED", "SAVED?")):
        with engine.begin() as c:
            c.execute(text(swap), {"a": a, "b": b, "p": w["pid"]})
        problems = w["mgr"].post(f"/projects/{w['pid']}/ledger/verify")["problems"]
        w["silv"].unlock(w["raw"], 409)
        with engine.begin() as c:
            c.execute(text(swap), {"a": b, "b": a, "p": w["pid"]})
        assert any("database record does not match" in x for x in problems)
    w["silv"].unlock(w["raw"])


def test_project_restored_from_an_old_backup(project, monkeypatch):
    from enhancex.chain import Chain
    from enhancex.config import settings

    w, real = project, Chain.tip
    monkeypatch.setattr(Chain, "tip", lambda self, address: (real(self, address)[0] + 1000, "0x"))  # the blockchain is ahead
    w["silv"].unlock(w["raw"], 409)
    monkeypatch.setattr(settings(), "restored_projects", f"other, {w['pid']}")
    w["silv"].unlock(w["raw"])


def test_removed_member_loses_access(project):
    w, raw = project, project["raw"]
    team = next(t for t in w["mgr"].get(f"/projects/{w['pid']}")["teams"] if t["layer"] == 2)
    sid, key = w["silv2"].unlock(raw), w["silv2"].open_key(w["silv2"].key_file(raw))
    assert w["mgr"].call("DELETE", f"/teams/{team['id']}/members/{w['silv2'].id}")["rotated"] >= 1
    w["silv2"].get(f"/sessions/{sid}", 410)
    w["silv2"].post(f"/datasets/{raw}/unlock", {"key": key}, 404)
    w["mgr"].post(f"/teams/{team['id']}/members", {"user_id": w["silv2"].id}, 201)
    w["silv2"].post(f"/datasets/{raw}/unlock", {"key": key}, 403)
    w["silv2"].unlock(raw)


def test_expired_subscription_is_read_only(world):
    from enhancex.db import engine

    w = world
    with engine.connect() as c:
        c.execute(text("update subscriptions set start_date = start_date - interval '400 days' where company_id = :c"), {"c": w["rival_id"]})
        c.commit()
    assert w["rival_mgr"].get("/projects") == []
    w["rival"].post("/users", {"name": "N", "email": "n@rival.com", "role": "employee"}, 402)
    w["root"].post(f"/companies/{w['rival_id']}/subscriptions", {"allotted_days": 30}, 201)
    w["rival"].post("/users", {"name": "N", "email": "n@rival.com", "role": "employee"}, 201)


def test_login_protection(world):
    w = world
    p = Person(w["app"], "gold@acme.com")
    for _ in range(8):
        p.post("/auth/login", {"email": "victim@acme.com", "password": "wrong"}, 401)
    p.post("/auth/login", {"email": "victim@acme.com", "password": "wrong"}, 429)
    mgr = Person(w["app"], "mgr@acme.com")
    assert mgr.post("/auth/login", {"email": "mgr@acme.com", "password": w["mgr"].password})["next"] == "mfa_verify"
    mgr.get("/projects", 403)
    mgr.post("/auth/mfa/setup", expect=409)
    mgr.post("/auth/mfa/verify", {"code": "000000"}, 400)
    code = pyotp.TOTP(w["mgr"].secret)
    import time

    mgr.post("/auth/mfa/verify", {"code": code.at(time.time() - 300)}, 400)


def test_no_plaintext_keys_in_database(project):
    from enhancex.db import Base, SessionLocal

    key = project["silv"].open_key(project["silv"].key_file(project["raw"]))
    with SessionLocal() as db:
        for table in Base.metadata.sorted_tables:
            for row in db.execute(select(table)):
                assert key not in str(tuple(row)), table.name


def test_cleanup_leaves_an_unlock_in_progress_alone(project, monkeypatch):
    from enhancex import workspace
    from enhancex.db import SessionLocal

    w, real = project, workspace.create

    def sweep():
        with SessionLocal() as db:
            workspace.sweep(db)

    cleaner = threading.Thread(target=sweep)

    def create_then_sweep(session_id, df):
        real(session_id, df)
        cleaner.start()  # as in the app, the cleaner is a thread of its own
        cleaner.join(2)

    monkeypatch.setattr(workspace, "create", create_then_sweep)
    s = w["silv2"].unlock(w["raw"])
    cleaner.join(10)
    assert not cleaner.is_alive() and w["silv2"].get(f"/sessions/{s}")["profile"]["rows"] == 403

    def fail(session_id, df):
        real(session_id, df)
        fail.folder = workspace.folder(session_id)
        raise HTTPException(500, "broken")

    monkeypatch.setattr(workspace, "create", fail)
    w["silv2"].unlock(w["raw"], 500)
    assert not fail.folder.exists()  # a failed unlock leaves nothing behind
    monkeypatch.undo()
    left = workspace.folder("left-by-a-crash")
    left.mkdir()
    monkeypatch.setattr(workspace, "UNLOCK_SECONDS", -1)
    sweep()
    assert not left.exists()
