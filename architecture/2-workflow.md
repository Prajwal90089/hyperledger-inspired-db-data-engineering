# 2. Workflow

[Back to the overview](README.md)

## A project from start to finish

```mermaid
sequenceDiagram
    autonumber
    actor PA as Platform admin
    actor CA as Company admin
    actor M as Manager
    actor B as Bronze
    actor S as Silver
    actor G as Gold
    participant X as EnhanceX
    PA->>X: Add a company and its subscription
    X-->>CA: Invitation by email
    CA->>X: Invite managers and employees
    M->>X: Create a project with three teams
    X-->>B: Alert to everyone in the teams
    X-->>S: Alert
    X-->>G: Alert
    opt Files come from S3
        M->>X: Connect the bucket
    end
    B->>X: Import from S3 or upload
    X->>X: Encrypt while it arrives
    X-->>S: Key file for each person
    S->>X: Unlock, check and accept
    S->>X: Clean and save as Gold Layer
    X-->>G: Key file for each person
    G->>X: Unlock, check and accept
    G->>X: Choose columns and save the final dataset
    G->>X: Ask to export
    X-->>M: Approval needed
    M->>X: Approve with a signature
    X-->>G: Sent to S3, or ready to download
    M->>X: Complete the project
```

## What each layer does

**Bronze** brings in raw data, which is encrypted and handed to Silver.

```mermaid
flowchart LR
    U["Upload"] --> E["Encrypted<br/>raw dataset"]
    I["Import from S3"] --> E
    A["Scheduled import"] --> E
    E --> S["Silver gets<br/>key files"]
```

**Silver** cleans it. A result is saved as Business Ready, or as Gold Layer for the next team.

```mermaid
flowchart LR
    U["Unlock"] --> Q{"Good to<br/>work with?"}
    Q -->|No| B["Back to Bronze,<br/>with a reason"]
    Q -->|Yes| C["Filters, recipes<br/>or notebook"]
    C --> R{"Quality<br/>rules met?"}
    R -->|No| C
    R -->|Yes| BR["Business Ready:<br/>can be exported"]
    R -->|Yes| GL["Gold Layer:<br/>goes to Gold"]
```

**Gold** prepares the final dataset.

```mermaid
flowchart LR
    U["Unlock"] --> Q{"Good to<br/>work with?"}
    Q -->|No| B["Back to Silver,<br/>with a reason"]
    Q -->|Yes| C["Correlations and<br/>suggested columns"]
    C --> R{"Quality<br/>rules met?"}
    R -->|No| C
    R -->|Yes| F["Final dataset:<br/>can be exported"]
```

The manager sets the quality rules, which are optional. A result that breaks a rule cannot be saved.

## States of a handoff

```mermaid
stateDiagram-v2
    [*] --> Pending: Dataset handed to the next team
    Pending --> Accepted: Signed by the receiving team
    Pending --> Rejected: Signed, with a reason
    Accepted --> [*]: Results can now be saved
    Rejected --> [*]: The earlier team sends a new dataset
```

A decision is final. A corrected dataset is a new version with its own handoff.

## Scheduled import

```mermaid
flowchart TB
    T["Worker looks for schedules that are due"] --> A{"Project active and<br/>subscription valid?"}
    A -->|No| N["Try at the next time"]
    A -->|Yes| L["List CSV and Excel files<br/>in the S3 folder"]
    L -->|"AWS refuses"| W["Tell the manager and Bronze once"] --> N
    L --> K{"This version of the file<br/>seen before?"}
    K -->|Yes| SK["Skip"]
    K -->|No| I["Encrypt and hand to Silver"]
    I -->|"File cannot be used"| BAD["Note it and tell the manager and Bronze"]
    I --> OK["Mail key files to Silver"]
    OK --> R["The chosen recipe runs<br/>when Silver unlocks the file"]
```

Up to 20 files come in per run. The rest follow straight after.

## Export

```mermaid
stateDiagram-v2
    [*] --> Pending: The team that made the data asks
    Pending --> Rejected: Manager refuses
    Pending --> Approved: Manager signs
    Approved --> Completed: Written to S3, or downloaded within 24 hours
    Approved --> Failed: S3 export did not work
    Failed --> Approved: Manager tries again
    Completed --> [*]
    Rejected --> [*]
```

Only Business Ready and final datasets can be exported. An exported file is no longer encrypted by EnhanceX.
