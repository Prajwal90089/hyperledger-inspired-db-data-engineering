# API: blockchain

| Request | Who | Result |
|---|---|---|
| `GET /projects/{id}/ledger` | Project members | Every event, with its block hash and transaction |
| `POST /projects/{id}/ledger/verify` | Project members | `ok`, `problems`, `blocks`, `on_chain`, `waiting`, `files`, `contract_address` |

Verifying recalculates every hash, compares it with the project's contract on Besu, and hashes every stored file.

## How blocks are made

- `data_hash` = keccak256 of a random salt and the event details. Only this hash goes on the blockchain.
- `block_hash` = keccak256 of index, previous hash, event type, data hash and time. The contract calculates the same value itself.
- The contract accepts only the next index, so a repeated transaction cannot add an entry twice.

Events are saved in the same database transaction as the action they describe. The worker then copies them to Besu, usually within seconds, and catches up after an outage.
