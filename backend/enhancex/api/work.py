import json
import uuid
from typing import Literal

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import ai, auth, data, features, filters, kernel, practice, service, vault, workspace
from ..auth import current_user, get_project, require
from ..db import Dataset, Handoff, Notebook, Project, Recipe, User, WorkSession, get_db, now
from ..quality import Rules, check
from .datasets import hand_over, open_project

router = APIRouter()
employee = require("employee")


class FilterRun(BaseModel):
    filter: str
    params: dict = {}


class Cell(BaseModel):
    code: str = Field(max_length=200_000)
    theme: Literal["light", "dark"] = "light"


class Chart(BaseModel):
    kind: Literal["bar", "line", "scatter", "histogram", "box"]
    x: str
    y: str | None = None
    agg: Literal["count", "sum", "mean", "median", "min", "max"] = "count"
    bins: int = Field(24, ge=5, le=80)


class Suggest(BaseModel):
    target: str
    task: Literal["linear", "logistic"]
    k: int = Field(5, ge=1, le=20)
    scoring: str | None = None


class Save(BaseModel):
    category: Literal["business_ready", "gold_layer", "final"]
    name: str = Field(min_length=1, max_length=120)
    tag: str = Field("", max_length=80)
    columns: list[str] | None = None
    acknowledge: bool = False


class NewRecipe(BaseModel):
    name: str = Field(min_length=1, max_length=80)


class Replay(BaseModel):
    recipe_id: str


class NotebookBody(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    cells: list[dict] = Field(max_length=500)


class AiAsk(BaseModel):
    question: str = Field("", max_length=4000)
    code: str = Field("", max_length=20_000)
    error: str = Field("", max_length=100)
    history: list[dict] = Field([], max_length=20)
    result: dict | None = None


def session(session_id: str, user: User = Depends(employee), db: Session = Depends(get_db)) -> WorkSession:
    s = workspace.open_session(db, user, session_id)
    db.commit()
    return s


def reader(session_id: str, user: User = Depends(employee), db: Session = Depends(get_db)) -> WorkSession:
    return session(session_id, user, db)


def real_only(s: WorkSession = Depends(session)) -> WorkSession:
    """For actions that would leave the practice area."""
    if s.sample:
        raise HTTPException(409, "This is practice data, so it is not saved to a project")
    return s


def project_id_of(db: Session, s: WorkSession) -> str | None:
    return None if s.sample else db.get(Dataset, s.dataset_id).project_id


def state(db: Session, s: WorkSession) -> dict:
    if s.sample:
        x = practice.public(s.sample)
        return {"id": s.id, "dataset": {"id": None, "name": x["name"]}, "project": {"id": None, "name": "Practice"}, "layer": x["layer"], "steps": s.steps, "current": s.current,
                "notebooks": kernel.available(), "handoff": None, "profile": workspace.profile(s), "practice": {**x, "finished": practice.finished(s.sample, s.steps)}}
    d = db.get(Dataset, s.dataset_id)
    p = db.get(Project, d.project_id)
    h = db.scalar(select(Handoff).where(Handoff.dataset_id == d.id))
    team, profile = auth.team_of(db, db.get(User, s.user_id), p.id), workspace.profile(s)
    kinds = {2: ["business_ready", "gold_layer"], 3: ["final"]}.get(team.layer, [])
    applies = [k for k in p.quality_rules.get("applies_to", []) if k in kinds]
    return {"id": s.id, "quality": {"applies_to": applies, "checks": check(Rules(**p.quality_rules), profile)} if applies else None, "dataset": {"id": d.id, "name": d.name, "category": d.category, "sha256": d.data_sha256}, "project": {"id": p.id, "name": p.name}, "layer": team.layer,
            "steps": s.steps, "current": s.current, "notebooks": kernel.available(),
            "handoff": {"id": h.id, "status": h.status} if h else None, "profile": profile}


@router.get("/filters")
def list_filters(_: User = Depends(current_user)):
    return filters.catalogue()


@router.get("/sessions/{session_id}")
def get_state(s: WorkSession = Depends(reader), db: Session = Depends(get_db)):
    return state(db, s)


@router.delete("/sessions/{session_id}")
def end(s: WorkSession = Depends(session), db: Session = Depends(get_db)):
    workspace.close(db, s)
    db.commit()
    return {}


@router.get("/sessions/{session_id}/rows")
def rows(offset: int = 0, limit: int = 100, s: WorkSession = Depends(reader)):
    return data.rows(workspace.table(s), max(0, offset), min(max(1, limit), 500))


def run_filter(body: FilterRun, df: pd.DataFrame):
    try:
        return filters.run(body.filter, body.params, df)
    except filters.FilterError as e:
        raise HTTPException(422, str(e)) from None


@router.post("/sessions/{session_id}/filters/preview")
def preview(body: FilterRun, s: WorkSession = Depends(session)):
    before = workspace.table(s)
    after, code, params = run_filter(body, before)
    return {**filters.compare(before, after, params.get("columns") or [params.get("column")]), "code": code}


def apply_step(s: WorkSession, body: FilterRun):
    after, code, params = run_filter(body, workspace.table(s))
    workspace.push(s, after, {"filter": body.filter, "name": filters.FILTERS[body.filter]["name"], "params": params, "code": code})


def run_recipe(s: WorkSession, r: Recipe) -> list[dict]:
    """Applies every step it can, and returns the ones that do not fit this data."""
    skipped = []
    for step in r.steps:
        try:
            apply_step(s, FilterRun(filter=step["filter"], params=step["params"]))
        except HTTPException as e:
            skipped.append({"name": step["name"], "why": e.detail})
    return skipped


@router.post("/sessions/{session_id}/filters/apply")
def apply(body: FilterRun, s: WorkSession = Depends(session), db: Session = Depends(get_db)):
    apply_step(s, body)
    db.commit()
    return state(db, s)


@router.post("/sessions/{session_id}/goto/{step}")
def goto(step: int, s: WorkSession = Depends(session), db: Session = Depends(get_db)):
    """Undo and redo: moves to any earlier or later step."""
    if not 0 <= step <= len(s.steps):
        raise HTTPException(422, "No such step")
    s.current = step
    workspace.publish(s.id, step)
    db.commit()
    return state(db, s)


@router.get("/sessions/{session_id}/steps/{step}")
def step_detail(step: int, s: WorkSession = Depends(reader)):
    if not 1 <= step <= len(s.steps):
        raise HTTPException(404, "No such step")
    before, after = workspace.table(s, step - 1), workspace.table(s, step)
    # Stored steps have fresh row numbers, so rebuild the link for filters by running them again.
    params = s.steps[step - 1]["params"]
    if s.steps[step - 1].get("filter"):
        after, _, _ = filters.run(s.steps[step - 1]["filter"], params, before)
    return {**filters.compare(before, after, params.get("columns") or [params.get("column")]), "code": s.steps[step - 1]["code"], "name": s.steps[step - 1]["name"]}


@router.post("/sessions/{session_id}/chart")
def chart(body: Chart, s: WorkSession = Depends(session)):
    df = workspace.table(s)
    if body.x not in df.columns or (body.y and body.y not in df.columns):
        raise HTTPException(422, "Choose columns from this dataset")
    kx = data.kind(df[body.x])
    if body.kind == "histogram":
        if kx != "number":
            raise HTTPException(422, "A histogram needs a number column")
        h = data.histogram(df[body.x], body.bins)
        return {"type": "histogram", "title": f"Distribution of {body.x}", "x": body.x, "edges": h["edges"], "clipped": h.get("clipped"), "series": [{"name": "Rows", "values": h["counts"]}]}
    if body.agg != "count" or body.kind in ("scatter", "box"):
        if not body.y or data.kind(df[body.y]) != "number":
            raise HTTPException(422, "Choose a number column for the vertical axis")
    if body.kind == "scatter":
        if kx != "number":
            raise HTTPException(422, "A scatter plot needs a number column for both axes")
        part = df[[body.x, body.y]].astype("float64").dropna()
        total, part = len(part), part.sample(1500, random_state=0) if len(part) > 1500 else part
        return {"type": "scatter", "title": f"{body.y} against {body.x}", "x": body.x, "y": body.y, "points": part.to_numpy().tolist(), "note": f"{len(part):,} of {total:,} rows shown" if total > len(part) else ""}
    key = df[body.x]
    if body.kind == "box":
        groups = key.astype("str").value_counts().head(10).index
        boxes = []
        for g in groups:
            v = df.loc[key.astype("str") == g, body.y].dropna().astype(float)
            if len(v):
                q = v.quantile([0.25, 0.5, 0.75])
                low, high = data.iqr_bounds(v)
                inner = v[(v >= low) & (v <= high)]
                boxes.append({"label": str(g)[:30], "q1": q[0.25], "median": q[0.5], "q3": q[0.75], "low": float(inner.min()), "high": float(inner.max()), "outliers": int(len(v) - len(inner))})
        return {"type": "box", "title": f"{body.y} by {body.x}", "y": body.y, "boxes": boxes}
    if body.kind == "line" and kx == "date":
        span = (key.max() - key.min()).days
        key = key.dt.to_period("D" if span <= 120 else "M" if span <= 3650 else "Y").astype("str")
    grouped = df.groupby(key, dropna=False, observed=True)
    values = grouped.size() if body.agg == "count" else grouped[body.y].agg(body.agg)
    values = values.dropna()
    label = "Rows" if body.agg == "count" else f"{body.agg.capitalize()} of {body.y}"
    title = f"{label} by {body.x}"
    if body.kind == "line":
        values = values[values.index.notna()].sort_index().head(1000)
        return {"type": "line", "title": title, "x": body.x, "categories": [data.clean(i) if kx == "number" else str(i) for i in values.index], "series": [{"name": label, "values": [data.clean(v) for v in values]}]}
    total, values = len(values), values.sort_values(ascending=False).head(20)
    return {"type": "bar", "title": title, "categories": ["(missing)" if pd.isna(i) else str(i)[:40] for i in values.index], "series": [{"name": label, "values": [data.clean(v) for v in values]}],
            "note": f"Top 20 of {total:,}" if total > 20 else ""}


# ---- Notebook
@router.post("/sessions/{session_id}/cells/run")
def run_cell(body: Cell, s: WorkSession = Depends(session), db: Session = Depends(get_db)):
    f = workspace.folder(s.id)
    started = s.current
    try:
        result = kernel.get(s.id, f).run(body.code, body.theme)
    except kernel.KernelError as e:
        raise HTTPException(503, str(e)) from None
    saved = kernel.take_output(f) if any(o["type"] == "saved" for o in result["outputs"]) else None
    db.refresh(s)
    if s.status != "open":
        raise HTTPException(410, "This session has ended")
    if saved is not None:
        if s.current != started:
            raise HTTPException(409, "The dataset changed while this cell was running. Run it again")
        workspace.push_parquet(s, saved, {"filter": None, "name": "Notebook", "params": {}, "code": body.code[:20_000]})
        db.commit()
        result["state"] = state(db, s)
    return result


@router.post("/sessions/{session_id}/kernel/{action}")
def control(action: Literal["interrupt", "restart"], s: WorkSession = Depends(session)):
    if action == "restart":
        kernel.stop(s.id)
    elif s.id in kernel.kernels:
        kernel.kernels[s.id].interrupt()
    return {}


@router.get("/projects/{project_id}/notebooks")
def notebooks(project_id: str, user: User = Depends(employee), db: Session = Depends(get_db)):
    p = get_project(db, user, project_id)
    rows_ = db.scalars(select(Notebook).where(Notebook.project_id == p.id, Notebook.owner_id == user.id).order_by(Notebook.updated_at.desc()))
    return [{"id": n.id, "name": n.name, "updated_at": n.updated_at, "cells": json.loads(vault.master().unseal(n.content, "notebook:" + n.id))} for n in rows_]


@router.put("/projects/{project_id}/notebooks")
def save_notebook(project_id: str, body: NotebookBody, user: User = Depends(employee), db: Session = Depends(get_db)):
    """Keeps code and notes. Outputs can contain data, so they are never stored."""
    p = get_project(db, user, project_id)
    cells = [{"kind": "text" if c.get("kind") == "text" else "code", "source": str(c.get("source", ""))[:200_000]} for c in body.cells]
    n = db.scalar(select(Notebook).where(Notebook.project_id == p.id, Notebook.owner_id == user.id, Notebook.name == body.name))
    if not n:
        n = Notebook(id=str(uuid.uuid4()), project_id=p.id, owner_id=user.id, name=body.name, content=b"")
        db.add(n)
    n.content, n.updated_at = vault.master().seal(json.dumps(cells).encode(), "notebook:" + n.id), now()
    db.commit()
    return {"id": n.id}


# ---- Recipes
@router.get("/projects/{project_id}/recipes")
def recipes(project_id: str, user: User = Depends(employee), db: Session = Depends(get_db)):
    p = get_project(db, user, project_id)
    layer = auth.team_of(db, user, p.id).layer
    return [{"id": r.id, "name": r.name, "by": db.get(User, r.created_by).name, "steps": r.steps} for r in db.scalars(select(Recipe).where(Recipe.project_id == p.id, Recipe.layer == layer).order_by(Recipe.created_at.desc()))]


@router.post("/sessions/{session_id}/recipes", status_code=201)
def save_recipe(body: NewRecipe, s: WorkSession = Depends(real_only), db: Session = Depends(get_db)):
    steps = [{k: x[k] for k in ("filter", "name", "params")} for x in s.steps[: s.current] if x["filter"]]
    if not steps:
        raise HTTPException(422, "Apply at least one filter first. Notebook steps are not part of recipes")
    d = db.get(Dataset, s.dataset_id)
    r = Recipe(project_id=d.project_id, created_by=s.user_id, name=body.name, layer=auth.team_of(db, db.get(User, s.user_id), d.project_id).layer, steps=steps)
    db.add(r)
    db.commit()
    return {"id": r.id, "steps": len(steps)}


@router.post("/sessions/{session_id}/replay")
def replay(body: Replay, s: WorkSession = Depends(real_only), db: Session = Depends(get_db)):
    r = db.get(Recipe, body.recipe_id)
    if not r or r.project_id != db.get(Dataset, s.dataset_id).project_id:
        raise HTTPException(404, "Recipe not found")
    skipped = run_recipe(s, r)
    db.commit()
    return {**state(db, s), "skipped": skipped}


# ---- Gold features
def gold(s: WorkSession, db: Session):
    if (practice.SAMPLES[s.sample]["layer"] if s.sample else auth.team_of(db, db.get(User, s.user_id), project_id_of(db, s)).layer) != 3:
        raise HTTPException(403, "Feature selection belongs to the Gold team")


@router.get("/sessions/{session_id}/features")
def feature_overview(method: Literal["pearson", "spearman"] = "pearson", s: WorkSession = Depends(reader), db: Session = Depends(get_db)):
    gold(s, db)
    df = workspace.table(s)
    try:
        corr = features.correlation(df, method)
    except features.FeatureError:
        corr = None
    return {"correlation": corr, "targets": features.targets(df), "methods": features.METHODS}


@router.post("/sessions/{session_id}/features/suggest")
def feature_suggest(body: Suggest, s: WorkSession = Depends(session), db: Session = Depends(get_db)):
    gold(s, db)
    try:
        return features.suggest(workspace.table(s), body.target, body.task, body.k, body.scoring)
    except features.FeatureError as e:
        raise HTTPException(422, str(e)) from None


# ---- Saving
@router.post("/sessions/{session_id}/save", status_code=201)
def save(body: Save, s: WorkSession = Depends(real_only), user: User = Depends(employee), db: Session = Depends(get_db)):
    parent = db.get(Dataset, s.dataset_id)
    p = get_project(db, user, parent.project_id)
    open_project(p)
    team = auth.team_of(db, user, p.id)
    if (body.category == "final") != (team.layer == 3) or team.layer == 1:
        raise HTTPException(403, "Your team cannot save this kind of dataset")
    h = db.scalar(select(Handoff).where(Handoff.dataset_id == parent.id))
    if h and h.status != "accepted":
        raise HTTPException(409, "Accept the handoff before saving results from it")
    df = workspace.table(s)
    if body.columns is not None:
        if not body.columns or any(c not in df.columns for c in body.columns):
            raise HTTPException(422, "Choose columns from this dataset")
        df = df[list(dict.fromkeys(body.columns))]
    if not len(df):
        raise HTTPException(422, "The dataset has no rows left")
    profile = data.profile(df)
    m = {k: profile[k] for k in data.MEASURES}
    checks = check(Rules(**p.quality_rules), profile) if body.category in p.quality_rules.get("applies_to", []) else []
    if failed := [c for c in checks if not c["ok"]]:
        raise HTTPException(422, "Quality rules not met. " + ". ".join(f"{c['rule']} ({c['now']})" for c in failed))
    if body.category != "final" and not body.acknowledge and (m["duplicates"] or m["missing_cells"]):
        raise HTTPException(409, f"There are still {m['duplicates']:,} duplicate rows and {m['missing_cells']:,} missing values")
    steps = [x["name"] for x in s.steps[: s.current]]
    dataset_id, key, enc = service.new_encryptor(p.id)
    try:
        enc.update(data.to_bytes(df, "parquet"))
        enc.finish()
        next_team = service.team(db, p.id, 3) if body.category == "gold_layer" else None
        d = service.save_dataset(
            db, dataset_id=dataset_id, key=key, enc=enc, project=p, by=user, own_team=team, parent=parent, category=body.category, name=body.name, tag=body.tag.strip(),
            recipients=service.members(db, next_team) if next_team else [user], file_type="parquet", file_name=body.name + ".parquet", summary={**m, "steps": steps, "rules_passed": len(checks)},
            message=f"{body.name} is ready for the Gold team. Your key file is attached." if next_team else f"You saved {body.name}. Your key file is attached, in case you want to open it again.")
        if next_team:
            hand_over(db, d, team, next_team, user)
        db.commit()
    except BaseException:
        enc.abort()
        raise
    return {"id": d.id}


# ---- Assistant
@router.post("/sessions/{session_id}/ai/{feature}")
def assistant(feature: Literal["clean", "code", "features", "chat"], body: AiAsk, s: WorkSession = Depends(session), user: User = Depends(employee), db: Session = Depends(get_db)):
    project_id, profile = project_id_of(db, s), workspace.profile(s)
    block = ai.dataset_block(profile, ai.get_settings(db, user.company_id).blocked_columns)
    if feature == "clean":
        raw = ai.ask(db, user, "Cleaning suggestions", [{"role": "user", "content": block + "Suggest the most useful cleaning filters for this dataset, in the order to apply them. Give a short reason for each."}], project_id, ai.SCHEMA)
        return {"suggestions": ai.parse_suggestions(raw, profile)}
    if feature == "code":
        prompt = block + (f"Current cell:\n```python\n{body.code}\n```\n" if body.code else "") + (f"It fails with a {body.error}. Fix it.\n" if body.error else "") + f"Request: {body.question or 'Explain this code.'}\nReply with one Python code block and at most three sentences."
        return {"text": ai.ask(db, user, "Notebook code", [{"role": "user", "content": prompt}], project_id)}
    if feature == "features":
        r = body.result or {}
        known, hidden = {c["name"] for c in profile["columns"]}, {b.lower() for b in ai.get_settings(db, user.company_id).blocked_columns}
        ok = lambda c: c in known and c.lower() not in hidden  # noqa: E731
        facts = {"target": r.get("target") if ok(r.get("target", "")) else "hidden", "task": "logistic" if r.get("task") == "logistic" else "linear",
                 "sets": [{"columns": [c for c in x.get("columns", []) if ok(c)], "score": float(x.get("score", 0)), "metric": str(x.get("metric", ""))[:5], "overlap": str(x.get("overlap", ""))[:5]} for x in r.get("sets", [])[:6]]}
        return {"text": ai.ask(db, user, "Feature explanation", [{"role": "user", "content": block + f"<results>{json.dumps(facts)}</results>\nExplain in plain language what these column sets mean, which one looks best and why, and what to be careful about."}], project_id)}
    turns = [{"role": "assistant" if t.get("role") == "assistant" else "user", "content": str(t.get("content", ""))[:8000]} for t in body.history if t.get("content")]
    while turns and turns[0]["role"] == "assistant":
        turns.pop(0)
    if not body.question.strip():
        raise HTTPException(422, "Type a question")
    return {"text": ai.ask(db, user, "Dataset questions", [*turns, {"role": "user", "content": block + body.question}], project_id)}


@router.post("/projects/{project_id}/ai/summary")
def project_summary(project_id: str, user: User = Depends(require("manager")), db: Session = Depends(get_db)):
    from .projects import progress

    p = get_project(db, user, project_id)
    facts = {"status": p.status, "layers": progress(db, p)}
    return {"text": ai.ask(db, user, "Project summary", [{"role": "user", "content": f"<project>{json.dumps(facts)}</project>\nSummarise this project's progress for its manager in at most four sentences, and say what to do next."}], p.id)}


