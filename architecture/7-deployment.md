# 7. Deployment

[Back to the overview](README.md)

## Test server: everything on one machine

This is what `infra/test-server.sh` installs, for example in a Multipass machine on a Mac. Use made-up data only.

```mermaid
flowchart TB
    U["Browser"] -->|"SSH tunnel to port 8000"| APP
    U -.->|"HTTPS, if there is a domain"| C["Caddy"] -.-> APP
    subgraph VM["One Ubuntu server"]
        C
        subgraph SD["System services"]
            APP["enhancex<br/>port 8000, local only"]
            W["enhancex-worker"]
        end
        subgraph DK["Docker"]
            PG[("PostgreSQL")]
            B[("Besu, 4 nodes")]
            N["Notebook containers"]
        end
        FS[("/srv/enhancex<br/>data, vault, keys, mail")]
        BAK[("/var/backups/enhancex")]
    end
    APP --> N & PG & B & FS
    W --> PG & B & FS
    FS -.->|"data and vault"| BAK
    PG -.->|"database"| BAK
```

The backup leaves out the master key. Without that key, its datasets can only be opened with key files people still have, so keep a copy somewhere else.

## Production: planned

These steps are written down but have not been tried on a production server yet. See [README_DEPLOYMENT.md](../docs/ops/README_DEPLOYMENT.md).

```mermaid
flowchart TB
    U["Browsers"] -->|HTTPS| LB["Caddy or load balancer<br/>keeps each person on one server"]
    LB --> A1["App server 1"]
    LB --> A2["App server 2"]
    A1 & A2 --> PG[("PostgreSQL<br/>with a standby")]
    A1 & A2 --> FS[("Shared storage<br/>encrypted data and vault")]
    A1 & A2 --> KMS["AWS KMS"]
    W["Worker<br/>one writes to Besu at a time"] --> PG & FS & KMS
    A1 & A2 & W --> B[("Besu<br/>4 nodes on 4 machines")]
```

Start with one app server. Open datasets live in its memory, so more servers need sticky sessions.

## From a code change to a running server

```mermaid
flowchart LR
    C["Push to GitHub"] --> T["Code, database and<br/>backend tests, browser journey"]
    C --> S["Install and update<br/>a fresh test server"]
    C --> A["Check libraries for<br/>known weaknesses"]
    T & S & A --> G{"All passed?"}
    G -->|No| F["Fix it"] --> C
    G -->|Yes| U["Run update on the server"]
    U --> B["Back up"] --> I["Install, change tables,<br/>restart"]
```

Updating is started by hand. Restarting ends open datasets, so save work first.
