from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from .. import ai, auth
from ..auth import current_user, require
from ..config import settings
from ..db import AiRequest, Company, LoginSession, Project, Subscription, User, get_db, now
from ..mail import queue_email

router = APIRouter()
platform = require("platform_admin")
company_admin = require("company_admin")


class NewCompany(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    admin_name: str = Field(min_length=1, max_length=120)
    admin_email: EmailStr
    subscription_type: str = Field("standard", max_length=40)
    allotted_days: int = Field(365, ge=1, le=3660)


class NewSubscription(BaseModel):
    type: str = Field("standard", max_length=40)
    allotted_days: int = Field(ge=1, le=3660)
    start_date: datetime | None = None


class NewUser(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: EmailStr
    role: str = Field(pattern="^(company_admin|manager|employee)$")


class UserChange(BaseModel):
    role: str | None = Field(None, pattern="^(company_admin|manager|employee)$")
    active: bool | None = None


class AiChange(BaseModel):
    enabled: bool
    monthly_token_limit: int = Field(ge=0, le=1_000_000_000)
    blocked_columns: list[str] = Field(default=[], max_length=500)


def invite(db: Session, company_id: str, name: str, email: str, role: str) -> User:
    if db.scalar(select(User).where(User.email == email.lower())):
        raise HTTPException(409, "That email address is already in use")
    user = User(company_id=company_id, name=name, email=email.lower(), role=role)
    db.add(user)
    db.flush()
    send_invite(db, user)
    return user


def send_invite(db: Session, user: User):
    token = auth.issue_token(db, user, "invite", 72)
    queue_email(db, user.email, "Your EnhanceX account", f"Hello {user.name},\n\nChoose your password within three days:\n{settings().public_url}/set-password#{token}\n")


def sub_view(s: Subscription) -> dict:
    end = s.start_date + timedelta(days=s.allotted_days)
    return {"id": s.id, "type": s.type, "start_date": s.start_date, "end_date": end, "allotted_days": s.allotted_days, "active": s.start_date <= now() < end}


def user_view(u: User) -> dict:
    return {"id": u.id, "name": u.name, "email": u.email, "role": u.role, "active": u.active, "joined": bool(u.password_hash), "has_keys": bool(u.encryption_public_key)}


@router.get("/companies")
def companies(_: User = Depends(platform), db: Session = Depends(get_db)):
    users = dict(db.execute(select(User.company_id, func.count()).group_by(User.company_id)).all())
    projects = dict(db.execute(select(Project.company_id, func.count()).group_by(Project.company_id)).all())
    out = []
    for c in db.scalars(select(Company).order_by(Company.name)):
        subs = [sub_view(s) for s in db.scalars(select(Subscription).where(Subscription.company_id == c.id).order_by(Subscription.start_date.desc()))]
        out.append({"id": c.id, "name": c.name, "users": users.get(c.id, 0), "projects": projects.get(c.id, 0), "subscriptions": subs, "active": any(s["active"] for s in subs)})
    return out


@router.post("/companies", status_code=201)
def create_company(body: NewCompany, _: User = Depends(platform), db: Session = Depends(get_db)):
    if db.scalar(select(Company).where(Company.name == body.name)):
        raise HTTPException(409, "A company with that name already exists")
    c = Company(name=body.name)
    db.add(c)
    db.flush()
    db.add(Subscription(company_id=c.id, type=body.subscription_type, start_date=now(), allotted_days=body.allotted_days))
    invite(db, c.id, body.admin_name, body.admin_email, "company_admin")
    db.commit()
    return {"id": c.id}


@router.post("/companies/{company_id}/subscriptions", status_code=201)
def add_subscription(company_id: str, body: NewSubscription, _: User = Depends(platform), db: Session = Depends(get_db)):
    if not db.get(Company, company_id):
        raise HTTPException(404, "Company not found")
    start = body.start_date or now()
    s = Subscription(company_id=company_id, type=body.type, start_date=start if start.tzinfo else start.replace(tzinfo=timezone.utc), allotted_days=body.allotted_days)
    db.add(s)
    db.commit()
    return sub_view(s)


@router.get("/users")
def users(user: User = Depends(require("company_admin", "manager")), db: Session = Depends(get_db)):
    q = select(User).where(User.company_id == user.company_id).order_by(User.name)
    if user.role == "manager":
        q = q.where(User.role == "employee", User.active)
    return [user_view(u) for u in db.scalars(q)]


@router.post("/users", status_code=201)
def create_user(body: NewUser, user: User = Depends(company_admin), db: Session = Depends(get_db)):
    u = invite(db, user.company_id, body.name, body.email, body.role)
    db.commit()
    return user_view(u)


def own_user(db: Session, admin: User, user_id: str) -> User:
    u = db.get(User, user_id)
    if not u or u.company_id != admin.company_id:
        raise HTTPException(404, "User not found")
    return u


@router.patch("/users/{user_id}")
def change_user(user_id: str, body: UserChange, user: User = Depends(company_admin), db: Session = Depends(get_db)):
    u = own_user(db, user, user_id)
    if u.id == user.id:
        raise HTTPException(409, "You cannot change your own account here")
    if body.role and body.role != u.role:
        if u.role == "manager" and db.scalar(select(func.count()).select_from(Project).where(Project.manager_id == u.id, Project.status == "active")):
            raise HTTPException(409, "This manager still has active projects")
        u.role = body.role
    if body.active is not None:
        u.active = body.active
    db.execute(delete(LoginSession).where(LoginSession.user_id == u.id))
    db.commit()
    return user_view(u)


@router.post("/users/{user_id}/invite")
def resend(user_id: str, user: User = Depends(company_admin), db: Session = Depends(get_db)):
    u = own_user(db, user, user_id)
    if u.password_hash:
        raise HTTPException(409, "This person has already joined")
    send_invite(db, u)
    db.commit()
    return {}


def ai_view(db: Session, company_id: str) -> dict:
    s = ai.get_settings(db, company_id)
    by = db.execute(select(AiRequest.feature, func.count(), func.sum(AiRequest.tokens_used)).where(AiRequest.company_id == company_id).group_by(AiRequest.feature)).all()
    return {"enabled": s.enabled, "monthly_token_limit": s.monthly_token_limit, "blocked_columns": s.blocked_columns, "configured": bool(settings().anthropic_api_key),
            "used": ai.used_this_month(db, company_id), "features": [{"label": f, "requests": n, "value": int(t or 0)} for f, n, t in by]}


@router.get("/ai-settings")
def get_ai(user: User = Depends(current_user), db: Session = Depends(get_db)):
    if user.role == "platform_admin":
        raise HTTPException(403, "You do not have access to this")
    v = ai_view(db, user.company_id)
    db.commit()
    return v if user.role == "company_admin" else {"enabled": v["enabled"], "configured": v["configured"]}


@router.put("/ai-settings")
def put_ai(body: AiChange, user: User = Depends(company_admin), db: Session = Depends(get_db)):
    s = ai.get_settings(db, user.company_id)
    s.enabled, s.monthly_token_limit, s.blocked_columns = body.enabled, body.monthly_token_limit, [b.strip() for b in body.blocked_columns if b.strip()]
    db.commit()
    return ai_view(db, user.company_id)
