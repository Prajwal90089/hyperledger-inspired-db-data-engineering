"""Key backups. Only sealed keys are written, to storage kept apart from the datasets."""
import os
import uuid
from functools import lru_cache
from pathlib import Path

import boto3

from . import crypto
from .config import settings


class LocalMaster:
    """Master key in a file. For development, or servers without AWS."""

    def __init__(self, path: Path):
        if not path.exists():
            raise RuntimeError(f"Master key {path} is missing. Run: enhancex-admin init-keys")
        self.key = bytes.fromhex(path.read_text().strip())

    def seal(self, data: bytes, context: str) -> bytes:
        return crypto.seal(self.key, data, context)

    def unseal(self, blob: bytes, context: str) -> bytes:
        return crypto.unseal(self.key, blob, context)


class KmsMaster:
    """AWS KMS wraps a fresh data key for each value, so the master key never leaves KMS."""

    def __init__(self, key_id: str, region: str):
        self.key_id, self.kms = key_id, boto3.client("kms", region_name=region)

    def seal(self, data: bytes, context: str) -> bytes:
        dk = self.kms.generate_data_key(KeyId=self.key_id, KeySpec="AES_256", EncryptionContext={"enhancex": context})
        wrapped = dk["CiphertextBlob"]
        return len(wrapped).to_bytes(2, "big") + wrapped + crypto.seal(dk["Plaintext"], data, context)

    def unseal(self, blob: bytes, context: str) -> bytes:
        n = int.from_bytes(blob[:2], "big")
        dk = self.kms.decrypt(KeyId=self.key_id, CiphertextBlob=blob[2 : 2 + n], EncryptionContext={"enhancex": context})
        return crypto.unseal(dk["Plaintext"], blob[2 + n :], context)


@lru_cache
def master():
    s = settings()
    return KmsMaster(s.kms_key_id, s.aws_region) if s.vault_backend == "kms" else LocalMaster(s.master_key_file)


def store_key(dataset_id: str, key: bytes) -> str:
    ref = str(uuid.uuid4())
    path = settings().vault_dir / ref
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(master().seal(key, "dataset:" + dataset_id))
        f.flush()
        os.fsync(f.fileno())
    return ref


def load_key(dataset_id: str, ref: str) -> bytes:
    return master().unseal((settings().vault_dir / ref).read_bytes(), "dataset:" + dataset_id)
