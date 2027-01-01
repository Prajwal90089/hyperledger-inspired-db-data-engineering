"""All settings come from EX_* environment variables. See docs/install/README_CONFIGURATION.md."""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="EX_", env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://enhancex:dev@127.0.0.1:5433/enhancex"
    public_url: str = "http://localhost:8000"
    cookie_secure: bool = True
    frontend_dir: Path = Path(__file__).resolve().parents[2] / "frontend" / "dist"

    data_dir: Path = Path("var/data")  # encrypted datasets
    vault_dir: Path = Path("var/vault")  # wrapped key backups; keep on separate storage
    workspace_dir: Path = Path("/dev/shm/enhancex")  # decrypted session data; must be memory-backed
    max_upload_mb: int = 2048
    session_idle_minutes: int = 60

    vault_backend: str = "local"  # local | kms
    master_key_file: Path = Path("var/master.key")
    kms_key_id: str = ""
    aws_region: str = "us-east-1"
    s3_endpoint_url: str = ""  # for S3-compatible storage in development
    s3_allow_platform_credentials: bool = False

    chain_enabled: bool = True
    chain_rpc_urls: str = "http://127.0.0.1:8545,http://127.0.0.1:8546"
    chain_writer_key_file: Path = Path("var/chain-writer.key")
    chain_factory_address: str = ""
    restored_projects: str = ""  # project IDs restored from an old backup, so their history is behind the blockchain

    mail_backend: str = "file"  # file | smtp
    mail_from: str = "EnhanceX <no-reply@localhost>"
    mail_dir: Path = Path("var/mail")
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""

    notebook_enabled: bool = True
    notebook_image: str = "enhancex-notebook:latest"
    notebook_runtime: str = ""  # e.g. "runsc" for gVisor
    notebook_memory: str = "2g"
    notebook_cpus: str = "1"
    notebook_cell_timeout: int = 120
    notebook_max_sessions: int = 20

    anthropic_api_key: str = ""
    ai_model: str = "claude-opus-5-6"


@lru_cache
def settings() -> Settings:
    return Settings()
