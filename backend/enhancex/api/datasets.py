import re
from datetime import timedelta
from pathlib import PurePosixPath

from botocore.exceptions import BotoCoreError, ClientError
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import auth, crypto, data, imports, ledger, service, vault, workspace
from ..auth import current_user, get_project, managed_project, require, require_signature
from ..config import settings
from ..db import (
    Dataset,
    Export,
    Handoff,
    ImportedFile,
    KeyRecipient,
    Project,
    Recipe,
    RecoveryRequest,
    S3Connection,
    Team,
    User,
    WorkSession,
    get_db,
    now,
)
from ..mail import notify
from ..service import LAYERS

router = APIRouter()
employee = require("employee")
manager = require("manager")


class Import(BaseModel):
    connection_id: str
    key: str = Field(min_length=1, max_length=1024)


class Unlock(BaseModel):
    key: str


class Decision(BaseModel):
    accept: bool
    reason: str = Field("", max_length=1000)
    signature: str


class Recovery(BaseModel):
    kind: str = Field(pattern="^(lost|stolen)$")
    reason: str = Field("", max_length=1000)


class SimpleDecision(BaseModel):
    approve: bool


class NewExport(BaseModel):
    destination: str = Field(pattern="^(s3|download)$")
    connection_id: str | None = None
    format: str = Field("csv", pattern="^(csv|xlsx|parquet)$")


def get_dataset(db: Session, user: User, dataset_id: str) -> tuple[Dataset, Project]:
    d = db.get(Dataset, dataset_id)
    if not d:
        raise HTTPException(404, "Dataset not found")
    return d, get_project(db, user, d.project_id)


def open_project(p: Project):
    if p.status != "active":
        raise HTTPException(409, "This project is completed")


def view(db: Session, d: Dataset, user: User) -> dict:
    h = db.scalar(select(Handoff).where(Handoff.dataset_id == d.id))
    key = service.active_key(db, d)
    mine = db.get(KeyRecipient, (key.id, user.id))
    came = db.scalar(select(ImportedFile).where(ImportedFile.dataset_id == d.id)) if d.layer == 1 else None
    return {
        "automatic": bool(came and came.schedule_id), "id": d.id, "parent_id": d.parent_id, "layer": d.layer, "category": d.category, "name": d.name, "tag": d.tag, "file_name": d.file_name, "size": d.size_bytes,
        "sha256": d.data_sha256, "version": d.version_status, "created_at": d.created_at, "created_by": db.get(User, d.created_by).name, "own": d.created_by == user.id, "summary": d.summary,
        "handoff": {"id": h.id, "status": h.status, "reason": h.reason, "to_layer": d.layer + 1, "by": db.get(User, h.decided_by).name if h.decided_by else None} if h else None,
        "key": {"mine": bool(mine), "sent": bool(mine and mine.sent_at), "fingerprint": key.fingerprint},
    }


@router.get("/projects/{project_id}/datasets")
def datasets(project_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    p = get_project(db, user, project_id)
    return [view(db, d, user) for d in db.scalars(select(Dataset).where(Dataset.project_id == p.id).order_by(Dataset.created_at.desc()))]


def bronze_team(db: Session, user: User, project_id: str) -> tuple[Project, Team]:
    p = get_project(db, user, project_id)
    open_project(p)
    t = auth.team_of(db, user, p.id)
    if t.layer != 1:
        raise HTTPException(403, "Only the Bronze team can bring in raw data")
    return p, t


def file_kind(name: str) -> str:
    ext = name.rsplit(".", 1)[-1].lower()
    if ext not in ("csv", "xlsx"):
        raise HTTPException(422, "Only .csv and .xlsx files are supported")
    return ext


def check_start(head: bytes, ext: str):
    if not head:
        raise HTTPException(422, "The file is empty")
    if (ext == "xlsx") != head.startswith(b"PK\x03\x04") or (ext == "csv" and b"\0" in head):
        raise HTTPException(422, f"The content of this file is not {ext}")


def finish_raw(db: Session, user: User, p: Project, t: Team, dataset_id: str, key: bytes, enc: crypto.Encryptor, name: str, ext: str, record=None, extra: str = "") -> dict:
    """`record` can add its own rows to the same transaction."""
    enc.finish()
    silver = service.team(db, p.id, 2)
    d = service.save_dataset(
        db, dataset_id=dataset_id, key=key, enc=enc, project=p, by=user, own_team=t, recipients=service.members(db, silver), category="raw", name=name, file_type=ext, file_name=name,
        message=f"New raw data is ready for the Silver team: {name}. Your key file is attached.{extra}")
    hand_over(db, d, t, silver, user)
    if record:
        record(d)
    db.commit()
    return {"id": d.id}


def hand_over(db: Session, d: Dataset, from_team: Team, to_team: Team, user: User):
    db.add(Handoff(dataset_id=d.id, from_team=from_team.id, to_team=to_team.id))
    ledger.append(db, d.project_id, "HANDED_OVER", {"dataset": d.id, "from": from_team.id, "to": to_team.id}, user.id)


@router.post("/projects/{project_id}/datasets/upload", status_code=201)
async def upload(project_id: str, filename: str, request: Request, user: User = Depends(employee), db: Session = Depends(get_db)):
    """The body is the raw file. It is encrypted as it arrives, so the original never touches the disk."""
    name = PurePosixPath(filename.replace("\\", "/")).name[:200]
    ext, (p, t) = file_kind(name), await run_in_threadpool(bronze_team, db, user, project_id)
    dataset_id, key, enc = service.new_encryptor(p.id)
    try:
        head, limit = b"", settings().max_upload_mb * 1024 * 1024
        async for part in request.stream():
            if len(head) < 4096:
                head += part[:4096]
            enc.update(part)
            if enc.size > limit:
                raise HTTPException(413, f"Files can be up to {settings().max_upload_mb} MB")
        check_start(head, ext)
        return await run_in_threadpool(finish_raw, db, user, p, t, dataset_id, key, enc, name, ext)
    except BaseException:
        enc.abort()
        raise


def connection(db: Session, project_id: str, connection_id: str | None) -> S3Connection:
    c = db.get(S3Connection, connection_id) if connection_id else None
    if not c or c.project_id != project_id or c.removed_at:
        raise HTTPException(404, "S3 connection not found")
    return c


def aws_problem(e: Exception) -> HTTPException:
    code = e.response["Error"]["Code"] if isinstance(e, ClientError) else type(e).__name__
    return HTTPException(502, f"AWS refused the request ({code}). Check the bucket, the role and its permissions")


@router.get("/s3-connections/{connection_id}/files")
def s3_files(connection_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    c = db.get(S3Connection, connection_id)
    if not c or c.removed_at:
        raise HTTPException(404, "S3 connection not found")
    p = get_project(db, user, c.project_id)
    try:
        r = service.s3_client(c, p.company_id).list_objects_v2(Bucket=c.bucket, Prefix=c.prefix, MaxKeys=1000)
    except (ClientError, BotoCoreError) as e:
        raise aws_problem(e) from None
    files = [{"key": o["Key"], "size": o["Size"], "modified": o["LastModified"]} for o in r.get("Contents", []) if o["Key"].lower().endswith((".csv", ".xlsx"))]
    return {"files": files, "more": r.get("IsTruncated", False)}


@router.post("/projects/{project_id}/datasets/import", status_code=201)
def import_s3(project_id: str, body: Import, user: User = Depends(employee), db: Session = Depends(get_db)):
    p, _ = bronze_team(db, user, project_id)
    c = connection(db, p.id, body.connection_id)
    if not body.key.startswith(c.prefix):
        raise HTTPException(403, "That file is outside the connected folder")
    def record(d: Dataset):
        imports.remember(db, c.id, body.key, etag, status="imported", dataset_id=d.id)

    try:
        client = service.s3_client(c, p.company_id)
        etag = client.head_object(Bucket=c.bucket, Key=body.key)["ETag"]
        return fetch_s3(db, client, c, p, user, body.key, etag, record)
    except (ClientError, BotoCoreError) as e:
        raise aws_problem(e) from None


def fetch_s3(db: Session, client, c: S3Connection, p: Project, user: User, key_name: str, etag: str, record, extra: str = "") -> dict:
    """Encrypts one S3 file as it arrives and hands it to Silver. Fails if the file changed since it was listed."""
    name = PurePosixPath(key_name).name[:200]
    ext = file_kind(name)
    dataset_id, key, enc = service.new_encryptor(p.id)
    try:
        obj = client.get_object(Bucket=c.bucket, Key=key_name, IfMatch=etag)
        if obj["ContentLength"] > settings().max_upload_mb * 1024 * 1024:
            raise HTTPException(413, f"Files can be up to {settings().max_upload_mb} MB")
        head = b""
        for part in obj["Body"].iter_chunks(1024 * 1024):
            head = head or part[:4096]
            enc.update(part)
        check_start(head, ext)
        return finish_raw(db, user, p, service.team(db, p.id, 1), dataset_id, key, enc, name, ext, record, extra)
    except BaseException:
        enc.abort()
        raise


@router.post("/datasets/{dataset_id}/unlock")
def unlock(dataset_id: str, body: Unlock, user: User = Depends(employee), db: Session = Depends(get_db)):
    d, p = get_dataset(db, user, dataset_id)
    open_project(p)
    record, key = service.active_key(db, d), service.decode_key(body.key)
    recipient = db.get(KeyRecipient, (record.id, user.id))
    h = db.scalar(select(Handoff).where(Handoff.dataset_id == d.id))
    t = auth.team_of(db, user, p.id)
    allowed = recipient and (t.id == h.to_team if h else d.created_by == user.id)
    if not allowed:
        raise HTTPException(403, "You are not on the list of people who can open this dataset")
    if not auth.secrets.compare_digest(crypto.fingerprint(key), record.fingerprint):
        raise HTTPException(403, "This key file does not open this dataset. It may have been replaced by a newer one")
    try:
        df = data.read_raw(service.read_dataset(db, d, key), d.file_type)
    except HTTPException:
        raise
    except Exception as e:  # noqa: BLE001 - pandas raises many types on broken files
        print(f"unlock: {type(e).__name__}")
        raise HTTPException(422, "The file was decrypted but could not be read as a table") from None
    if not len(df.columns):
        raise HTTPException(422, "This file has no columns")
    for old in db.scalars(select(WorkSession).where(WorkSession.user_id == user.id, WorkSession.dataset_id == d.id, WorkSession.status == "open")):
        workspace.close(db, old)
    s = WorkSession(dataset_id=d.id, user_id=user.id, steps=[])
    db.add(s)
    db.flush()
    try:
        workspace.create(s.id, df)
        came, recipe = db.scalar(select(ImportedFile).where(ImportedFile.dataset_id == d.id)), None
        skipped = []
        if came and came.recipe_id and t.layer == 2:
            from .work import run_recipe  # that module needs this one

            recipe = db.get(Recipe, came.recipe_id)
            skipped = run_recipe(s, recipe)
        recipient.last_used_at = now()
        ledger.append(db, p.id, "KEY_USED", {"dataset": d.id, "key_fingerprint": record.fingerprint}, user.id)
        db.commit()
    except BaseException:
        workspace.wipe(workspace.folder(s.id))  # nothing unlocked stays behind
        raise
    return {"session_id": s.id, "recipe": recipe.name if recipe else None, "skipped": skipped}


@router.post("/handoffs/{handoff_id}/decide")
def decide_handoff(handoff_id: str, body: Decision, user: User = Depends(employee), db: Session = Depends(get_db)):
    h = db.scalar(select(Handoff).where(Handoff.id == handoff_id).with_for_update())
    if not h:
        raise HTTPException(404, "Handoff not found")
    d, p = get_dataset(db, user, h.dataset_id)
    open_project(p)
    if auth.team_of(db, user, p.id).id != h.to_team:
        raise HTTPException(403, "Only the receiving team can decide")
    if h.status != "pending":
        raise HTTPException(409, "This was already decided")
    if not body.accept and not body.reason.strip():
        raise HTTPException(422, "Explain what needs fixing")
    word = "accept" if body.accept else "reject"
    require_signature(user, f"enhancex:v1:handoff:{h.id}:{word}:{d.data_sha256}:{body.reason}", body.signature)
    h.status, h.decided_by, h.reason, h.signature, h.decided_at = word + "ed", user.id, body.reason, body.signature, now()
    ledger.append(db, p.id, "HANDOFF_" + h.status.upper(), {"handoff": h.id, "dataset": d.id, "reason_sha256": data.sha256(body.reason.encode()), "signature_sha256": data.sha256(body.signature.encode())}, user.id)
    for person in service.members(db, db.get(Team, h.from_team)) + [db.get(User, p.manager_id)]:
        notify(db, person, f"{user.name} {h.status} {d.name} from the {LAYERS[d.layer]} team." + (f" Reason: {body.reason}" if not body.accept else ""), f"/projects/{p.id}")
    db.commit()
    return {}


@router.post("/datasets/{dataset_id}/recovery-requests", status_code=201)
def request_recovery(dataset_id: str, body: Recovery, user: User = Depends(employee), db: Session = Depends(get_db)):
    d, p = get_dataset(db, user, dataset_id)
    if not db.get(KeyRecipient, (service.active_key(db, d).id, user.id)):
        raise HTTPException(403, "You do not have a key for this dataset")
    if db.scalar(select(RecoveryRequest).where(RecoveryRequest.dataset_id == d.id, RecoveryRequest.requested_by == user.id, RecoveryRequest.status == "pending")):
        raise HTTPException(409, "You already asked for this. Your manager needs to decide")
    r = RecoveryRequest(dataset_id=d.id, requested_by=user.id, kind=body.kind, reason=body.reason)
    db.add(r)
    db.flush()
    ledger.append(db, p.id, "RECOVERY_REQUESTED", {"request": r.id, "dataset": d.id, "kind": body.kind}, user.id)
    notify(db, db.get(User, p.manager_id), f"{user.name} reported a {body.kind} key file for {d.name}.", f"/projects/{p.id}")
    db.commit()
    return {"id": r.id}


@router.post("/recovery-requests/{request_id}/decide")
def decide_recovery(request_id: str, body: SimpleDecision, user: User = Depends(manager), db: Session = Depends(get_db)):
    r = db.scalar(select(RecoveryRequest).where(RecoveryRequest.id == request_id).with_for_update())
    d = db.get(Dataset, r.dataset_id) if r else None
    if not d:
        raise HTTPException(404, "Request not found")
    p = managed_project(db, user, d.project_id)
    if r.status != "pending":
        raise HTTPException(409, "This was already decided")
    person = db.get(User, r.requested_by)
    r.status, r.decided_by = "approved" if body.approve else "rejected", user.id
    ledger.append(db, p.id, "RECOVERY_" + r.status.upper(), {"request": r.id, "dataset": d.id}, user.id)
    if not body.approve:
        notify(db, person, f"Your request for a new key file for {d.name} was not approved.", f"/projects/{p.id}")
    elif r.kind == "stolen":
        service.rotate(db, d, user)
    elif not auth.team_of(db, person, p.id):
        raise HTTPException(409, "This person is no longer in the project")
    else:
        record = service.active_key(db, d)
        service.send_key(db, d, record, vault.load_key(d.id, record.vault_ref), person, f"Your new key file for {d.name} is attached.")
        ledger.append(db, p.id, "KEY_REISSUED", {"dataset": d.id, "key_fingerprint": record.fingerprint, "recipients": [person.id]}, user.id)
    db.commit()
    return {}


@router.post("/datasets/{dataset_id}/exports", status_code=201)
def request_export(dataset_id: str, body: NewExport, user: User = Depends(employee), db: Session = Depends(get_db)):
    d, p = get_dataset(db, user, dataset_id)
    open_project(p)
    if d.category not in ("business_ready", "final"):
        raise HTTPException(409, "Only Business Ready and final Gold datasets can leave the platform")
    if auth.team_of(db, user, p.id).id != d.team_id:
        raise HTTPException(403, "Only the team that made this dataset can export it")
    c = connection(db, p.id, body.connection_id) if body.destination == "s3" else None
    stem = re.sub(r"[^\w.-]+", "_", d.name)[:80]
    e = Export(dataset_id=d.id, requested_by=user.id, destination=body.destination, connection_id=c.id if c else None, file_name=f"{stem}.{body.format}", format=body.format)
    db.add(e)
    db.flush()
    ledger.append(db, p.id, "EXPORT_REQUESTED", {"export": e.id, "dataset": d.id, "destination": body.destination}, user.id)
    notify(db, db.get(User, p.manager_id), f"{user.name} wants to {'send ' + d.name + ' to S3' if c else 'download ' + d.name}. Your approval is needed.", f"/projects/{p.id}")
    db.commit()
    return {"id": e.id}


@router.get("/projects/{project_id}/exports")
def my_exports(project_id: str, user: User = Depends(employee), db: Session = Depends(get_db)):
    p = get_project(db, user, project_id)
    q = select(Export).join(Dataset, Dataset.id == Export.dataset_id).where(Dataset.project_id == p.id, Export.requested_by == user.id).order_by(Export.created_at.desc())
    return [{"id": e.id, "dataset_id": e.dataset_id, "dataset": db.get(Dataset, e.dataset_id).name, "destination": e.destination, "file_name": e.file_name, "status": e.status,
             "reason": e.reason, "error": e.error, "created_at": e.created_at} for e in db.scalars(q)]


@router.post("/exports/{export_id}/decide")
def decide_export(export_id: str, body: Decision, user: User = Depends(manager), db: Session = Depends(get_db)):
    e = db.scalar(select(Export).where(Export.id == export_id).with_for_update())
    d = db.get(Dataset, e.dataset_id) if e else None
    if not d:
        raise HTTPException(404, "Export not found")
    p = managed_project(db, user, d.project_id)
    retry = e.status == "failed" and body.accept
    if e.status != "pending" and not retry:
        raise HTTPException(409, "This was already decided")
    if retry and e.connection_id and db.get(S3Connection, e.connection_id).removed_at:
        raise HTTPException(409, "The S3 connection was deleted. Ask for a new export")
    word = "accept" if body.accept else "reject"
    require_signature(user, f"enhancex:v1:export:{e.id}:{word}:{d.data_sha256}:{body.reason}", body.signature)
    e.status, e.decided_by, e.reason, e.signature, e.decided_at, e.error = "approved" if body.accept else "rejected", user.id, body.reason, body.signature, now(), ""
    ledger.append(db, p.id, "EXPORT_" + e.status.upper(), {"export": e.id, "dataset": d.id, "signature_sha256": data.sha256(body.signature.encode())}, user.id)
    db.commit()
    if e.status == "approved" and e.destination == "s3":
        c = db.get(S3Connection, e.connection_id)
        try:
            target = f"{c.prefix.rstrip('/') + '/' if c.prefix else ''}enhancex/{e.id[:8]}/{e.file_name}"
            service.s3_client(c, p.company_id).put_object(Bucket=c.bucket, Key=target, Body=service.export_bytes(db, e))
            e.status = "completed"
            ledger.append(db, p.id, "EXPORTED", {"export": e.id, "dataset": d.id, "destination": "s3"}, user.id)
        except (ClientError, BotoCoreError) as err:
            e.status, e.error = "failed", aws_problem(err).detail
        except HTTPException as err:
            e.status, e.error = "failed", err.detail
    notify(db, db.get(User, e.requested_by), f"Export of {d.name}: {e.status}." + (f" {body.reason or e.error}" if body.reason or e.error else ""), f"/projects/{p.id}")
    db.commit()
    return {"status": e.status, "error": e.error}


@router.get("/exports/{export_id}/download")
def download(export_id: str, user: User = Depends(employee), db: Session = Depends(get_db)):
    e = db.get(Export, export_id)
    if not e or e.requested_by != user.id:
        raise HTTPException(404, "Export not found")
    d, p = get_dataset(db, user, e.dataset_id)
    if e.destination != "download" or e.status not in ("approved", "completed"):
        raise HTTPException(403, "This download has not been approved")
    if e.decided_at < now() - timedelta(hours=24):
        raise HTTPException(410, "Approved downloads last for 24 hours. Ask again")
    body = service.export_bytes(db, e)
    e.status = "completed"
    ledger.append(db, p.id, "EXPORTED", {"export": e.id, "dataset": d.id, "destination": "download"}, user.id)
    db.commit()
    return Response(body, media_type="application/octet-stream", headers={"Content-Disposition": f'attachment; filename="{e.file_name.encode("ascii", "replace").decode().replace(chr(34), "")}"', "Cache-Control": "no-store"})
