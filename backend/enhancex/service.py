"""Rules shared by several endpoints: saving encrypted datasets, key files, rotation and exports."""
import base64
import json
import secrets
import uuid
from pathlib import Path

import boto3
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import crypto, data, ledger, vault
from .chain import Chain
from .config import settings
from .db import Dataset, Export, KeyRecipient, KeyRecord, LedgerBlock, Project, S3Connection, Team, TeamMember, User, now
from .mail import notify

LAYERS = {1: "Bronze", 2: "Silver", 3: "Gold"}


def new_encryptor(project_id: str) -> tuple[str, bytes, crypto.Encryptor]:
    dataset_id, key = str(uuid.uuid4()), crypto.new_key()
    path = settings().data_dir / project_id / f"{dataset_id}-{secrets.token_hex(4)}.enc"
    return dataset_id, key, crypto.Encryptor(path, key, dataset_id)


def path_of(d: Dataset) -> Path:
    return settings().data_dir / d.storage_path


def members(db: Session, team: Team) -> list[User]:
    return list(db.scalars(select(User).join(TeamMember, TeamMember.user_id == User.id).where(TeamMember.team_id == team.id, User.active)))


def team(db: Session, project_id: str, layer: int) -> Team:
    return db.scalar(select(Team).where(Team.project_id == project_id, Team.layer == layer))


def key_file(d: Dataset, record: KeyRecord, key: bytes, user: User) -> tuple[str, str]:
    body = {
        "version": 1, "projectId": d.project_id, "blockId": d.id, "fileName": d.name, "algorithm": "AES-256-GCM", "recipientId": user.id,
        "wrappedKey": crypto.wrap_for(user.encryption_public_key, key), "fingerprint": record.fingerprint,
    }
    safe = "".join(ch if ch.isalnum() else "-" for ch in d.name)[:40]
    return f"enhancex-key-{safe}-{d.id[:8]}.json", json.dumps(body, indent=2)


def send_key(db: Session, d: Dataset, record: KeyRecord, key: bytes, user: User, message: str):
    """Mails a key file only this person can open. People without security keys get theirs once they create them."""
    recipient = db.get(KeyRecipient, (record.id, user.id))
    if not recipient:
        recipient = KeyRecipient(key_id=record.id, user_id=user.id)
        db.add(recipient)
    link = f"/projects/{d.project_id}"
    if user.encryption_public_key:
        notify(db, user, message, link, attachment=key_file(d, record, key, user))
        recipient.sent_at = now()
    else:
        notify(db, user, message + " Sign in and create your security keys, and your key file will then be mailed to you.", link)


def save_dataset(db: Session, *, dataset_id: str, key: bytes, enc: crypto.Encryptor, project: Project, by: User, own_team: Team, recipients: list[User],
                 category: str, name: str, file_type: str, file_name: str, message: str, parent: Dataset | None = None, tag: str = "", summary: dict | None = None) -> Dataset:
    # The backup is written first: a dataset must never exist without a recoverable key.
    ref = vault.store_key(dataset_id, key)
    for old in db.scalars(select(Dataset).where(Dataset.project_id == project.id, Dataset.layer == own_team.layer, Dataset.category == category, Dataset.name == name)):
        old.version_status = "previous"
    d = Dataset(
        id=dataset_id, project_id=project.id, team_id=own_team.id, created_by=by.id, parent_id=parent.id if parent else None, layer=own_team.layer,
        category=category, name=name, tag=tag, file_name=file_name, file_type=file_type, size_bytes=enc.size, data_sha256=enc.plain.hexdigest(),
        ciphertext_sha256=enc.cipher.hexdigest(), storage_path=str(enc.path.relative_to(settings().data_dir)), summary=summary,
    )
    db.add(d)
    record = KeyRecord(dataset_id=d.id, fingerprint=crypto.fingerprint(key), vault_ref=ref)
    db.add(record)
    db.flush()
    ledger.append(db, project.id, "DATASET_SAVED", {
        "dataset": d.id, "parent": d.parent_id, "layer": d.layer, "category": category, "data_sha256": d.data_sha256, "ciphertext_sha256": d.ciphertext_sha256}, by.id)
    for user in recipients:
        send_key(db, d, record, key, user, message)
    ledger.append(db, project.id, "KEY_ISSUED", {"dataset": d.id, "key_fingerprint": record.fingerprint, "recipients": sorted(u.id for u in recipients)}, by.id)
    return d


def active_key(db: Session, d: Dataset) -> KeyRecord:
    return db.scalar(select(KeyRecord).where(KeyRecord.dataset_id == d.id, KeyRecord.status == "active"))


def backup_key(db: Session, d: Dataset) -> bytes:
    return vault.load_key(d.id, active_key(db, d).vault_ref)


def matches_ledger(db: Session, d: Dataset, recorded: dict) -> bool:
    """Compares a dataset and its current key with what the ledger says, which may be incomplete if someone changed it."""
    r, fingerprint = recorded.get(d.id, {}), active_key(db, d).fingerprint
    if fingerprint in r.get("retired", ()):  # a replaced key never returns, even if a newer entry says so
        return False
    return (r.get("data_sha256"), r.get("ciphertext_sha256"), r.get("key_fingerprint")) == (d.data_sha256, d.ciphertext_sha256, fingerprint)


def check_history(db: Session, d: Dataset):
    """Refuses a dataset whose record differs from the ledger, e.g. when an old file and its replaced key were put back."""
    tip = None
    if settings().chain_enabled and d.project_id not in settings().restored_projects.replace(" ", "").split(","):
        try:
            chain = Chain()
            if address := chain.project_address(d.project_id):
                tip = chain.tip(address)
        except Exception as e:  # noqa: BLE001 - people keep working during an outage, with the database's ledger alone
            print(f"check_history: {type(e).__name__}: {e}")
    # Read after the blockchain: the worker may add blocks there meanwhile, but only ones that are already in the database.
    blocks = db.scalars(select(LedgerBlock).where(LedgerBlock.project_id == d.project_id).order_by(LedgerBlock.index)).all()
    if (
        ledger.verify_local(blocks)
        or (tip and (tip[0] > len(blocks) or blocks[tip[0] - 1].block_hash != tip[1]))
        or not matches_ledger(db, d, ledger.recorded(blocks))
    ):
        raise HTTPException(409, "This dataset stays locked because its records do not match the project's ledger. Ask your manager to run Check now on the Blockchain tab")


def read_dataset(db: Session, d: Dataset, key: bytes) -> bytes:
    check_history(db, d)
    try:
        body = b"".join(crypto.decrypt_stream(path_of(d), key, d.id))
    except crypto.DecryptionError as e:
        raise HTTPException(422, str(e)) from None
    except FileNotFoundError:
        raise HTTPException(500, "The encrypted file is missing from storage") from None
    if data.sha256(body) != d.data_sha256:
        raise HTTPException(422, "The file does not match its recorded fingerprint")
    return body


def recipients(db: Session, record: KeyRecord) -> list[User]:
    """People who should still have the key: listed recipients who are still in a team of the project."""
    d = db.get(Dataset, record.dataset_id)
    return list(db.scalars(
        select(User).join(KeyRecipient, KeyRecipient.user_id == User.id).join(TeamMember, TeamMember.user_id == User.id)
        .where(KeyRecipient.key_id == record.id, TeamMember.project_id == d.project_id, User.active)))


def rotate(db: Session, d: Dataset, by: User) -> KeyRecord:
    """Re-encrypts with a new key, so a stolen key file no longer opens the stored data."""
    old = active_key(db, d)
    people, old_key, old_path = recipients(db, old), vault.load_key(d.id, old.vault_ref), path_of(d)
    key = crypto.new_key()
    enc = crypto.Encryptor(settings().data_dir / d.project_id / f"{d.id}-{secrets.token_hex(4)}.enc", key, d.id)
    try:
        for part in crypto.decrypt_stream(old_path, old_key, d.id):
            enc.update(part)
        enc.finish()
    except crypto.DecryptionError as e:
        enc.abort()
        raise HTTPException(422, str(e)) from None
    if enc.plain.hexdigest() != d.data_sha256:
        enc.abort()
        raise HTTPException(422, "The stored file does not match its recorded fingerprint")
    old.status = "revoked"
    record = KeyRecord(dataset_id=d.id, fingerprint=crypto.fingerprint(key), vault_ref=vault.store_key(d.id, key))
    db.add(record)
    d.storage_path, d.ciphertext_sha256 = str(enc.path.relative_to(settings().data_dir)), enc.cipher.hexdigest()
    db.flush()
    ledger.append(db, d.project_id, "KEY_ROTATED", {"dataset": d.id, "old_fingerprint": old.fingerprint, "key_fingerprint": record.fingerprint, "ciphertext_sha256": d.ciphertext_sha256}, by.id)
    for user in people:
        send_key(db, d, record, key, user, f"The key for {d.name} was replaced. Your new key file is attached. The old one no longer works.")
    db.commit()  # only drop the old copy once the new one is recorded
    old_path.unlink(missing_ok=True)
    (settings().vault_dir / old.vault_ref).unlink(missing_ok=True)
    return record


def s3_client(c: S3Connection, company_id: str):
    s = settings()
    extra = {"endpoint_url": s.s3_endpoint_url} if s.s3_endpoint_url else {}
    if c.role_arn:
        # The external ID stops one company from using another company's role through EnhanceX.
        creds = boto3.client("sts", region_name=c.region).assume_role(RoleArn=c.role_arn, RoleSessionName="enhancex", ExternalId=company_id)["Credentials"]
        extra |= {"aws_access_key_id": creds["AccessKeyId"], "aws_secret_access_key": creds["SecretAccessKey"], "aws_session_token": creds["SessionToken"]}
    elif not s.s3_allow_platform_credentials:
        raise HTTPException(422, "This connection needs an AWS role")
    return boto3.client("s3", region_name=c.region, **extra)


def export_bytes(db: Session, e: Export) -> bytes:
    d = db.get(Dataset, e.dataset_id)
    return data.to_bytes(data.read_raw(read_dataset(db, d, backup_key(db, d)), d.file_type), e.format)


def decode_key(b64: str) -> bytes:
    try:
        key = base64.b64decode(b64, validate=True)
    except ValueError:
        key = b""
    if len(key) != 32:
        raise HTTPException(422, "That key file is not valid")
    return key
