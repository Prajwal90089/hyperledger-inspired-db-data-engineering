"""Unlocked data. Lives in memory-backed storage and is wiped when the session closes."""
import io
import json
import os
import shutil
import time
from datetime import timedelta
from pathlib import Path

import pandas as pd
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import data, kernel
from .auth import team_of
from .config import settings
from .db import Dataset, User, WorkSession, now

UNLOCK_SECONDS = 15 * 60  # more than the slowest unlock


def folder(session_id: str) -> Path:
    return settings().workspace_dir.resolve() / session_id


def create(session_id: str, df: pd.DataFrame):
    settings().workspace_dir.mkdir(parents=True, exist_ok=True, mode=0o711)
    f = folder(session_id)
    f.mkdir(mode=0o711)
    (f / "steps").mkdir(mode=0o700)
    (f / "in").mkdir()
    os.chmod(f / "in", 0o755)  # the notebook runs as another user, and mkdir would apply the service's strict umask
    data.write_parquet(df, f / "steps" / "0.parquet")
    publish(session_id, 0)


def publish(session_id: str, step: int):
    """Makes a step readable to the notebook."""
    f = folder(session_id)
    tmp = f / "in" / "data.tmp"
    shutil.copyfile(f / "steps" / f"{step}.parquet", tmp)
    os.chmod(tmp, 0o644)
    tmp.replace(f / "in" / "data.parquet")


def table(s: WorkSession, step: int | None = None) -> pd.DataFrame:
    return pd.read_parquet(folder(s.id) / "steps" / f"{s.current if step is None else step}.parquet")


def profile(s: WorkSession) -> dict:
    cache = folder(s.id) / "steps" / f"{s.current}.json"
    if cache.exists():
        return json.loads(cache.read_text())
    result = data.profile(table(s))
    cache.write_text(json.dumps(result))
    return result


def push(s: WorkSession, df: pd.DataFrame, step: dict):
    n = s.current + 1
    steps = folder(s.id) / "steps"
    (steps / f"{n}.json").unlink(missing_ok=True)
    data.write_parquet(df, steps / f"{n}.parquet")
    s.steps = [*s.steps[: s.current], step]
    s.current = n
    p = profile(s)
    s.steps = [*s.steps[:-1], {**step, "measures": {k: p[k] for k in data.MEASURES}}]
    publish(s.id, n)


def push_parquet(s: WorkSession, body: bytes, step: dict):
    try:
        df = pd.read_parquet(io.BytesIO(body))
    except Exception:  # noqa: BLE001 - untrusted file
        raise HTTPException(422, "The table from save() could not be read") from None
    if not len(df.columns):
        raise HTTPException(422, "The saved table has no columns")
    push(s, df, step)


def abandoned(f: Path) -> bool:
    """A folder gets its session only at the end of an unlock, so new ones are left alone for a while."""
    try:
        return time.time() - f.stat().st_ctime > UNLOCK_SECONDS
    except FileNotFoundError:
        return False


def open_session(db: Session, user: User, session_id: str) -> WorkSession:
    s = db.get(WorkSession, session_id)
    if not s or s.user_id != user.id:
        raise HTTPException(404, "Session not found")
    if s.status == "open" and not s.sample and not team_of(db, user, db.get(Dataset, s.dataset_id).project_id):
        close(db, s)
        db.commit()
    if s.status != "open" or not folder(s.id).exists():
        raise HTTPException(410, "This session has ended. " + ("Start the example again" if s.sample else "Unlock the dataset again to continue"))
    s.last_active_at = now()
    return s


def wipe(f):
    shutil.rmtree(f, ignore_errors=True)
    if f.exists():  # a notebook can make folders that only its own user may delete
        kernel.clear_output(f / "out")
        shutil.rmtree(f, ignore_errors=True)
    if f.exists():
        print(f"workspace {f.name} could not be removed completely")


def close(db: Session, s: WorkSession):
    kernel.stop(s.id)
    wipe(folder(s.id))
    s.status = "closed"


def sweep(db: Session):
    """Closes idle sessions and removes any workspace without an open session."""
    limit = now() - timedelta(minutes=settings().session_idle_minutes)
    for s in db.scalars(select(WorkSession).where(WorkSession.status == "open")):
        if s.last_active_at < limit or not folder(s.id).exists():
            close(db, s)
    db.commit()
    root = settings().workspace_dir
    folders = list(root.iterdir()) if root.exists() else []  # listed first, so a session saved meanwhile is still seen
    live = set(db.scalars(select(WorkSession.id).where(WorkSession.status == "open")))
    for f in folders:
        if f.name not in live and abandoned(f):
            wipe(f)
