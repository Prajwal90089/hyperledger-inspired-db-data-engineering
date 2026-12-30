# 5. Database

[Back to the overview](README.md)

PostgreSQL holds details and history, never dataset rows. These diagrams show the important columns. Every column is in [README_DATABASE.md](../docs/README_DATABASE.md).

The names follow the original Hyperledger-inspired sketch:

| Table | Means |
|---|---|
| `channels` | Projects |
| `peers` | Teams, one for each layer |
| `peer_data` | Datasets |

## Companies, projects and teams

```mermaid
erDiagram
    companies ||--o{ subscriptions : has
    companies ||--o{ users : employs
    companies ||--o{ channels : owns
    users ||--o{ channels : manages
    channels ||--|{ peers : "has three"
    peers ||--o{ peer_members : has
    users ||--o{ peer_members : "is one of"
    users ||--o{ alerts : receives
    companies {
        string id PK
        string name
    }
    subscriptions {
        string id PK
        string company_id FK
        datetime start_date
        int allotted_days
    }
    users {
        string id PK
        string company_id FK
        string role
        string password_hash
        string encryption_public_key
        string signing_public_key
    }
    channels {
        string id PK
        string company_id FK
        string manager_id FK
        string status
        string contract_address
        json quality_rules
    }
    peers {
        string id PK
        string project_id FK
        int layer
    }
    peer_members {
        string team_id PK,FK
        string user_id PK,FK
        string project_id FK
    }
    alerts {
        string id PK
        string user_id FK
        string message
    }
```

## Datasets, keys and history

```mermaid
erDiagram
    channels ||--o{ peer_data : contains
    peers ||--o{ peer_data : makes
    peer_data |o--o{ peer_data : "is made from"
    peer_data ||--o| handoffs : "is handed over by"
    peer_data ||--|{ key_records : "is locked by"
    key_records ||--o{ key_recipients : "is sent to"
    users ||--o{ key_recipients : "is one of"
    peer_data ||--o{ key_recovery_requests : "may need"
    peer_data ||--o{ exports : "leaves by"
    peer_data |o--o{ work_sessions : "is opened in"
    channels ||--|{ ledger_blocks : "is recorded in"
    peer_data {
        string id PK
        string project_id FK
        string parent_id FK
        string category
        string data_sha256
        string storage_path
        string version_status
    }
    handoffs {
        string id PK
        string dataset_id FK
        string from_team FK
        string to_team FK
        string status
        string signature
    }
    key_records {
        string id PK
        string dataset_id FK
        string fingerprint
        string vault_ref
        string status
    }
    key_recipients {
        string key_id PK,FK
        string user_id PK,FK
        datetime sent_at
    }
    exports {
        string id PK
        string dataset_id FK
        string destination
        string status
        string signature
    }
    ledger_blocks {
        string id PK
        string project_id FK
        int index
        string event
        string previous_hash
        string block_hash
        string tx_hash
    }
```

## S3, recipes and notebooks

```mermaid
erDiagram
    channels ||--o{ s3_connections : connects
    channels ||--o{ import_schedules : has
    channels ||--o{ recipes : keeps
    channels ||--o{ notebooks : keeps
    s3_connections ||--o{ import_schedules : "is watched by"
    s3_connections ||--o{ imported_files : "brought in"
    s3_connections |o--o{ exports : "receives"
    import_schedules |o--o{ imported_files : found
    recipes |o--o{ import_schedules : "is used by"
    imported_files |o--o| peer_data : becomes
    s3_connections {
        string id PK
        string bucket
        string prefix
        string role_arn
        datetime removed_at
    }
    import_schedules {
        string id PK
        string connection_id FK
        string recipe_id FK
        int every_minutes
        datetime next_run_at
    }
    imported_files {
        string id PK
        string connection_id FK
        string dataset_id FK
        string key
        string etag
        string status
    }
    recipes {
        string id PK
        int layer
        json steps
    }
    notebooks {
        string id PK
        string owner_id FK
        bytes content
    }
```

Not drawn: `login_sessions`, `login_attempts`, `one_time_tokens`, `emails`, `ai_settings` and `ai_requests`.
