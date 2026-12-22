import base64
from datetime import timedelta

import pyotp
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, EmailStr
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .. import auth, crypto, service, vault
from ..auth import Identity, current_user, partial_identity
from ..config import settings
from ..db import Alert, Dataset, KeyRecipient, KeyRecord, LoginSession, OneTimeToken, User, get_db, now
from ..mail import notify, queue_email

router = APIRouter()


class Login(BaseModel):
    email: EmailStr
    password: str


class Code(BaseModel):
    code: str


class NewPassword(BaseModel):
    current: str
    new: str


class TokenPassword(BaseModel):
    token: str
    password: str


class EmailOnly(BaseModel):
    email: EmailStr


class PublicKeys(BaseModel):
    encryption_public_key: str
    signing_public_key: str
    password: str


def start_session(db: Session, response: Response, user: User, minutes: int = 720, mfa_ok: bool = False) -> LoginSession:
    token = auth.secrets.token_urlsafe(32)
    session = LoginSession(token_hash=auth.digest(token), user_id=user.id, expires_at=now() + timedelta(minutes=minutes), mfa_ok=mfa_ok)
    db.add(session)
    response.set_cookie(auth.COOKIE, token, max_age=minutes * 60, httponly=True, secure=settings().cookie_secure, samesite="strict", path="/")
    return session


def view(user: User, session: LoginSession, db: Session) -> dict:
    return {
        "id": user.id, "name": user.name, "email": user.email, "role": user.role, "company_id": user.company_id, "next": auth.next_step(user, session),
        "mfa": user.totp_enabled, "has_keys": bool(user.encryption_public_key), "encryption_public_key": user.encryption_public_key,
        "read_only": bool(user.company_id) and not auth.subscription_active(db, user.company_id),
    }


@router.post("/auth/login")
def login(body: Login, request: Request, response: Response, db: Session = Depends(get_db)):
    email, ip = body.email.lower(), request.client.host if request.client else "?"
    auth.rate_limit(db, "login:" + email, 8)
    auth.rate_limit(db, "ip:" + ip, 60)
    user = db.scalar(select(User).where(User.email == email))
    expired = user and user.temp_password_expires_at and user.temp_password_expires_at < now()
    if not auth.check_password(user, body.password) or not user.active or expired:
        auth.record_attempt(db, "login:" + email, "ip:" + ip)
        raise HTTPException(401, "The email or password is wrong")
    temporary = user.temp_password_expires_at is not None
    if temporary:
        user.temp_password_expires_at = now()  # works for one login only
    db.execute(delete(LoginSession).where(LoginSession.expires_at < now()))
    session = start_session(db, response, user, 30 if temporary else 720)
    db.commit()
    return view(user, session, db)


@router.post("/auth/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    db.execute(delete(LoginSession).where(LoginSession.token_hash == auth.digest(request.cookies.get(auth.COOKIE, ""))))
    db.commit()
    response.delete_cookie(auth.COOKIE, path="/")
    return {}


@router.get("/auth/me")
def me(ident: Identity = Depends(partial_identity), db: Session = Depends(get_db)):
    return view(ident.user, ident.session, db)


@router.post("/auth/change-password")
def change_password(body: NewPassword, response: Response, ident: Identity = Depends(partial_identity), db: Session = Depends(get_db)):
    user = ident.user
    if auth.next_step(user, ident.session) == "mfa_verify":
        raise HTTPException(403, "Enter your sign-in code first")
    auth.rate_limit(db, "change:" + user.id, 8)
    if not auth.check_password(user, body.current):
        auth.record_attempt(db, "change:" + user.id)
        raise HTTPException(400, "The current password is wrong")
    if body.new == body.current:
        raise HTTPException(422, "Choose a password you have not used here before")
    verified = ident.session.mfa_ok
    auth.set_password(db, user, body.new)
    session = start_session(db, response, user, mfa_ok=verified)
    db.commit()
    return view(user, session, db)


@router.post("/auth/forgot-password")
def forgot(body: EmailOnly, request: Request, db: Session = Depends(get_db)):
    key = "forgot:" + body.email.lower()
    auth.rate_limit(db, key, 3, 60)
    auth.record_attempt(db, key)
    user = db.scalar(select(User).where(User.email == body.email.lower(), User.active))
    if user:
        token = auth.issue_token(db, user, "reset", 1)
        queue_email(db, user.email, "Reset your EnhanceX password", f"Hello {user.name},\n\nChoose a new password within one hour:\n{settings().public_url}/set-password#{token}\n\nIf you did not ask for this, ignore this email.")
        db.commit()
    return {"message": "If that account exists, a reset link is on its way"}


@router.post("/auth/reset-password")
def reset(body: TokenPassword, db: Session = Depends(get_db)):
    """Used for both invitations and password resets. MFA stays on."""
    t = db.scalar(select(OneTimeToken).where(OneTimeToken.token_hash == auth.digest(body.token)).with_for_update())
    user = db.get(User, t.user_id) if t else None
    if not t or t.used_at or t.expires_at < now() or not user.active:
        raise HTTPException(400, "This link has expired or was already used")
    auth.set_password(db, user, body.password)
    t.used_at = now()
    db.commit()
    return {}


@router.post("/auth/mfa/setup")
def mfa_setup(ident: Identity = Depends(partial_identity), db: Session = Depends(get_db)):
    user = ident.user
    if user.totp_enabled or auth.next_step(user, ident.session) == "change_password":
        raise HTTPException(409, "Sign-in codes cannot be set up right now")
    secret = pyotp.random_base32()
    user.totp_secret = vault.master().seal(secret.encode(), "totp:" + user.id)
    db.commit()
    return {"secret": secret, "uri": pyotp.TOTP(secret).provisioning_uri(user.email, issuer_name="EnhanceX")}


@router.post("/auth/mfa/verify")
def mfa_verify(body: Code, ident: Identity = Depends(partial_identity), db: Session = Depends(get_db)):
    user = ident.user
    auth.rate_limit(db, "mfa:" + user.id, 8)
    if not user.totp_secret or not auth.check_totp(user, body.code):
        auth.record_attempt(db, "mfa:" + user.id)
        raise HTTPException(400, "That code is not right. Wait for a new code and try again")
    user.totp_enabled = ident.session.mfa_ok = True
    db.commit()
    return view(user, ident.session, db)


@router.put("/users/me/public-key")
def public_keys(body: PublicKeys, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """The password is asked again, because these keys decide who can open data and sign."""
    auth.rate_limit(db, "change:" + user.id, 8)
    if not auth.check_password(user, body.password):
        auth.record_attempt(db, "change:" + user.id)
        raise HTTPException(400, "The password is wrong")
    try:
        crypto.load_encryption_key(body.encryption_public_key)
        crypto.load_signing_key(body.signing_public_key)
    except (ValueError, base64.binascii.Error):
        raise HTTPException(422, "Those keys are not valid") from None
    first = not user.encryption_public_key
    user.encryption_public_key, user.signing_public_key = body.encryption_public_key, body.signing_public_key
    if first:  # key files that were waiting for this person
        for r in db.scalars(select(KeyRecipient).join(KeyRecord).where(KeyRecipient.user_id == user.id, KeyRecipient.sent_at.is_(None), KeyRecord.status == "active")):
            record = db.get(KeyRecord, r.key_id)
            d = db.get(Dataset, record.dataset_id)
            if auth.team_of(db, user, d.project_id):
                service.send_key(db, d, record, vault.load_key(d.id, record.vault_ref), user, f"Your key file for {d.name} is attached.")
    else:
        notify(db, user, "Your security keys were replaced. If this was not you, tell your manager now.")
    db.commit()
    return {}


@router.get("/alerts")
def alerts(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(Alert).where(Alert.user_id == user.id).order_by(Alert.created_at.desc()).limit(50))
    return [{"id": a.id, "message": a.message, "link": a.link, "created_at": a.created_at, "read": bool(a.read_at)} for a in rows]


@router.post("/alerts/read")
def read_alerts(ident: Identity = Depends(partial_identity), db: Session = Depends(get_db)):
    for a in db.scalars(select(Alert).where(Alert.user_id == ident.user.id, Alert.read_at.is_(None))):
        a.read_at = now()
    db.commit()
    return {}
