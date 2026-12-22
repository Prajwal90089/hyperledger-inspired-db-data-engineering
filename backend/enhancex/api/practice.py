"""Practice workspaces: example data only, so there are no projects, keys, handoffs or ledger entries."""
from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import data, practice, workspace
from ..auth import require
from ..db import User, WorkSession, get_db

router = APIRouter(prefix="/practice")
employee = require("employee")


def known(sample: str) -> str:
    if sample not in practice.SAMPLES:
        raise HTTPException(404, "Example not found")
    return sample


def open_ones(db: Session, user: User, *where):
    return db.scalars(select(WorkSession).where(WorkSession.user_id == user.id, WorkSession.sample.is_not(None), WorkSession.status == "open", *where)).all()


@router.get("")
def examples(user: User = Depends(employee), db: Session = Depends(get_db)):
    running = {s.sample: s.id for s in open_ones(db, user) if workspace.folder(s.id).exists()}
    return [{**practice.public(x), "session_id": running.get(x)} for x in practice.SAMPLES]


@router.post("/{sample}/start")
def start(sample: str = Depends(known), user: User = Depends(employee), db: Session = Depends(get_db)):
    """Always begins with a fresh copy."""
    for old in open_ones(db, user, WorkSession.sample == sample):
        workspace.close(db, old)
    s = WorkSession(sample=sample, user_id=user.id, steps=[])
    db.add(s)
    db.flush()
    workspace.create(s.id, data.read_raw(practice.file_of(sample), practice.SAMPLES[sample]["name"].rsplit(".", 1)[1]))
    db.commit()
    return {"session_id": s.id}


@router.get("/{sample}/file")
def download(sample: str = Depends(known), _: User = Depends(employee)):
    return Response(practice.file_of(sample), media_type="application/octet-stream", headers={"Content-Disposition": f'attachment; filename="{practice.SAMPLES[sample]["name"]}"'})
