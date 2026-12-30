# 4. Blockchain

[Back to the overview](README.md)

Each project has its own chain of entries. It is kept in the database and copied to a private Hyperledger Besu network of four QBFT validators.

## Contracts

```mermaid
classDiagram
    class ProjectChainFactory {
        +address writer
        +mapping chainOf
        +uint256 total
        +createProjectChain(projectRef, dataHash, occurredAt)
    }
    class ProjectChain {
        +address writer
        +bytes32 projectRef
        -Block[] blocks
        +addBlock(index, eventType, dataHash, occurredAt)
        +height()
        +getBlock(index)
        +getBlocks(from, count)
    }
    class Block {
        +bytes32 previousHash
        +bytes32 eventType
        +bytes32 dataHash
        +uint64 occurredAt
        +bytes32 blockHash
    }
    ProjectChainFactory "1" --> "many" ProjectChain : creates one per project
    ProjectChain "1" *-- "many" Block : keeps in order
```

The factory is deployed once. Only the worker's account can add entries, and nothing can be changed or removed.

## Recording a step

```mermaid
sequenceDiagram
    autonumber
    actor P as Person
    participant A as API
    participant D as Database
    participant W as Worker
    participant B as Besu
    P->>A: Do something, such as accept a dataset
    A->>D: Save the change and a new ledger entry together
    A-->>P: Done, without waiting for Besu
    loop Every few seconds
        W->>D: Find entries not on the chain yet
        W->>B: Send them in order
        B-->>W: Mined
        W->>D: Save the transaction number
    end
    Note over W,B: If Besu is down, entries wait and are sent later
```

## How entries are linked

```mermaid
flowchart LR
    B0["Entry 0<br/>GENESIS"] --> B1["Entry 1<br/>TEAM_ASSIGNED"] --> B2["Entry 2<br/>TEAM_ASSIGNED"] --> B3["Entry 3<br/>TEAM_ASSIGNED"] --> B4["Entry 4<br/>DATASET_SAVED"] --> B5["Entry 5<br/>KEY_ISSUED"]
```

Each entry holds the hash of the one before it, so changing an old entry breaks every later link.

| Stays in the database | Goes on the blockchain |
|---|---|
| Details of the step, as IDs and hashes, and a random salt | Event type, time, salted hash of the details, links |

Data, keys, names and email addresses are never put on the blockchain.

| Area | Events |
|---|---|
| Project and teams | `GENESIS`, `TEAM_ASSIGNED`, `TEAM_CHANGED`, `QUALITY_RULES_SET`, `IMPORT_SCHEDULE_CHANGED`, `PROJECT_COMPLETED` |
| Data | `DATASET_SAVED`, `AUTO_IMPORTED`, `HANDED_OVER`, `HANDOFF_ACCEPTED`, `HANDOFF_REJECTED` |
| Keys | `KEY_ISSUED`, `KEY_USED`, `KEY_REISSUED`, `KEY_ROTATED`, `RECOVERY_REQUESTED`, `RECOVERY_APPROVED`, `RECOVERY_REJECTED` |
| Export | `EXPORT_REQUESTED`, `EXPORT_APPROVED`, `EXPORT_REJECTED`, `EXPORTED` |

## Check now

```mermaid
flowchart TB
    C["Someone clicks Check now"] --> A["Recalculate every link<br/>in the database"]
    C --> B["Compare each entry<br/>with Besu"]
    C --> F["Hash every encrypted file and<br/>compare it with the history"]
    A & B & F --> R{"Any difference?"}
    R -->|No| OK["History is intact"]
    R -->|Yes| BAD["Shows what was changed or is missing"]
```
