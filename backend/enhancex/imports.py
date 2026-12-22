"""Scheduled imports: the worker looks in S3 folders and brings in new files. Each file version is imported once."""
import re
from datetime import timedelta

from botocore.exceptions import BotoCoreError, ClientError
from fastapi import HTTPException
from sqlalchemy import func, select, text, tuple_
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from . import auth, ledger, service
from .db import ImportedFile, ImportSchedule, Project, Recipe, S3Connection, User, now
from .mail import notify

FILES_PER_RUN = 20  # the rest follow in the next run, so one busy folder cannot hold up the others
MOST_FILES = 20_000
OUR_EXPORTS = re.compile(r"(^|/)enhancex/[0-9a-f]{8}/[^/]+$")  # must not come back in as raw data


def remember(db: Session, connection_id: str, key: str, etag: str, **values):
    """Notes what happened to one version of a file."""
    row = {"schedule_id": None, "dataset_id": None, "recipe_id": None, "error": "", "at": now(), **values}
    db.execute(insert(ImportedFile).values(connection_id=connection_id, key=key, etag=etag, **row)
               .on_conflict_do_update(index_elements=["connection_id", "key", "etag"], set_=row))


def files_in(client, c: S3Connection, s: ImportSchedule) -> list[dict]:
    """The CSV and Excel files this schedule covers, oldest first."""
    found, seen = [], 0
    for page in client.get_paginator("list_objects_v2").paginate(Bucket=c.bucket, Prefix=c.prefix + s.folder):
        seen += page.get("KeyCount", 0)
        if seen > MOST_FILES:
            raise HTTPException(422, f"This folder has more than {MOST_FILES:,} files. Choose a smaller folder")
        found += [o for o in page.get("Contents", []) if o["Key"].lower().endswith((".csv", ".xlsx")) and not OUR_EXPORTS.search(o["Key"]) and s.name_contains.lower() in o["Key"].rsplit("/", 1)[-1].lower()]
    return sorted(found, key=lambda o: (o["LastModified"], o["Key"]))


def mark_existing(db: Session, c: S3Connection, s: ImportSchedule, files: list[dict], include: bool):
    """Decides what happens to files that were there before the schedule."""
    for i in range(0, len(files), 1000):
        part = files[i:i + 1000]
        if include:
            db.query(ImportedFile).where(ImportedFile.connection_id == c.id, ImportedFile.status == "existing", tuple_(ImportedFile.key, ImportedFile.etag).in_([(o["Key"], o["ETag"]) for o in part])).delete(synchronize_session=False)
        else:
            db.execute(insert(ImportedFile).values([{"connection_id": c.id, "schedule_id": s.id, "key": o["Key"], "etag": o["ETag"], "status": "existing"} for o in part]).on_conflict_do_nothing())


def tell(db: Session, p: Project, message: str, email: bool):
    for person in [db.get(User, p.manager_id), *service.members(db, service.team(db, p.id, 1))]:
        notify(db, person, message, f"/projects/{p.id}", email=email)


def bring_in(db: Session, client, p: Project, c: S3Connection, s: ImportSchedule, o: dict):
    from .api.datasets import fetch_s3  # the endpoints for manual imports use this module too

    recipe = db.get(Recipe, s.recipe_id) if s.recipe_id else None

    def record(d):
        remember(db, c.id, o["Key"], o["ETag"], status="imported", schedule_id=s.id, dataset_id=d.id, recipe_id=s.recipe_id)
        ledger.append(db, p.id, "AUTO_IMPORTED", {"dataset": d.id, "schedule": s.id}, s.created_by)

    extra = f" It was imported automatically.{f' The recipe {recipe.name} is applied when you unlock it.' if recipe else ''}"
    fetch_s3(db, client, c, p, db.get(User, s.created_by), o["Key"], o["ETag"], record, extra)


def run(db: Session, s: ImportSchedule) -> int:
    """One look at one folder. Returns how many files came in."""
    c, p = db.get(S3Connection, s.connection_id), db.get(Project, s.project_id)
    schedule_id, before, every = s.id, s.error, timedelta(minutes=s.every_minutes)
    if p.status != "active" or not auth.subscription_active(db, p.company_id):
        s.next_run_at = now() + every
        db.commit()
        return 0
    done, bad, problem, more = [], [], "", False
    try:
        client = service.s3_client(c, p.company_id)
        files = files_in(client, c, s)
        known = {tuple(r) for r in db.execute(select(ImportedFile.key, ImportedFile.etag).where(ImportedFile.connection_id == c.id))}
        new = [o for o in files if (o["Key"], o["ETag"]) not in known]
        more = len(new) > FILES_PER_RUN
        for o in new[:FILES_PER_RUN]:
            if not db.scalar(select(ImportSchedule.active).where(ImportSchedule.id == schedule_id)):
                break  # paused or deleted while we were working
            name = o["Key"].rsplit("/", 1)[-1]
            try:
                bring_in(db, client, p, c, s, o)
                done.append(name)
            except HTTPException as e:  # this file will never work, so it is not tried again unless it changes
                db.rollback()
                remember(db, c.id, o["Key"], o["ETag"], status="failed", error=e.detail, schedule_id=schedule_id)
                db.commit()
                bad.append(f"{name} ({e.detail})")
            except (ClientError, BotoCoreError) as e:  # may work later
                db.rollback()
                problem = f"{name}: {reason(e)}"
    except HTTPException as e:
        problem = e.detail
    except (ClientError, BotoCoreError) as e:
        problem = reason(e)
    except Exception as e:  # noqa: BLE001 - one schedule must not stop the others
        print(f"import {schedule_id}: {type(e).__name__}")  # details could hold file names
        problem = "EnhanceX could not finish the import. It will try again"
    db.rollback()
    s = db.get(ImportSchedule, schedule_id, populate_existing=True)
    if not s:
        return len(done)
    s.last_run_at, s.error = now(), problem
    s.next_run_at = now() if more and not problem else now() + every
    if done:
        tell(db, p, f"{len(done)} new {'file was' if len(done) == 1 else 'files were'} imported into {p.name}: {short(done)}.", email=False)
    if bad:
        tell(db, p, f"Some files could not be imported into {p.name}: {short(bad)}.", email=True)
    if problem and not before:  # once, not on every try
        tell(db, p, f"The scheduled import {s.name} in {p.name} is not working. {problem}.", email=True)
    db.commit()
    return len(done)


def short(names: list[str]) -> str:
    return ", ".join(names[:5]) + (f" and {len(names) - 5} more" if len(names) > 5 else "")


def reason(e: Exception) -> str:
    code = e.response["Error"]["Code"] if isinstance(e, ClientError) else type(e).__name__
    return f"AWS refused the request ({code}). Check the bucket, the role and its permissions"


def run_due(db: Session) -> int:
    with db.get_bind().connect() as lock:  # only one worker imports at a time
        if not lock.scalar(text("select pg_try_advisory_lock(7262)")):
            return 0
        try:
            due = db.scalars(select(ImportSchedule.id).where(ImportSchedule.active, ImportSchedule.next_run_at <= func.now()).order_by(ImportSchedule.next_run_at)).all()
            return sum(run(db, s) for i in due if (s := db.get(ImportSchedule, i, populate_existing=True)))
        finally:
            lock.execute(text("select pg_advisory_unlock(7262)"))
