# 1. System

[Back to the overview](README.md)

## Parts and connections

```mermaid
flowchart TB
    U["Browser<br/>React web app<br/>private keys stay here"]
    subgraph SRV["App server"]
        CAD["Caddy<br/>HTTPS"]
        API["Web app and API<br/>FastAPI, pandas"]
        W["Worker<br/>mail, blockchain, scheduled imports"]
        NB["Notebook containers<br/>one for each open dataset, no network"]
        MEM[("Unlocked data<br/>in memory only")]
        ENC[("Encrypted datasets")]
        V[("Key vault<br/>wrapped key backups")]
    end
    PG[("PostgreSQL 16")]
    BESU[("Hyperledger Besu<br/>4 nodes")]
    KMS["Master key<br/>AWS KMS or a file"]
    S3[("Customer's AWS S3")]
    MAIL["Mail server"]
    AI["Claude API<br/>optional"]

    U -->|HTTPS| CAD --> API
    API --> MEM
    API --> NB
    MEM -.->|read-only copy| NB
    API --> ENC
    API --> V
    API --> PG
    API -->|"import and export"| S3
    API -->|"column statistics only"| AI
    API -->|"reads, to check history"| BESU
    API --> KMS
    W --> PG
    W --> ENC
    W --> V
    W --> KMS
    W -->|"scheduled imports"| S3
    W -->|"writes entries"| BESU
    W -->|"alerts and key files"| MAIL
```

| Part | Job | Code |
|---|---|---|
| Web app | Screens, charts, and all work with private keys | `frontend/src` |
| API | Checks access, encrypts, runs filters, serves the web app | `backend/enhancex/main.py`, `api/` |
| Worker | Sends mail, copies the ledger to Besu, runs scheduled imports | `worker.py`, `imports.py` |
| Notebook container | Runs employees' Python away from the server | `kernel.py`, `infra/notebook` |
| PostgreSQL | Accounts, projects, history and queues. Never dataset rows | `db.py` |
| Besu | Independent proof of the history | `chain.py`, `blockchain/contracts` |

The backend files are in `backend/enhancex`. Without a domain, a test server has no Caddy and is reached through an SSH tunnel.

## Inside the backend

```mermaid
flowchart TB
    subgraph E["API: one file for each area"]
        direction LR
        ACC[account] ~~~ ADM[admin] ~~~ PRO[projects] ~~~ DAT[datasets] ~~~ IMP[imports] ~~~ WRK[work] ~~~ PRA[practice]
    end
    subgraph R["Rules"]
        direction LR
        AUTH["auth<br/>who may do what"]
        SVC["service<br/>save, send keys, export"]
        QUA["quality<br/>rules for results"]
        LED["ledger<br/>chain of hashes"]
    end
    subgraph D["Working with data"]
        direction LR
        WS["workspace<br/>unlocked sessions"]
        FIL["filters<br/>features, data"]
        KER["kernel<br/>notebooks"]
        AIM["ai<br/>assistant"]
    end
    subgraph F["Foundations"]
        direction LR
        CRY["crypto<br/>AES, RSA, signatures"]
        VAU["vault<br/>key backups"]
        MAI["mail<br/>alerts and outbox"]
        CHA["chain<br/>Besu"]
        DB["db<br/>tables"]
    end
    E --> R
    E --> D
    R --> F
    D --> F
```
