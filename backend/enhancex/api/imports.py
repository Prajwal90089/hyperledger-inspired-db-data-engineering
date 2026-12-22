import re
from typing import Literal

from botocore.exceptions import BotoCoreError, ClientError
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import imports, ledger, service
from ..auth import current_user, get_project, managed_project, require
from ..db import Dataset, ImportedFile, ImportSchedule, Project, Recipe, S3Connection, User, get_db, now
from .datasets import aws_problem, connection, open_project

router = APIRouter()
manager = require("manager")
Every = Literal[15, 60, 360, 1440]


class NewSchedule(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    connection_id: str
    folder: str = Field("", max_length=500)
    name_contains: str = Field("", max_length=100)
    every_minutes: Every = 60
    recipe_id: str | None = None
    include_existing: bool = False

    @field_validator("folder")
    @classmethod
    def as_folder(cls, v):
        v = re.sub(r"/+", "/", v.strip()).strip("/")
        return v + "/" if v else ""


class Change(BaseModel):
    active: bool | None = None
    every_minutes: Every | None = None
    recipe_id: str | None = None


def silver_recipe(db: Session, project_id: str, recipe_id: str | None):
    r = db.get(Recipe, recipe_id) if recipe_id else None
    if recipe_id and (not r or r.project_id != project_id or r.layer != 2):
        raise HTTPException(404, "Recipe not found")


def log(db: Session, s: ImportSchedule, change: str, user: User):
    ledger.append(db, s.project_id, "IMPORT_SCHEDULE_CHANGED", {"schedule": s.id, "change": change}, user.id)


def managed(schedule_id: str, user: User = Depends(manager), db: Session = Depends(get_db)) -> ImportSchedule:
    s = db.get(ImportSchedule, schedule_id)
    if not s:
        raise HTTPException(404, "Scheduled import not found")
    open_project(managed_project(db, user, s.project_id))
    return s


@router.get("/projects/{project_id}/imports")
def overview(project_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    p = get_project(db, user, project_id)
    count = dict(db.execute(select(ImportedFile.schedule_id, func.count()).where(ImportedFile.status == "imported").group_by(ImportedFile.schedule_id)
                            .join(S3Connection, S3Connection.id == ImportedFile.connection_id).where(S3Connection.project_id == p.id)).all())
    recipes = {r.id: r.name for r in db.scalars(select(Recipe).where(Recipe.project_id == p.id, Recipe.layer == 2).order_by(Recipe.created_at.desc()))}
    schedules = []
    for s in db.scalars(select(ImportSchedule).where(ImportSchedule.project_id == p.id).order_by(ImportSchedule.created_at)):
        c = db.get(S3Connection, s.connection_id)
        schedules.append({"id": s.id, "name": s.name, "place": f"{c.bucket}/{c.prefix}{s.folder}", "name_contains": s.name_contains, "every_minutes": s.every_minutes, "recipe_id": s.recipe_id,
                          "recipe": recipes.get(s.recipe_id), "active": s.active, "error": s.error, "last_run_at": s.last_run_at, "next_run_at": s.next_run_at, "imported": count.get(s.id, 0)})
    files = db.execute(select(ImportedFile, Dataset.name).join(S3Connection, S3Connection.id == ImportedFile.connection_id).outerjoin(Dataset, Dataset.id == ImportedFile.dataset_id)
                       .where(S3Connection.project_id == p.id, ImportedFile.status != "existing").order_by(ImportedFile.at.desc()).limit(30)).all()
    return {"schedules": schedules, "recipes": [{"id": i, "name": n} for i, n in recipes.items()],
            "files": [{"id": f.id, "file": f.key.rsplit("/", 1)[-1], "status": f.status, "error": f.error, "at": f.at, "automatic": bool(f.schedule_id)} for f, _ in files]}


@router.post("/projects/{project_id}/imports", status_code=201)
def create(project_id: str, body: NewSchedule, user: User = Depends(manager), db: Session = Depends(get_db)):
    p: Project = managed_project(db, user, project_id)
    open_project(p)
    c = connection(db, p.id, body.connection_id)
    silver_recipe(db, p.id, body.recipe_id)
    s = ImportSchedule(project_id=p.id, created_by=user.id, **body.model_dump(exclude={"include_existing"}))
    try:  # also shows straight away whether the folder can be read
        files = imports.files_in(service.s3_client(c, p.company_id), c, s)
    except (ClientError, BotoCoreError) as e:
        raise aws_problem(e) from None
    db.add(s)
    db.flush()
    imports.mark_existing(db, c, s, files, body.include_existing)
    log(db, s, "created", user)
    db.commit()
    return {"id": s.id, "existing_files": len(files)}


@router.patch("/imports/{schedule_id}")
def change(body: Change, s: ImportSchedule = Depends(managed), user: User = Depends(manager), db: Session = Depends(get_db)):
    given = body.model_dump(exclude_unset=True)
    silver_recipe(db, s.project_id, given.get("recipe_id"))
    for k, v in given.items():
        if v is None and k != "recipe_id":
            raise HTTPException(422, f"{k} cannot be empty")
        setattr(s, k, v)
    if given.get("active") or "every_minutes" in given:
        s.next_run_at = now()
    log(db, s, ", ".join(sorted(given)), user)
    db.commit()
    return {}


@router.post("/imports/{schedule_id}/run")
def run_now(s: ImportSchedule = Depends(managed), db: Session = Depends(get_db)):
    """The worker picks it up within a few seconds."""
    if not s.active:
        raise HTTPException(409, "This import is paused. Turn it on first")
    s.next_run_at = now()
    db.commit()
    return {}


@router.delete("/imports/{schedule_id}")
def delete(s: ImportSchedule = Depends(managed), user: User = Depends(manager), db: Session = Depends(get_db)):
    """Files that already came in stay, and are not imported again by another schedule."""
    log(db, s, "deleted", user)
    db.delete(s)
    db.commit()
    return {}
