"""Project ledger: appended in the database first, then mirrored to Besu by the worker."""
import json
import os
import time

from eth_abi import encode
from eth_utils import keccak
from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import LedgerBlock, Project

ZERO = "0x" + "00" * 32


def data_hash(payload: dict, salt: str) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return "0x" + keccak(bytes.fromhex(salt) + canonical.encode()).hex()


def block_hash(index: int, previous: str, event: str, data: str, occurred_at: int) -> str:
    """Must match ProjectChain._append."""
    raw = encode(
        ["uint256", "bytes32", "bytes32", "bytes32", "uint64"],
        [index, bytes.fromhex(previous[2:]), event.encode().ljust(32, b"\0"), bytes.fromhex(data[2:]), occurred_at],
    )
    return "0x" + keccak(raw).hex()


def append(db: Session, project_id: str, event: str, payload: dict, actor_id: str | None = None) -> LedgerBlock:
    """Payloads hold IDs and hashes only, never names, emails, keys or data."""
    db.execute(select(Project.id).where(Project.id == project_id).with_for_update())  # one writer per project
    last = db.scalar(select(LedgerBlock).where(LedgerBlock.project_id == project_id).order_by(LedgerBlock.index.desc()).limit(1))
    index, previous = (last.index + 1, last.block_hash) if last else (0, ZERO)
    payload = {**payload, "actor": actor_id}
    salt, at = os.urandom(32).hex(), int(time.time())
    dh = data_hash(payload, salt)
    block = LedgerBlock(
        project_id=project_id, index=index, event=event, payload=payload, salt=salt, data_hash=dh, previous_hash=previous,
        block_hash=block_hash(index, previous, event, dh, at), actor_id=actor_id, occurred_at=at,
    )
    db.add(block)
    db.flush()
    return block


def verify_local(blocks: list[LedgerBlock]) -> list[str]:
    problems, previous = [], ZERO
    for i, b in enumerate(blocks):
        if b.index != i:
            problems.append(f"Block {i} is missing")
            break
        if b.data_hash != data_hash(b.payload, b.salt):
            problems.append(f"Block {i}: the recorded details were changed")
        if b.previous_hash != previous or b.block_hash != block_hash(b.index, b.previous_hash, b.event, b.data_hash, b.occurred_at):
            problems.append(f"Block {i}: the link to the previous block is broken")
        previous = b.block_hash
    return problems


def recorded(blocks: list[LedgerBlock]) -> dict[str, dict]:
    """What the ledger says about each dataset now: file hashes, key fingerprint, and the keys that were replaced."""
    out: dict[str, dict] = {}
    for b in blocks:
        if b.event in ("DATASET_SAVED", "KEY_ROTATED"):
            r = out.setdefault(b.payload["dataset"], {"retired": set()})
            r.update(b.payload)
            r["retired"].add(b.payload.get("old_fingerprint"))
        elif b.event == "KEY_ISSUED":  # only the first one: later ones pass on a key, they never choose it
            out.setdefault(b.payload["dataset"], {"retired": set()}).setdefault("key_fingerprint", b.payload["key_fingerprint"])
    return out
