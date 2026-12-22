"""Integration setup. Needs Postgres, Besu (infra/besu/dev-network.sh) and Docker. See docs/install."""
import argparse
import base64
import email
import json
import os
import re
import shutil
import tempfile
import time
from pathlib import Path

import numpy as np
import pandas as pd
import psycopg
import pyotp
import pytest

ADMIN_DB = os.environ.get("TEST_POSTGRES", "postgresql://enhancex:dev@127.0.0.1:5433/postgres")
TMP = Path(tempfile.mkdtemp(prefix="enhancex-test-"))
SHM = Path(tempfile.mkdtemp(prefix="enhancex-test-", dir="/dev/shm" if Path("/dev/shm").exists() else None))
os.environ.update({
    "EX_DATABASE_URL": ADMIN_DB.replace("postgresql://", "postgresql+psycopg://").rsplit("/", 1)[0] + "/enhancex_test", "EX_DATA_DIR": str(TMP / "data"),
    "EX_VAULT_DIR": str(TMP / "vault"), "EX_WORKSPACE_DIR": str(SHM), "EX_MASTER_KEY_FILE": str(TMP / "master.key"), "EX_CHAIN_WRITER_KEY_FILE": str(TMP / "writer.key"),
    "EX_MAIL_DIR": str(TMP / "mail"), "EX_COOKIE_SECURE": "false", "EX_S3_ALLOW_PLATFORM_CREDENTIALS": "true", "EX_NOTEBOOK_CELL_TIMEOUT": "6", "EX_ANTHROPIC_API_KEY": "",
    "AWS_ACCESS_KEY_ID": "test", "AWS_SECRET_ACCESS_KEY": "test",
})


def pytest_sessionfinish():
    shutil.rmtree(TMP, ignore_errors=True)
    shutil.rmtree(SHM, ignore_errors=True)


@pytest.fixture(scope="session")
def server():
    with psycopg.connect(ADMIN_DB, autocommit=True) as c:
        c.execute("drop database if exists enhancex_test with (force)")
        c.execute("create database enhancex_test")
    from enhancex import cli
    from enhancex.chain import Chain
    from enhancex.config import settings

    cli.init_keys(None)
    cli.migrate(None)
    os.environ["EX_CHAIN_FACTORY_ADDRESS"] = settings().chain_factory_address = Chain().deploy_factory()
    from enhancex.main import app

    yield app
    from enhancex import kernel

    for sid in list(kernel.kernels):
        kernel.stop(sid)


def worker():
    from enhancex import worker as w

    while w.run_once():
        pass


def mails(to: str) -> list:
    worker()
    out = [email.message_from_bytes(f.read_bytes()) for f in sorted((TMP / "mail").glob("*.eml"))]
    return [m for m in out if m["To"] == to]


class Person:
    """A browser: keeps cookies, private keys and mailed key files, like the web app does."""

    def __init__(self, app, address: str):
        from fastapi.testclient import TestClient

        self.http, self.address, self.secret = TestClient(app, headers={"X-EnhanceX": "1"}), address, None

    def call(self, method, path, expect=200, **kw):
        r = self.http.request(method, "/api/v1" + path, **kw)
        assert r.status_code == expect, f"{method} {path}: {r.status_code} {r.text[:500]}"
        return r.json() if "json" in r.headers.get("content-type", "") else r.content

    def get(self, path, expect=200, **kw):
        return self.call("GET", path, expect, **kw)

    def post(self, path, body=None, expect=200):
        return self.call("POST", path, expect, json=body or {})

    def join(self, password="correct horse battery"):
        body = mails(self.address)[-1].get_payload(decode=True) or mails(self.address)[-1].get_payload(0).get_payload(decode=True)
        token = re.search(r"set-password#(\S+)", body.decode()).group(1)
        self.post("/auth/reset-password", {"token": token, "password": password})
        self.password = password
        me = self.post("/auth/login", {"email": self.address, "password": password})
        return self.mfa() if me["next"] == "mfa_setup" else me

    def mfa(self):
        self.secret = self.post("/auth/mfa/setup")["secret"]
        return self.post("/auth/mfa/verify", {"code": pyotp.TOTP(self.secret).now()})

    def make_keys(self):
        from cryptography.hazmat.primitives import serialization as s
        from cryptography.hazmat.primitives.asymmetric import ec, rsa

        self.rsa, self.ec = rsa.generate_private_key(65537, 3072), ec.generate_private_key(ec.SECP256R1())
        spki = lambda k: base64.b64encode(k.public_key().public_bytes(s.Encoding.DER, s.PublicFormat.SubjectPublicKeyInfo)).decode()  # noqa: E731
        self.call("PUT", "/users/me/public-key", json={"encryption_public_key": spki(self.rsa), "signing_public_key": spki(self.ec), "password": self.password})

    def sign(self, statement: str) -> str:
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.asymmetric import ec, utils

        r, s = utils.decode_dss_signature(self.ec.sign(statement.encode(), ec.ECDSA(hashes.SHA256())))
        return base64.b64encode(r.to_bytes(32, "big") + s.to_bytes(32, "big")).decode()

    def key_file(self, dataset_id: str) -> dict:
        found = [json.loads(p.get_payload(decode=True)) for m in mails(self.address) for p in m.walk() if p.get_filename()]
        return [f for f in found if f["blockId"] == dataset_id][-1]

    def open_key(self, file: dict) -> str:
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.asymmetric import padding

        oaep = padding.OAEP(mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=None)
        return base64.b64encode(self.rsa.decrypt(base64.b64decode(file["wrappedKey"]), oaep)).decode()

    def unlock(self, dataset_id: str, expect=200) -> str:
        return self.post(f"/datasets/{dataset_id}/unlock", {"key": self.open_key(self.key_file(dataset_id))}, expect).get("session_id")

    def decide(self, handoff: dict, dataset: dict, accept=True, reason="", expect=200):
        word = "accept" if accept else "reject"
        sig = self.sign(f"enhancex:v1:handoff:{handoff['id']}:{word}:{dataset['sha256']}:{reason}")
        return self.post(f"/handoffs/{handoff['id']}/decide", {"accept": accept, "reason": reason, "signature": sig}, expect)

    def decide_export(self, export_id: str, sha: str, accept=True, reason=""):
        word = "accept" if accept else "reject"
        return self.post(f"/exports/{export_id}/decide", {"accept": accept, "reason": reason, "signature": self.sign(f"enhancex:v1:export:{export_id}:{word}:{sha}:{reason}")})


def wait_for(check, seconds=30):
    end = time.time() + seconds
    while time.time() < end:
        if check():
            return
        time.sleep(0.5)
    raise AssertionError("timed out")


@pytest.fixture(scope="session")
def world(server):
    """One company with a manager and people for each team."""
    import contextlib
    import io

    from enhancex import cli

    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        cli.bootstrap(argparse.Namespace(email="root@x.com", name="Root"))
    w = {"app": server, "temp": re.search(r"password: (\S+)", out.getvalue()).group(1)}
    root = w["root"] = Person(server, "root@x.com")
    me = root.post("/auth/login", {"email": "root@x.com", "password": w["temp"]})
    assert me["next"] == "change_password"
    root.get("/companies", 403)
    Person(server, "root@x.com").post("/auth/login", {"email": "root@x.com", "password": w["temp"]}, 401)  # one login only
    assert root.post("/auth/change-password", {"current": w["temp"], "new": "a much better password"})["next"] == "mfa_setup"
    root.get("/companies", 403)
    assert root.mfa()["next"] == "ready"
    for c, name in (("acme", "Acme"), ("rival", "Rival")):
        w[c + "_id"] = root.post("/companies", {"name": name, "admin_name": "Ada", "admin_email": f"admin@{c}.com"}, 201)["id"]
        admin = w[c] = Person(server, f"admin@{c}.com")
        admin.join()
        for who, role in (("mgr", "manager"), ("bron", "employee"), ("silv", "employee"), ("silv2", "employee"), ("gold", "employee")):
            u = admin.post("/users", {"name": who.title(), "email": f"{who}@{c}.com", "role": role}, 201)
            person = Person(server, f"{who}@{c}.com")
            person.join()
            person.id = u["id"]
            person.make_keys()
            w[who if c == "acme" else "rival_" + who] = person
    return w


def raw_csv(n=400) -> bytes:
    r = np.random.default_rng(0)
    size = r.normal(100, 20, n)
    df = pd.DataFrame({"sale_id": range(n), "size": size.round(1), "rooms": r.integers(1, 6, n), "city": r.choice([" Delhi", "Pune", "\\N"], n), "price": (size * 50 + r.normal(0, 600, n)).round(0)})
    df["sold"] = np.where(df.price > df.price.median(), "yes", "no")
    df.loc[5, "size"] = None
    df.loc[9, "price"] = 9_999_999
    return pd.concat([df, df.iloc[:3]]).to_csv(index=False).encode()


@pytest.fixture(scope="session")
def project(world):
    w = world
    w["pid"] = w["mgr"].post("/projects", {"name": "Houses", "bronze": [w["bron"].id], "silver": [w["silv"].id, w["silv2"].id], "gold": [w["gold"].id]}, 201)["id"]
    r = w["bron"].call("POST", f"/projects/{w['pid']}/datasets/upload?filename=houses.csv", 201, content=raw_csv())
    w["raw"] = r["id"]
    return w
