"""enhancex-admin: server setup commands."""
import argparse
import os
import secrets
from datetime import timedelta
from pathlib import Path

from eth_account import Account
from sqlalchemy import delete, func, select

from . import auth, vault
from .chain import Chain
from .config import settings
from .db import Email, LedgerBlock, LoginSession, SessionLocal, User, WorkSession, now


def write_secret(path: Path, value: str) -> bool:
    if path.exists():
        return False
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
        f.write(value)
    return True


def init_keys(_):
    s = settings()
    if s.vault_backend == "local":
        made = write_secret(s.master_key_file, secrets.token_hex(32))
        print(f"Master key: {s.master_key_file} ({'created. Back it up offline: without it, no key backup can be opened' if made else 'already exists'})")
    made = write_secret(s.chain_writer_key_file, "0x" + secrets.token_hex(32))
    print(f"Blockchain writer key: {s.chain_writer_key_file} ({'created' if made else 'already exists'})")
    print("Writer address:", Account.from_key(s.chain_writer_key_file.read_text().strip()).address)


def migrate(_):
    from alembic import command
    from alembic.config import Config

    cfg = Config()
    cfg.set_main_option("script_location", str(Path(__file__).parent / "migrations"))
    command.upgrade(cfg, "head")
    print("Database is up to date")


def temporary_password(user: User) -> str:
    password = secrets.token_urlsafe(18)  # 144 bits
    user.password_hash = auth.hasher.hash(password)
    user.must_change_password, user.temp_password_expires_at = True, now() + timedelta(hours=24)
    return password


def show(email: str, password: str):
    print(f"\nEmail:              {email}\nTemporary password: {password}\n\nThis is shown once. It works for one login within 24 hours.\nSign in at {settings().public_url}")


def bootstrap(args):
    with SessionLocal() as db:
        if db.scalar(select(User).where(User.role == "platform_admin")):
            raise SystemExit("A platform admin already exists. To regain access, use: enhancex-admin reset --email ADDRESS")
        user = User(name=args.name, email=args.email.lower(), role="platform_admin")
        password = temporary_password(user)
        db.add(user)
        db.commit()
        show(user.email, password)


def reset(args):
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == args.email.lower(), User.role == "platform_admin"))
        if not user:
            raise SystemExit("No platform admin has that email address")
        password = temporary_password(user)
        user.totp_enabled, user.totp_secret, user.active = False, None, True
        db.execute(delete(LoginSession).where(LoginSession.user_id == user.id))
        db.commit()
        print("audit: platform admin access was reset for", user.id)
        show(user.email, password)


def deploy_factory(args):
    if settings().chain_factory_address and not args.force:
        raise SystemExit("A factory address is already set. A second factory would start an empty registry of projects")
    print("EX_CHAIN_FACTORY_ADDRESS=" + Chain().deploy_factory())


def check(_):
    vault.master()
    print("Vault: ok")
    with SessionLocal() as db:
        print("Database: ok, users:", len(db.scalars(select(User.id)).all()))
    if settings().chain_enabled:
        c = Chain()
        print("Besu: ok, block", c.w3.eth.block_number, "| projects on chain:", c.factory().functions.total().call())


def status(_):
    """For monitoring: exits with 1 when mail or blockchain writing is stuck."""
    late = now() - timedelta(minutes=10)
    with SessionLocal() as db:
        mail = db.scalar(select(func.count()).select_from(Email).where(Email.status == "queued", Email.created_at < late))
        failed = db.scalar(select(func.count()).select_from(Email).where(Email.status == "failed"))
        blocks = db.scalar(select(func.count()).select_from(LedgerBlock).where(LedgerBlock.tx_hash.is_(None), LedgerBlock.occurred_at < int(late.timestamp()))) if settings().chain_enabled else 0
        sessions = db.scalar(select(func.count()).select_from(WorkSession).where(WorkSession.status == "open"))
    print(f"open_sessions={sessions} mail_late={mail} mail_failed={failed} ledger_late={blocks}")
    if mail or failed or blocks:
        raise SystemExit(1)


def main():
    p = argparse.ArgumentParser(prog="enhancex-admin")
    sub = p.add_subparsers(required=True)
    for name, fn, text in (("init-keys", init_keys, "create the master and blockchain keys"), ("migrate", migrate, "create or update database tables"), ("check", check, "test the connections"), ("status", status, "show queues; exits with 1 if something is stuck")):
        sub.add_parser(name, help=text).set_defaults(fn=fn)
    b = sub.add_parser("bootstrap", help="create the first platform admin")
    b.add_argument("--email", required=True)
    b.add_argument("--name", default="Platform admin")
    b.set_defaults(fn=bootstrap)
    r = sub.add_parser("reset", help="give a platform admin a new temporary password")
    r.add_argument("--email", required=True)
    r.set_defaults(fn=reset)
    d = sub.add_parser("deploy-factory", help="deploy the project registry contract, once")
    d.add_argument("--force", action="store_true")
    d.set_defaults(fn=deploy_factory)
    args = p.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
