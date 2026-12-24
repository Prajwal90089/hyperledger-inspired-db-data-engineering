import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    create_engine,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

from .config import settings

engine = create_engine(settings().database_url, pool_pre_ping=True, pool_size=10, max_overflow=20)
SessionLocal = sessionmaker(engine, expire_on_commit=False)


def now() -> datetime:
    return datetime.now(timezone.utc)


def get_db():
    with SessionLocal() as db:
        yield db


class Base(DeclarativeBase):
    type_annotation_map = {datetime: DateTime(timezone=True), str: Text, dict: JSON, list: JSON}


def pk():
    return mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))


def fk(target: str, **kw):
    return mapped_column(String(36), ForeignKey(target), index=True, **kw)


class Company(Base):
    __tablename__ = "companies"
    id: Mapped[str] = pk()
    name: Mapped[str] = mapped_column(unique=True)
    created_at: Mapped[datetime] = mapped_column(default=now)


class Subscription(Base):
    __tablename__ = "subscriptions"
    id: Mapped[str] = pk()
    company_id: Mapped[str] = fk("companies.id")
    type: Mapped[str]
    start_date: Mapped[datetime]
    allotted_days: Mapped[int]


class User(Base):
    """Every login. Platform admins have no company."""

    __tablename__ = "users"
    id: Mapped[str] = pk()
    company_id: Mapped[str | None] = fk("companies.id", nullable=True)
    name: Mapped[str]
    email: Mapped[str] = mapped_column(unique=True)
    role: Mapped[str] = mapped_column(String(20))  # platform_admin | company_admin | manager | employee
    password_hash: Mapped[str | None]
    must_change_password: Mapped[bool] = mapped_column(default=False)
    temp_password_expires_at: Mapped[datetime | None]
    totp_secret: Mapped[bytes | None] = mapped_column(LargeBinary)  # encrypted
    totp_enabled: Mapped[bool] = mapped_column(default=False)
    totp_last_step: Mapped[int] = mapped_column(BigInteger, default=0)
    encryption_public_key: Mapped[str | None]  # RSA-OAEP, SPKI base64
    signing_public_key: Mapped[str | None]  # ECDSA P-256, SPKI base64
    active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(default=now)


class LoginSession(Base):
    __tablename__ = "login_sessions"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = fk("users.id")
    mfa_ok: Mapped[bool] = mapped_column(default=False)
    expires_at: Mapped[datetime]


class LoginAttempt(Base):
    __tablename__ = "login_attempts"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    key: Mapped[str] = mapped_column(index=True)
    at: Mapped[datetime] = mapped_column(default=now, index=True)


class OneTimeToken(Base):
    __tablename__ = "one_time_tokens"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = fk("users.id")
    purpose: Mapped[str]  # invite | reset
    expires_at: Mapped[datetime]
    used_at: Mapped[datetime | None]


class Project(Base):
    """A channel in the owner's schema: one channel per project."""

    __tablename__ = "channels"
    id: Mapped[str] = pk()
    company_id: Mapped[str] = fk("companies.id")
    manager_id: Mapped[str] = fk("users.id")
    name: Mapped[str]
    purpose: Mapped[str] = mapped_column(default="")
    status: Mapped[str] = mapped_column(default="active")  # active | completed
    contract_address: Mapped[str | None]
    quality_rules: Mapped[dict] = mapped_column(default=dict)  # see quality.Rules
    created_at: Mapped[datetime] = mapped_column(default=now)


class Team(Base):
    """A peer in the owner's schema: one team per layer."""

    __tablename__ = "peers"
    __table_args__ = (UniqueConstraint("project_id", "layer"),)
    id: Mapped[str] = pk()
    project_id: Mapped[str] = fk("channels.id")
    layer: Mapped[int]  # 1 bronze, 2 silver, 3 gold
    name: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(default=now)


class TeamMember(Base):
    __tablename__ = "peer_members"
    __table_args__ = (UniqueConstraint("project_id", "user_id"),)  # one team per person per project
    team_id: Mapped[str] = mapped_column(ForeignKey("peers.id"), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), primary_key=True)
    project_id: Mapped[str] = fk("channels.id")
    added_at: Mapped[datetime] = mapped_column(default=now)


class S3Connection(Base):
    __tablename__ = "s3_connections"
    id: Mapped[str] = pk()
    project_id: Mapped[str] = fk("channels.id")
    name: Mapped[str]
    bucket: Mapped[str]
    prefix: Mapped[str] = mapped_column(default="")
    region: Mapped[str]
    role_arn: Mapped[str] = mapped_column(default="")
    removed_at: Mapped[datetime | None]  # kept, because imported files and exports refer to it


class Dataset(Base):
    """One saved, encrypted dataset version (peer_data in the owner's schema)."""

    __tablename__ = "peer_data"
    id: Mapped[str] = pk()
    project_id: Mapped[str] = fk("channels.id")
    team_id: Mapped[str] = fk("peers.id")
    created_by: Mapped[str] = fk("users.id")
    parent_id: Mapped[str | None] = fk("peer_data.id", nullable=True)
    layer: Mapped[int]
    category: Mapped[str]  # raw | business_ready | gold_layer | final
    name: Mapped[str]
    tag: Mapped[str] = mapped_column(default="")
    file_name: Mapped[str]
    file_type: Mapped[str]  # csv | xlsx | parquet
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    data_sha256: Mapped[str] = mapped_column(String(64))
    ciphertext_sha256: Mapped[str] = mapped_column(String(64))
    storage_path: Mapped[str]
    version_status: Mapped[str] = mapped_column(default="latest")  # latest | previous
    summary: Mapped[dict | None]  # counts only: rows, columns, quality score, steps
    created_at: Mapped[datetime] = mapped_column(default=now)


class LedgerBlock(Base):
    """Local copy of the project's chain. Mirrored to the ProjectChain contract by the worker."""

    __tablename__ = "ledger_blocks"
    __table_args__ = (UniqueConstraint("project_id", "index"),)
    id: Mapped[str] = pk()
    project_id: Mapped[str] = fk("channels.id")
    index: Mapped[int]
    event: Mapped[str] = mapped_column(String(31))
    payload: Mapped[dict]
    salt: Mapped[str] = mapped_column(String(64))
    data_hash: Mapped[str] = mapped_column(String(66))
    previous_hash: Mapped[str] = mapped_column(String(66))
    block_hash: Mapped[str] = mapped_column(String(66))
    actor_id: Mapped[str | None] = fk("users.id", nullable=True)
    occurred_at: Mapped[int] = mapped_column(BigInteger)
    tx_hash: Mapped[str | None] = mapped_column(String(66))


class KeyRecord(Base):
    __tablename__ = "key_records"
    id: Mapped[str] = pk()
    dataset_id: Mapped[str] = fk("peer_data.id")
    fingerprint: Mapped[str] = mapped_column(String(64))
    vault_ref: Mapped[str]
    status: Mapped[str] = mapped_column(default="active")  # active | revoked
    created_at: Mapped[datetime] = mapped_column(default=now)


class KeyRecipient(Base):
    __tablename__ = "key_recipients"
    key_id: Mapped[str] = mapped_column(ForeignKey("key_records.id"), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), primary_key=True)
    sent_at: Mapped[datetime | None]  # empty until the person has registered a public key
    last_used_at: Mapped[datetime | None]


class RecoveryRequest(Base):
    __tablename__ = "key_recovery_requests"
    id: Mapped[str] = pk()
    dataset_id: Mapped[str] = fk("peer_data.id")
    requested_by: Mapped[str] = fk("users.id")
    kind: Mapped[str]  # lost | stolen
    reason: Mapped[str] = mapped_column(default="")
    status: Mapped[str] = mapped_column(default="pending")
    decided_by: Mapped[str | None] = fk("users.id", nullable=True)
    created_at: Mapped[datetime] = mapped_column(default=now)


class Handoff(Base):
    __tablename__ = "handoffs"
    id: Mapped[str] = pk()
    dataset_id: Mapped[str] = fk("peer_data.id", unique=True)
    from_team: Mapped[str] = fk("peers.id")
    to_team: Mapped[str] = fk("peers.id")
    status: Mapped[str] = mapped_column(default="pending")  # pending | accepted | rejected
    decided_by: Mapped[str | None] = fk("users.id", nullable=True)
    reason: Mapped[str] = mapped_column(default="")
    signature: Mapped[str | None]
    created_at: Mapped[datetime] = mapped_column(default=now)
    decided_at: Mapped[datetime | None]


class Export(Base):
    __tablename__ = "exports"
    id: Mapped[str] = pk()
    dataset_id: Mapped[str] = fk("peer_data.id")
    requested_by: Mapped[str] = fk("users.id")
    destination: Mapped[str]  # s3 | download
    connection_id: Mapped[str | None] = fk("s3_connections.id", nullable=True)
    file_name: Mapped[str]
    format: Mapped[str]
    status: Mapped[str] = mapped_column(default="pending")  # pending | approved | rejected | completed | failed
    decided_by: Mapped[str | None] = fk("users.id", nullable=True)
    reason: Mapped[str] = mapped_column(default="")
    signature: Mapped[str | None]
    error: Mapped[str] = mapped_column(default="")
    created_at: Mapped[datetime] = mapped_column(default=now)
    decided_at: Mapped[datetime | None]


class WorkSession(Base):
    """An unlocked dataset. The data itself lives only in the memory-backed workspace."""

    __tablename__ = "work_sessions"
    __table_args__ = (CheckConstraint("(dataset_id IS NULL) <> (sample IS NULL)", name="ck_work_sessions_one_source"),)
    id: Mapped[str] = pk()
    dataset_id: Mapped[str | None] = fk("peer_data.id")
    sample: Mapped[str | None]  # an example dataset, for practice
    user_id: Mapped[str] = fk("users.id")
    status: Mapped[str] = mapped_column(default="open")  # open | closed
    steps: Mapped[list] = mapped_column(default=list)
    current: Mapped[int] = mapped_column(default=0)
    created_at: Mapped[datetime] = mapped_column(default=now)
    last_active_at: Mapped[datetime] = mapped_column(default=now)


class Recipe(Base):
    __tablename__ = "recipes"
    id: Mapped[str] = pk()
    project_id: Mapped[str] = fk("channels.id")
    created_by: Mapped[str] = fk("users.id")
    name: Mapped[str]
    layer: Mapped[int]
    steps: Mapped[list]
    created_at: Mapped[datetime] = mapped_column(default=now)


class ImportSchedule(Base):
    """Looks in an S3 folder every so often and brings in new files."""

    __tablename__ = "import_schedules"
    id: Mapped[str] = pk()
    project_id: Mapped[str] = fk("channels.id")
    connection_id: Mapped[str] = fk("s3_connections.id")
    created_by: Mapped[str] = fk("users.id")
    recipe_id: Mapped[str | None] = fk("recipes.id")  # applied when Silver unlocks the file
    name: Mapped[str]
    folder: Mapped[str] = mapped_column(default="")  # inside the connection's folder
    name_contains: Mapped[str] = mapped_column(default="")
    every_minutes: Mapped[int]
    active: Mapped[bool] = mapped_column(default=True)
    error: Mapped[str] = mapped_column(default="")
    last_run_at: Mapped[datetime | None]
    next_run_at: Mapped[datetime] = mapped_column(default=now)
    created_at: Mapped[datetime] = mapped_column(default=now)


class ImportedFile(Base):
    """One version of an S3 file, so that it is brought in only once."""

    __tablename__ = "imported_files"
    __table_args__ = (UniqueConstraint("connection_id", "key", "etag"),)
    id: Mapped[str] = pk()
    connection_id: Mapped[str] = fk("s3_connections.id")
    schedule_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("import_schedules.id", ondelete="SET NULL"), index=True)
    dataset_id: Mapped[str | None] = fk("peer_data.id")
    recipe_id: Mapped[str | None] = fk("recipes.id")
    key: Mapped[str]
    etag: Mapped[str]
    status: Mapped[str]  # existing (there before the schedule) | imported | failed
    error: Mapped[str] = mapped_column(default="")
    at: Mapped[datetime] = mapped_column(default=now)


class Notebook(Base):
    __tablename__ = "notebooks"
    __table_args__ = (UniqueConstraint("project_id", "owner_id", "name"),)
    id: Mapped[str] = pk()
    project_id: Mapped[str] = fk("channels.id")
    owner_id: Mapped[str] = fk("users.id")
    name: Mapped[str]
    content: Mapped[bytes] = mapped_column(LargeBinary)  # encrypted; code and notes only, never outputs
    updated_at: Mapped[datetime] = mapped_column(default=now)


class Alert(Base):
    __tablename__ = "alerts"
    id: Mapped[str] = pk()
    user_id: Mapped[str] = fk("users.id")
    message: Mapped[str]
    link: Mapped[str] = mapped_column(default="")
    created_at: Mapped[datetime] = mapped_column(default=now)
    read_at: Mapped[datetime | None]


class Email(Base):
    """Outbox. Bodies are encrypted and cleared after sending because they can hold one-time links."""

    __tablename__ = "emails"
    id: Mapped[str] = pk()
    to: Mapped[str]
    subject: Mapped[str]
    content: Mapped[bytes | None] = mapped_column(LargeBinary)
    status: Mapped[str] = mapped_column(default="queued", index=True)  # queued | sent | failed
    attempts: Mapped[int] = mapped_column(default=0)
    next_attempt_at: Mapped[datetime] = mapped_column(default=now)
    created_at: Mapped[datetime] = mapped_column(default=now)


class AiSettings(Base):
    __tablename__ = "ai_settings"
    company_id: Mapped[str] = mapped_column(ForeignKey("companies.id"), primary_key=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    monthly_token_limit: Mapped[int] = mapped_column(default=1_000_000)
    blocked_columns: Mapped[list] = mapped_column(default=list)


class AiRequest(Base):
    __tablename__ = "ai_requests"
    id: Mapped[str] = pk()
    company_id: Mapped[str] = fk("companies.id")
    user_id: Mapped[str] = fk("users.id")
    project_id: Mapped[str | None] = fk("channels.id", nullable=True)
    feature: Mapped[str]
    model: Mapped[str]
    tokens_used: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(default=now)
