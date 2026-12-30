# 3. Encryption and keys

[Back to the overview](README.md)

## Which key protects what

```mermaid
flowchart LR
    PASS["Employee's passphrase"] -->|"PBKDF2, AES-256-GCM"| PRIV["Private keys<br/>stored in the browser"]
    PRIV ---|pair| PUB["Public keys<br/>stored in the database"]
    PUB -->|"RSA-OAEP 3072"| KF["Key file<br/>locked to one person"]
    DK["Dataset key<br/>new for every dataset"] --> KF
    DK -->|AES-256-GCM| DATA["Encrypted dataset"]
    MK["Master key<br/>AWS KMS or a file"] -->|wraps| BK["Key backup in the vault"]
    DK --> BK
    DK -->|"SHA-256"| FP["Fingerprint<br/>in the history"]
```

## Data arrives and is handed over

```mermaid
sequenceDiagram
    autonumber
    actor B as Bronze employee
    participant A as API
    participant F as Encrypted storage
    participant V as Key vault
    participant D as Database
    participant W as Worker
    actor S as Silver employees
    B->>A: Upload, or choose a file in S3
    A->>A: Create a new random key
    loop Every 1 MB
        A->>F: Write an encrypted piece
    end
    Note over A,F: The original never touches the disk
    A->>V: Store the wrapped key backup
    A->>D: Save the dataset, handoff and history
    loop Every person in the Silver team
        A->>A: Lock the key with their public key
        A->>D: Put the email in the outbox, encrypted
    end
    W->>D: Take waiting emails
    W-->>S: Key file by email
```

People who have not created security keys yet get their key file as soon as they do.

## Opening a dataset

```mermaid
sequenceDiagram
    autonumber
    actor E as Employee
    participant B as Browser
    participant A as API
    participant F as Encrypted storage
    participant M as Memory
    E->>B: Choose the key file and enter the passphrase
    B->>B: Unlock the dataset key with the private key
    B->>A: Send the dataset key over HTTPS
    A->>A: Check team, recipient list and key fingerprint
    A->>F: Read the encrypted file
    A->>A: Decrypt and compare the file's hash
    A->>M: Keep the table for this session
    A-->>B: Open the workspace
    Note over A,M: Wiped on Lock, or after an hour without use
```

The server sees data while it is open. This is **not** end-to-end encryption.

## Lost or stolen key file

```mermaid
flowchart TB
    R["Employee reports a key file"] --> M{"Manager<br/>approves?"}
    M -->|No| X["Employee is told"]
    M -->|"Yes, lost"| L["Read the key backup"] --> L2["Mail the same key again,<br/>locked to that person"]
    M -->|"Yes, stolen"| S["Create a new key and<br/>encrypt the data again"] --> S2["Mail new key files<br/>to everyone who should have one"] --> S3["Delete the old file and<br/>old key backup"]
    T["Someone leaves a team"] --> S
```
