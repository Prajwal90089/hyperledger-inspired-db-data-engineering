"""Notebook containers: results, charts and isolation."""
import base64
import os

import pandas as pd
import pytest

from .conftest import SHM


@pytest.fixture(scope="module")
def nb(project):
    p = project["silv"]
    sid = p.unlock(project["raw"])
    yield lambda code, expect=200, **kw: p.post(f"/sessions/{sid}/cells/run", {"code": code, **kw}, expect), p, sid
    p.call("DELETE", f"/sessions/{sid}")


def test_results_and_charts(nb):
    run, p, sid = nb
    r = run("x = 41\nprint('hi')\ndf.head(3)")
    assert [o["type"] for o in r["outputs"]] == ["stream", "table"] and r["outputs"][1]["total"] == 3
    assert run("x + 1")["outputs"][0]["text"] == "42"  # state is kept between cells
    r = run("sns.histplot(df['price'])\nplt.title('Prices')\nplt.show()\nplt.plot([1,2,3])", theme="dark")
    images = [o for o in r["outputs"] if o["type"] == "image"]
    assert len(images) == 2 and all(base64.b64decode(i["png"]).startswith(b"\x89PNG") for i in images)
    r = run("df.nope")
    assert not r["ok"] and r["outputs"][-1]["name"] == "AttributeError"
    assert run("import scipy, sklearn, statsmodels; 1")["ok"]


def test_save_and_reload(nb):
    run, p, sid = nb
    n = p.get(f"/sessions/{sid}")["current"]
    r = run("save(df.drop_duplicates())")
    assert r["state"]["current"] == n + 1 and r["state"]["profile"]["duplicates"] == 0
    p.post(f"/sessions/{sid}/filters/apply", {"filter": "drop_columns", "params": {"columns": ["rooms"]}})
    assert run("'rooms' in load()")["outputs"][0]["text"] == "False"


def test_isolation(nb):
    run, p, sid = nb
    r = run("import socket\nsocket.create_connection(('1.1.1.1', 443), 2)")
    assert not r["ok"] and r["outputs"][-1]["name"] == "OSError"
    r = run("import os\n(os.getuid(), [k for k in os.environ if k.startswith(('EX_', 'AWS', 'ANTHROPIC'))], os.listdir('/in'), os.path.exists('/var/run/docker.sock'))")
    assert r["outputs"][0]["text"] == "(10001, [], ['data.parquet'], False)"
    assert run("open('/in/data.parquet', 'wb')")["outputs"][-1]["name"] == "OSError"
    assert run("open('/etc/x', 'w')")["outputs"][-1]["name"] in ("OSError", "PermissionError")
    secret = SHM / "secret.parquet"
    pd.DataFrame({"s": ["other company"]}).to_parquet(secret)
    n = p.get(f"/sessions/{sid}")["current"]
    r = run(f"import os\nsave(df)\nos.remove('/out/next.parquet')\nos.symlink('{secret}', '/out/next.parquet')")
    assert "state" not in r and p.get(f"/sessions/{sid}")["current"] == n


def test_runaway_cell_and_memory(nb):
    run, *_ = nb
    r = run("keep = 5\nwhile True: pass")
    assert r["outputs"][-1]["name"] == "Stopped"
    assert run("keep")["outputs"][0]["text"] == "5"  # stopping a cell keeps the state
    run("x = bytearray(8 * 1024**3)", 503)
    assert run("1 + 1")["ok"]  # restarts by itself


def test_lock_removes_everything_a_notebook_wrote(project):
    p = project["silv2"]
    sid = p.unlock(project["raw"])
    assert (SHM / sid).exists()
    code = "os = __import__('os')\nos.makedirs('/out/a/b')\ndf.to_csv('/out/a/b/copy.csv')\nos.chmod('/out/a/b', 0)\nos.chmod('/out/a', 0o500)"
    assert p.post(f"/sessions/{sid}/cells/run", {"code": code})["ok"]
    p.call("DELETE", f"/sessions/{sid}")
    assert not (SHM / sid).exists()


def test_works_with_the_strict_file_mask_of_the_service(project):
    """The systemd service uses UMask=0077, and the notebook runs as another user."""
    old = os.umask(0o077)
    try:
        silver = project["silv2"]
        sid = silver.unlock(project["raw"])
        r = silver.post(f"/sessions/{sid}/cells/run", {"code": "len(df)"})
        assert r["ok"] and r["outputs"][0]["text"] == "403"
        silver.call("DELETE", f"/sessions/{sid}")
    finally:
        os.umask(old)
