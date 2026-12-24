from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import auth, kernel, ledger, service, vault, workspace
from ..auth import current_user, get_project, managed_project, require
from ..chain import Chain
from ..config import settings
from ..db import (
    Dataset,
    Export,
    Handoff,
    ImportSchedule,
    KeyRecipient,
    KeyRecord,
    LedgerBlock,
    Project,
    RecoveryRequest,
    S3Connection,
    Team,
    TeamMember,
    User,
    WorkSession,
    get_db,
    now,
)
from ..mail import notify
from ..quality import Rules
from ..service import LAYERS
from .datasets import open_project

router = APIRouter()
manager = require("manager")


class NewProject(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    purpose: str = Field("", max_length=1000)
    bronze: list[str] = Field(min_length=1)
    silver: list[str] = Field(min_length=1)
    gold: list[str] = Field(min_length=1)


class Member(BaseModel):
    user_id: str


class NewConnection(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    bucket: str = Field(pattern=r"^[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]$")
    prefix: str = Field("", max_length=500)
    region: str = Field("us-east-1", pattern=r"^[a-z]{2}(-[a-z]+)+-\d$")
    role_arn: str = Field("", pattern=r"^(arn:aws[a-z-]*:iam::\d{12}:role/[\w+=,.@/-]+)?$")


def employees(db: Session, manager_: User, ids: list[str]) -> list[User]:
    people = list(db.scalars(select(User).where(User.id.in_(ids), User.company_id == manager_.company_id, User.role == "employee", User.active)))
    if len(people) != len(set(ids)):
        raise HTTPException(422, "Teams can only contain active employees of your company")
    return people


def progress(db: Session, p: Project) -> list[dict]:
    """Where each layer stands, for the progress view."""
    ds = db.scalars(select(Dataset).where(Dataset.project_id == p.id)).all()
    hand = {h.dataset_id: h for h in db.scalars(select(Handoff).join(Dataset, Dataset.id == Handoff.dataset_id).where(Dataset.project_id == p.id))}
    out = []
    for layer, name in LAYERS.items():
        mine = [d for d in ds if d.layer == layer]
        waiting = [d for d in ds if d.layer == layer - 1 and d.id in hand and hand[d.id].status == "pending"]
        rejected = [d for d in mine if d.id in hand and hand[d.id].status == "rejected" and d.version_status == "latest"]
        state = "needs_rework" if rejected else "done" if mine and not waiting else "in_progress" if waiting or any(d.layer == layer - 1 for d in ds) else "not_started"
        out.append({"layer": layer, "name": name, "datasets": len(mine), "waiting": len(waiting), "rejected": len(rejected), "state": state})
    return out


def brief(db: Session, p: Project, user: User) -> dict:
    mine = auth.team_of(db, user, p.id) if user.role == "employee" else None
    return {"id": p.id, "name": p.name, "purpose": p.purpose, "status": p.status, "created_at": p.created_at, "manager": db.get(User, p.manager_id).name,
            "my_layer": mine.layer if mine else None, "progress": progress(db, p), "on_chain": bool(p.contract_address)}


@router.get("/projects")
def projects(user: User = Depends(current_user), db: Session = Depends(get_db)):
    if user.role == "platform_admin":
        raise HTTPException(403, "Platform admins cannot see company projects")
    q = select(Project).where(Project.company_id == user.company_id).order_by(Project.created_at.desc())
    if user.role == "manager":
        q = q.where(Project.manager_id == user.id)
    if user.role == "employee":
        q = q.join(TeamMember, TeamMember.project_id == Project.id).where(TeamMember.user_id == user.id)
    return [brief(db, p, user) for p in db.scalars(q)]


@router.post("/projects", status_code=201)
def create_project(body: NewProject, user: User = Depends(manager), db: Session = Depends(get_db)):
    chosen = body.bronze + body.silver + body.gold
    if len(chosen) != len(set(chosen)):
        raise HTTPException(422, "Each person can be in only one team of a project")
    people = {u.id: u for u in employees(db, user, chosen)}
    p = Project(company_id=user.company_id, manager_id=user.id, name=body.name, purpose=body.purpose)
    db.add(p)
    db.flush()
    ledger.append(db, p.id, "GENESIS", {"project": p.id, "manager": user.id}, user.id)
    for layer, ids in ((1, body.bronze), (2, body.silver), (3, body.gold)):
        t = Team(project_id=p.id, layer=layer, name=f"{LAYERS[layer]} team")
        db.add(t)
        db.flush()
        for uid in ids:
            db.add(TeamMember(team_id=t.id, user_id=uid, project_id=p.id))
            notify(db, people[uid], f"You have been added to the project {p.name}, in the {LAYERS[layer]} team.", f"/projects/{p.id}")
        ledger.append(db, p.id, "TEAM_ASSIGNED", {"team": t.id, "layer": layer, "members": sorted(ids)}, user.id)
    db.commit()
    return {"id": p.id}


@router.get("/projects/{project_id}")
def project(project_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    p = get_project(db, user, project_id)
    teams = []
    for t in db.scalars(select(Team).where(Team.project_id == p.id).order_by(Team.layer)):
        teams.append({"id": t.id, "layer": t.layer, "name": t.name, "members": [{"id": u.id, "name": u.name, "has_keys": bool(u.encryption_public_key)} for u in service.members(db, t)]})
    conns = db.scalars(select(S3Connection).where(S3Connection.project_id == p.id, S3Connection.removed_at.is_(None)).order_by(S3Connection.name, S3Connection.id))
    return {**brief(db, p, user), "teams": teams, "connections": [{"id": c.id, "name": c.name, "bucket": c.bucket, "prefix": c.prefix, "region": c.region, **({"role_arn": c.role_arn} if user.id == p.manager_id else {})} for c in conns],
            "contract_address": p.contract_address, "quality_rules": p.quality_rules, "notebooks": kernel.available()}


@router.put("/projects/{project_id}/quality-rules")
def set_quality_rules(project_id: str, body: Rules, user: User = Depends(manager), db: Session = Depends(get_db)):
    """Counts for results saved from now on."""
    p = managed_project(db, user, project_id)
    open_project(p)
    p.quality_rules = body.model_dump() if body.used() else {}
    ledger.append(db, p.id, "QUALITY_RULES_SET", {"rules_sha256": body.digest(), "in_use": body.used()}, user.id)
    for t in db.scalars(select(Team).where(Team.project_id == p.id, Team.layer > 1)):
        for person in service.members(db, t):
            notify(db, person, f"The quality rules of {p.name} were {'changed' if body.used() else 'turned off'}.", f"/projects/{p.id}")
    db.commit()
    return p.quality_rules


@router.post("/projects/{project_id}/complete")
def complete(project_id: str, user: User = Depends(manager), db: Session = Depends(get_db)):
    p = managed_project(db, user, project_id)
    if p.status == "completed":
        raise HTTPException(409, "This project is already completed")
    p.status = "completed"
    ledger.append(db, p.id, "PROJECT_COMPLETED", {"project": p.id}, user.id)
    db.commit()
    return {}


@router.post("/teams/{team_id}/members", status_code=201)
def add_member(team_id: str, body: Member, user: User = Depends(manager), db: Session = Depends(get_db)):
    t = db.get(Team, team_id)
    if not t:
        raise HTTPException(404, "Team not found")
    p = managed_project(db, user, t.project_id)
    person = employees(db, user, [body.user_id])[0]
    if auth.team_of(db, person, p.id):
        raise HTTPException(409, "This person is already in a team of this project")
    db.add(TeamMember(team_id=t.id, user_id=person.id, project_id=p.id))
    ledger.append(db, p.id, "TEAM_CHANGED", {"team": t.id, "added": person.id}, user.id)
    notify(db, person, f"You have been added to the project {p.name}, in the {LAYERS[t.layer]} team.", f"/projects/{p.id}")
    # Datasets already waiting for this team need a key for the new member too.
    for d in db.scalars(select(Dataset).join(Handoff, Handoff.dataset_id == Dataset.id).where(Handoff.to_team == t.id, Handoff.status != "rejected")):
        record = service.active_key(db, d)
        service.send_key(db, d, record, vault.load_key(d.id, record.vault_ref), person, f"Your key file for {d.name} is attached.")
        ledger.append(db, p.id, "KEY_ISSUED", {"dataset": d.id, "key_fingerprint": record.fingerprint, "recipients": [person.id]}, user.id)
    db.commit()
    return {}


@router.delete("/teams/{team_id}/members/{user_id}")
def remove_member(team_id: str, user_id: str, user: User = Depends(manager), db: Session = Depends(get_db)):
    t = db.get(Team, team_id)
    if not t:
        raise HTTPException(404, "Team not found")
    p = managed_project(db, user, t.project_id)
    link = db.get(TeamMember, (t.id, user_id))
    if not link:
        raise HTTPException(404, "This person is not in the team")
    if len(service.members(db, t)) == 1:
        raise HTTPException(409, "A team needs at least one person. Add someone else first")
    db.delete(link)
    for s in db.scalars(select(WorkSession).join(Dataset, Dataset.id == WorkSession.dataset_id).where(WorkSession.user_id == user_id, WorkSession.status == "open", Dataset.project_id == p.id)):
        workspace.close(db, s)
    ledger.append(db, p.id, "TEAM_CHANGED", {"team": t.id, "removed": user_id}, user.id)
    db.commit()
    # They may still hold key files, so every dataset they could open gets a new key.
    affected = db.scalars(select(Dataset).join(KeyRecord, KeyRecord.dataset_id == Dataset.id).join(KeyRecipient, KeyRecipient.key_id == KeyRecord.id)
                          .where(Dataset.project_id == p.id, KeyRecord.status == "active", KeyRecipient.user_id == user_id)).all()
    for d in affected:
        service.rotate(db, d, user)
    return {"rotated": len(affected)}


def needs_access(body: NewConnection):
    if not body.role_arn and not settings().s3_allow_platform_credentials:
        raise HTTPException(422, "Enter the AWS role that gives EnhanceX access to the bucket")


def managed_connection(connection_id: str, user: User = Depends(manager), db: Session = Depends(get_db)) -> S3Connection:
    c = db.get(S3Connection, connection_id)
    if not c or c.removed_at:
        raise HTTPException(404, "S3 connection not found")
    managed_project(db, user, c.project_id)
    return c


def not_in_use(db: Session, c: S3Connection):
    """Imports and exports must not quietly end up somewhere else."""
    if names := db.scalars(select(ImportSchedule.name).where(ImportSchedule.connection_id == c.id).order_by(ImportSchedule.name)).all():
        raise HTTPException(409, f"Scheduled imports use this connection: {', '.join(names)}. Delete them on the Imports tab first")
    if db.scalar(select(Export.id).where(Export.connection_id == c.id, Export.status.in_(["pending", "approved"])).limit(1)):
        raise HTTPException(409, "An export to this connection is not finished. Decide on it on the Approvals tab first")


@router.put("/s3-connections/{connection_id}")
def edit_connection(body: NewConnection, c: S3Connection = Depends(managed_connection), db: Session = Depends(get_db)):
    needs_access(body)
    if (body.bucket, body.prefix) != (c.bucket, c.prefix):
        not_in_use(db, c)
    for k, v in body.model_dump().items():
        setattr(c, k, v)
    db.commit()
    return {}


@router.delete("/s3-connections/{connection_id}")
def remove_connection(c: S3Connection = Depends(managed_connection), db: Session = Depends(get_db)):
    """Datasets that came from it stay, and nothing changes in AWS."""
    not_in_use(db, c)
    c.removed_at = now()
    db.commit()
    return {}


@router.post("/projects/{project_id}/s3-connections", status_code=201)
def add_connection(project_id: str, body: NewConnection, user: User = Depends(manager), db: Session = Depends(get_db)):
    p = managed_project(db, user, project_id)
    needs_access(body)
    c = S3Connection(project_id=p.id, **body.model_dump())
    db.add(c)
    db.commit()
    return {"id": c.id, "external_id": user.company_id}


@router.get("/projects/{project_id}/ledger")
def get_ledger(project_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    p = get_project(db, user, project_id)
    names = dict(db.execute(select(User.id, User.name).where(User.company_id == user.company_id)).all())
    return [{"index": b.index, "event": b.event, "payload": b.payload, "actor": names.get(b.actor_id), "occurred_at": b.occurred_at, "block_hash": b.block_hash,
             "previous_hash": b.previous_hash, "tx_hash": b.tx_hash} for b in db.scalars(select(LedgerBlock).where(LedgerBlock.project_id == p.id).order_by(LedgerBlock.index))]


@router.post("/projects/{project_id}/ledger/verify")
def verify_ledger(project_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Checks the database history against itself, the blockchain and the stored files."""
    p = get_project(db, user, project_id)
    blocks = db.scalars(select(LedgerBlock).where(LedgerBlock.project_id == p.id).order_by(LedgerBlock.index)).all()
    problems = ledger.verify_local(blocks)
    waiting, on_chain, address = sum(b.tx_hash is None for b in blocks), None, p.contract_address
    if settings().chain_enabled:
        try:
            chain = Chain()
            address = chain.project_address(p.id)  # ask the factory, not our own database
            hashes = chain.block_hashes(address) if address else []
            on_chain = len(hashes)
            if len(hashes) > len(blocks):
                problems.append("The blockchain has blocks that are missing from the database")
            problems += [f"Block {b.index} does not match the blockchain" for b, h in zip(blocks, hashes, strict=False) if b.block_hash != h]
            if len(hashes) < len(blocks) - waiting:
                problems.append("The database says blocks were sent that the blockchain does not have")
        except Exception as e:  # noqa: BLE001 - report an outage instead of failing
            print(f"verify: {type(e).__name__}: {e}")
            problems.append("The blockchain could not be reached, so only the database copy was checked")
    recorded: dict[str, dict] = {}
    for b in blocks:
        if b.event in ("DATASET_SAVED", "KEY_ROTATED"):
            recorded.setdefault(b.payload["dataset"], {}).update(b.payload)
    files = 0
    for d in db.scalars(select(Dataset).where(Dataset.project_id == p.id)):
        files += 1
        r, path = recorded.get(d.id), service.path_of(d)
        if not r or r["data_sha256"] != d.data_sha256 or r["ciphertext_sha256"] != d.ciphertext_sha256:
            problems.append(f"{d.name}: the database record does not match the ledger")
        elif not path.exists():
            problems.append(f"{d.name}: the encrypted file is missing")
        else:
            h = service.crypto.hashlib.sha256()
            with open(path, "rb") as f:
                while part := f.read(1024 * 1024):
                    h.update(part)
            if h.hexdigest() != r["ciphertext_sha256"]:
                problems.append(f"{d.name}: the encrypted file was changed")
    return {"ok": not problems, "problems": problems, "blocks": len(blocks), "on_chain": on_chain, "waiting": waiting, "files": files, "contract_address": address}


@router.get("/projects/{project_id}/approvals")
def approvals(project_id: str, user: User = Depends(manager), db: Session = Depends(get_db)):
    p = managed_project(db, user, project_id)
    ex = db.scalars(select(Export).join(Dataset, Dataset.id == Export.dataset_id).where(Dataset.project_id == p.id).order_by(Export.created_at.desc()))
    rec = db.scalars(select(RecoveryRequest).join(Dataset, Dataset.id == RecoveryRequest.dataset_id).where(Dataset.project_id == p.id).order_by(RecoveryRequest.created_at.desc()))

    def about(r):
        d = db.get(Dataset, r.dataset_id)
        return {"id": r.id, "dataset_id": d.id, "dataset": d.name, "layer": d.layer, "category": d.category, "by": db.get(User, r.requested_by).name, "status": r.status, "reason": r.reason, "created_at": r.created_at}

    return {"exports": [{**about(e), "destination": e.destination, "file_name": e.file_name, "error": e.error} for e in ex],
            "recoveries": [{**about(r), "kind": r.kind} for r in rec]}
