"""Background worker: mirrors ledger blocks to Besu, sends queued email and runs scheduled imports. Run exactly one chain writer."""
import threading
import time

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from . import imports
from .chain import Chain
from .config import settings
from .db import LedgerBlock, Project, SessionLocal
from .mail import send_queued


def mirror_ledger(db: Session, chain: Chain, limit: int = 100) -> int:
    """Sends blocks in order. Safe to repeat: the contract only accepts the next index."""
    pending = db.scalars(select(LedgerBlock).where(LedgerBlock.tx_hash.is_(None)).order_by(LedgerBlock.occurred_at, LedgerBlock.index).limit(limit)).all()
    projects = {pid: db.get(Project, pid) for pid in {b.project_id for b in pending}}
    for p in projects.values():
        p.contract_address = p.contract_address or chain.project_address(p.id)
    first = [b for b in pending if b.index == 0 and not projects[b.project_id].contract_address]
    done = send(db, chain, first, [chain.create_call(b.project_id, b.data_hash, b.occurred_at) for b in first], 2_500_000)
    for b in first:
        projects[b.project_id].contract_address = chain.project_address(b.project_id)
    db.commit()

    rest, calls = [], []
    for pid, p in projects.items():
        if not p.contract_address:
            continue
        height = chain.height(p.contract_address)
        for b in sorted((b for b in pending if b.project_id == pid and b.tx_hash is None), key=lambda b: b.index):
            if b.index < height:  # mined earlier, but we stopped before saving that
                b.tx_hash = "recovered"
                done += 1
            elif b.index == height:
                rest.append(b)
                calls.append(chain.block_call(p.contract_address, b.index, b.event, b.data_hash, b.occurred_at))
                height += 1
    return done + send(db, chain, rest, calls, 250_000)


def send(db: Session, chain: Chain, blocks: list[LedgerBlock], calls: list, gas: int) -> int:
    done = 0
    for block, tx in zip(blocks, chain.submit(calls, gas) if calls else [], strict=True):
        if chain.confirm(tx):  # otherwise it stays pending and is tried again
            block.tx_hash = tx
            done += 1
    db.commit()
    return done


def run_once() -> int:
    with SessionLocal() as db:
        work = send_queued(db)
        if settings().chain_enabled:
            # A database lock keeps a second worker from racing for the same transaction nonce.
            with db.bind.connect() as lock:
                if lock.scalar(text("select pg_try_advisory_lock(7261)")):
                    try:
                        work += mirror_ledger(db, Chain())
                    finally:
                        lock.execute(text("select pg_advisory_unlock(7261)"))
        return work


def importer():
    """Runs beside the main loop, so a large download does not hold up mail or the blockchain."""
    while True:
        try:
            with SessionLocal() as db:
                imports.run_due(db)
        except Exception as e:  # noqa: BLE001 - keep running through outages
            print(f"imports: {type(e).__name__}")
        time.sleep(5)


def main():
    print("EnhanceX worker started")
    threading.Thread(target=importer, daemon=True).start()
    while True:
        try:
            busy = run_once()
        except Exception as e:  # noqa: BLE001 - keep running through outages
            print(f"worker: {type(e).__name__}: {e}")
            busy = 0
        time.sleep(0.2 if busy else 2)


if __name__ == "__main__":
    main()
