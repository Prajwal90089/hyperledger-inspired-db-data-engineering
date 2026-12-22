import json
import re
import smtplib
import ssl
import time
from datetime import timedelta
from email.message import EmailMessage

from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import settings
from .db import Alert, Email, User, now
from .vault import master


def queue_email(db: Session, to: str, subject: str, body: str, attachment: tuple[str, str] | None = None):
    subject = re.sub(r"[\r\n]+", " ", subject)
    content = json.dumps({"body": body, "attachment": attachment}).encode()
    db.add(Email(to=to, subject=subject, content=master().seal(content, "email")))


def notify(db: Session, user: User, message: str, link: str = "", email: bool = True, attachment=None):
    """In-app alert, plus an email unless told otherwise."""
    db.add(Alert(user_id=user.id, message=message, link=link))
    if email:
        queue_email(db, user.email, message[:120], f"Hello {user.name},\n\n{message}\n\nOpen EnhanceX: {settings().public_url}{link}\n", attachment)


def _deliver(row: Email):
    s, content = settings(), json.loads(master().unseal(row.content, "email"))
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = s.mail_from, row.to, row.subject
    msg.set_content(content["body"])
    if content["attachment"]:
        name, text = content["attachment"]
        msg.add_attachment(text.encode(), maintype="application", subtype="json", filename=name)
    if s.mail_backend == "file":
        s.mail_dir.mkdir(parents=True, exist_ok=True)
        (s.mail_dir / f"{time.time_ns()}.eml").write_bytes(msg.as_bytes())
        return
    with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=20) as smtp:
        smtp.starttls(context=ssl.create_default_context())  # checks the mail server's certificate
        if s.smtp_user:
            smtp.login(s.smtp_user, s.smtp_password)
        smtp.send_message(msg)


def send_queued(db: Session, limit: int = 50) -> int:
    rows = db.scalars(
        select(Email).where(Email.status == "queued", Email.next_attempt_at <= now()).order_by(Email.created_at).limit(limit).with_for_update(skip_locked=True)
    ).all()
    for row in rows:
        try:
            _deliver(row)
            row.status, row.content = "sent", None
        except Exception as e:  # noqa: BLE001 - any delivery problem means retry later
            row.attempts += 1
            row.next_attempt_at = now() + timedelta(seconds=30 * 2 ** min(row.attempts, 8))
            if row.attempts >= 8:
                row.status = "failed"
            print(f"email {row.id} failed (attempt {row.attempts}): {type(e).__name__}")
    db.commit()
    return len(rows)
