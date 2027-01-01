# Security

> No independent security review has been done yet. Have one before storing real customer data.

## How a dataset is protected

1. **Arrival.** A file is encrypted with AES-256-GCM while it uploads. The original is never written to disk. Every dataset has its own random key.
2. **Delivery.** The key is locked separately for each person in the next team, using their public key (RSA-OAEP, 3072 bits). The mailed key file is useless to anyone else.
3. **Opening.** The browser opens the key file with the person's private key, which never leaves their device. The server checks the person's team, the key's fingerprint, the file's integrity, and that the dataset's record matches the ledger and the blockchain.
4. **Working.** The unlocked copy lives in memory (`/dev/shm`) and is wiped on Lock, or after an hour without use.
5. **Backup.** A copy of every key is kept in the vault, wrapped by a master key in KMS or a protected file.
6. **Record.** Every step is added to a chain of hashes and copied to Besu. Only event types and salted hashes go on the blockchain.

## What this protects against

| Threat | Protection |
|---|---|
| Stolen disk or database copy | Only encrypted data, wrapped keys and Argon2id password hashes |
| Intercepted email | Key files are locked to one person |
| Someone in the wrong team | Checked on every request, even with a valid key |
| Another company | Every request is limited to the user's company, with tests |
| Changed history or files | Found by comparing the database, files and blockchain |
| A replaced key put back with its old file | Refused when unlocking or exporting. While Besu is down, only the database's copy of the ledger is compared |
| Denying an approval | Handoffs and exports are signed with the person's own key |
| Harmful notebook code | Containers with no network, no privileges, a read-only system, and limits on memory, CPU and time |
| Forged requests and stolen cookies | Strict cookies, a required header, a content policy |
| Password guessing | Rate limits, sign-in codes for admins and managers |

## What it does not protect against

- **The server itself.** While a dataset is open, it is unlocked in the server's memory. The server also holds the key backups. This is not end-to-end encryption: whoever controls the running server can read data.
- **A changed web page.** A server under an attacker's control could send a page that steals passphrases.
- **Container escape.** Containers share the server's kernel. Use gVisor to reduce this risk.
- **People with access.** An employee can copy what they see on screen.
- **Malware in uploads.** Files are not scanned. They are only read as tables, never run.

Employees sign in with a password only. Sign-in codes are required for admins and managers.

## Handling secrets

Never put passwords, keys or `.env` files in this public repository. See [README_CONFIGURATION.md](install/README_CONFIGURATION.md) for where each secret belongs.
