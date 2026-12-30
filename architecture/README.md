# EnhanceX architecture

How EnhanceX is built and how data moves through it. GitHub draws the diagrams on these pages. Each one was made from the code, not from the original plan.

| Page | Diagrams |
|---|---|
| [1. System](1-system.md) | Parts and connections, inside the backend |
| [2. Workflow](2-workflow.md) | Project from start to finish, the three layers, handoff states, scheduled imports, exports |
| [3. Encryption and keys](3-encryption-and-keys.md) | Who holds which key, encrypting, unlocking, lost and stolen keys |
| [4. Blockchain](4-blockchain.md) | Contracts, writing a block, checking the history |
| [5. Database](5-database.md) | Tables and how they connect |
| [6. Access and security](6-access-and-security.md) | Roles, signing in, checks on every request, notebook isolation, AI |
| [7. Deployment](7-deployment.md) | Test server, production, releasing an update |

## The whole system in one picture

```mermaid
flowchart TB
    S3[("Customer's AWS S3")] -->|"CSV, Excel"| B["Bronze team<br/>brings in raw data"]
    PC["Upload from a computer"] --> B
    B -->|"encrypted data and key files"| S["Silver team<br/>cleans it"]
    S -->|"encrypted data and key files"| G["Gold team<br/>chooses columns"]
    S -->|"Business Ready data"| A{"Manager<br/>approves"}
    G -->|"Final data"| A
    A --> OUT["S3 or download"]
    B & S & G & A -.->|"hash of every step"| C[("Hyperledger Besu")]
    classDef bronze fill:#b8703a,stroke:#8a5128,color:#fff
    classDef silver fill:#5f6d83,stroke:#465266,color:#fff
    classDef gold fill:#d9a52b,stroke:#a67c17,color:#17233b
    class B bronze
    class S silver
    class G gold
```

## Ideas behind the design

- **Stored data is always encrypted.** Each dataset has its own key. It is unlocked only in memory, when a person in the right team opens it with their key file.
- **Three teams, three layers.** One person can be in only one team of a project, and each team opens only what was handed to it or what it saved itself.
- **The database comes first, the blockchain second.** Work never waits for Besu. A worker copies each entry afterwards, in order.
- **Few parts.** One web app, one worker and one database. Queues are database tables, so nothing is lost in a restart.

## Keeping this up to date

The diagrams are text in a format called Mermaid. When you change how a part works, change its page in the same commit. More detail is in the [API](../docs/api/README_API.md), [database](../docs/README_DATABASE.md) and [security](../docs/README_SECURITY.md) documents.
