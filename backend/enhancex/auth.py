import hashlib
import secrets
import time
from datetime import timedelta

import pyotp
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import Depends, HTTPException, Request
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from . import crypto
from .db import LoginAttempt, LoginSession, OneTimeToken, Project, Subscription, Team, TeamMember, User, get_db, now
from .vault import master

COOKIE = "ex_session"
hasher = PasswordHasher()
DUMMY = hasher.hash(secrets.token_hex())
MFA_ROLES = {"platform_admin", "company_admin", "manager"}


def digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def check_password(user: User | None, password: str) -> bool:
    """Takes the same time whether or not the account exists."""
    try:
        return hasher.verify(user.password_hash if user and user.password_hash else DUMMY, password) and bool(user and user.password_hash)
    except (VerificationError, InvalidHashError):
        return False


def set_password(db: Session, user: User, password: str):
    if len(password) < 12:
        raise HTTPException(422, "Use at least 12 characters")
    if password.lower() in (user.email.lower(), user.name.lower()) or len(set(password)) < 5:
        raise HTTPException(422, "That password is too easy to guess")
    user.password_hash = hasher.hash(password)
    user.must_change_password, user.temp_password_expires_at = False, None
    db.execute(delete(LoginSession).where(LoginSession.user_id == user.id))


def issue_token(db: Session, user: User, purpose: str, hours: int) -> str:
    db.execute(delete(OneTimeToken).where(OneTimeToken.user_id == user.id, OneTimeToken.purpose == purpose))
    token = secrets.token_urlsafe(32)
    db.add(OneTimeToken(token_hash=digest(token), user_id=user.id, purpose=purpose, expires_at=now() + timedelta(hours=hours)))
    return token


def rate_limit(db: Session, key: str, limit: int, minutes: int = 15):
    count = db.scalar(select(func.count()).select_from(LoginAttempt).where(LoginAttempt.key == key, LoginAttempt.at > now() - timedelta(minutes=minutes)))
    if count >= limit:
        raise HTTPException(429, "Too many attempts. Try again in a few minutes")


def record_attempt(db: Session, *keys: str):
    db.add_all(LoginAttempt(key=k) for k in keys)
    db.execute(delete(LoginAttempt).where(LoginAttempt.at < now() - timedelta(days=1)))
    db.commit()


def totp_secret(user: User) -> str:
    return master().unseal(user.totp_secret, "totp:" + user.id).decode()


def check_totp(user: User, code: str) -> bool:
    """Each code works once."""
    step, totp = int(time.time()) // 30, pyotp.TOTP(totp_secret(user))
    for s in (step, step - 1):
        if s > user.totp_last_step and secrets.compare_digest(totp.at(s * 30), code.strip()):
            user.totp_last_step = s
            return True
    return False


def next_step(user: User, session: LoginSession) -> str:
    if user.totp_enabled and not session.mfa_ok:
        return "mfa_verify"
    if user.must_change_password:
        return "change_password"
    if user.role in MFA_ROLES and not user.totp_enabled:
        return "mfa_setup"
    return "ready"


class Identity:
    def __init__(self, user: User, session: LoginSession):
        self.user, self.session = user, session


def partial_identity(request: Request, db: Session = Depends(get_db)) -> Identity:
    """Signed in, but possibly still owing MFA or a password change."""
    session = db.get(LoginSession, digest(request.cookies.get(COOKIE, "")))
    if not session or session.expires_at < now():
        raise HTTPException(401, "Please sign in")
    user = db.get(User, session.user_id)
    if not user.active:
        raise HTTPException(401, "This account is disabled")
    return Identity(user, session)


def subscription_active(db: Session, company_id: str) -> bool:
    subs = db.scalars(select(Subscription).where(Subscription.company_id == company_id)).all()
    return any(s.start_date <= now() < s.start_date + timedelta(days=s.allotted_days) for s in subs)


def current_user(request: Request, ident: Identity = Depends(partial_identity), db: Session = Depends(get_db)) -> User:
    if next_step(ident.user, ident.session) != "ready":
        raise HTTPException(403, "Finish signing in first")
    user = ident.user
    if user.company_id and request.method not in ("GET", "HEAD") and not subscription_active(db, user.company_id):
        raise HTTPException(402, "Your company's subscription has ended, so EnhanceX is read-only")
    return user


def require(*roles: str):
    def dep(user: User = Depends(current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(403, "You do not have access to this")
        return user

    return dep


def get_project(db: Session, user: User, project_id: str) -> Project:
    """404 rather than 403, so other companies' projects are not even confirmed to exist."""
    p = db.get(Project, project_id)
    ok = p and p.company_id == user.company_id and (
        user.role == "company_admin" or (user.role == "manager" and p.manager_id == user.id) or (user.role == "employee" and team_of(db, user, p.id))
    )
    if not ok:
        raise HTTPException(404, "Project not found")
    return p


def managed_project(db: Session, user: User, project_id: str) -> Project:
    p = get_project(db, user, project_id)
    if p.manager_id != user.id:
        raise HTTPException(403, "Only the project's manager can do this")
    return p


def team_of(db: Session, user: User, project_id: str) -> Team | None:
    return db.scalar(select(Team).join(TeamMember, TeamMember.team_id == Team.id).where(Team.project_id == project_id, TeamMember.user_id == user.id))


def require_signature(user: User, statement: str, signature: str):
    if not user.signing_public_key:
        raise HTTPException(409, "Create your security keys first")
    if not crypto.verify_signature(user.signing_public_key, statement, signature):
        raise HTTPException(400, "The signature is not valid")
