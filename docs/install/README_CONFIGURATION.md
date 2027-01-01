# Settings

Settings are environment variables, or lines in `backend/.env` for development. In production, use `/etc/enhancex/enhancex.env` with permission 600. Start from [.env.example](../../.env.example).

**Secret** settings must never be committed, mailed or pasted into a chat.

## App

| Setting | Default | Meaning |
|---|---|---|
| `EX_DATABASE_URL` | Development database | Postgres address. **Secret** |
| `EX_PUBLIC_URL` | `http://localhost:8000` | Address used in email links |
| `EX_COOKIE_SECURE` | `true` | Set to `false` only for `http://localhost` |
| `EX_FRONTEND_DIR` | `frontend/dist` | Built web app |
| `EX_DATA_DIR` | `var/data` | Encrypted datasets |
| `EX_VAULT_DIR` | `var/vault` | Wrapped key backups. Keep on separate storage |
| `EX_WORKSPACE_DIR` | `/dev/shm/enhancex` | Unlocked working copies. Must be in memory, not on a disk |
| `EX_MAX_UPLOAD_MB` | `2048` | Largest upload or import |
| `EX_SESSION_IDLE_MINUTES` | `60` | Unlocked datasets close after this long without use |

## Keys and AWS

| Setting | Default | Meaning |
|---|---|---|
| `EX_VAULT_BACKEND` | `local` | `kms` for production, `local` for a key file |
| `EX_KMS_KEY_ID` | | KMS key that wraps the backups |
| `EX_MASTER_KEY_FILE` | `var/master.key` | Used with `local`. **Secret** |
| `EX_AWS_REGION` | `us-east-1` | Region of KMS and STS |
| `EX_S3_ENDPOINT_URL` | | For S3-compatible storage |
| `EX_S3_ALLOW_PLATFORM_CREDENTIALS` | `false` | Lets projects use the server's own AWS access. Keep off in production |

AWS credentials come from the server's IAM role. The role needs `sts:AssumeRole` for customer roles, and `kms:Encrypt` and `kms:Decrypt` on the one key. Customer roles need `s3:ListBucket`, `s3:GetObject` and `s3:PutObject`, and must require the external ID shown on the S3 tab.

## Blockchain

| Setting | Default | Meaning |
|---|---|---|
| `EX_CHAIN_ENABLED` | `true` | When off, the ledger stays in the database only |
| `EX_CHAIN_RPC_URLS` | Ports 8545 and 8546 | Comma-separated. The next one is used if one fails |
| `EX_CHAIN_WRITER_KEY_FILE` | `var/chain-writer.key` | Signs blockchain entries. **Secret** |
| `EX_CHAIN_FACTORY_ADDRESS` | | Printed by `enhancex-admin deploy-factory` |
| `EX_RESTORED_PROJECTS` | | Project IDs, comma-separated. Only after restoring an old backup, see [Backup and restore](../ops/README_BACKUP_RESTORE.md) |

## Mail

| Setting | Default | Meaning |
|---|---|---|
| `EX_MAIL_BACKEND` | `file` | `smtp` to send, `file` to save in a folder |
| `EX_MAIL_FROM` | `EnhanceX <no-reply@localhost>` | Sender |
| `EX_MAIL_DIR` | `var/mail` | Used with `file` |
| `EX_SMTP_HOST`, `EX_SMTP_PORT` | Port `587` | The server must support STARTTLS with a valid certificate |
| `EX_SMTP_USER`, `EX_SMTP_PASSWORD` | | **Secret** |

## Notebooks

| Setting | Default | Meaning |
|---|---|---|
| `EX_NOTEBOOK_ENABLED` | `true` | |
| `EX_NOTEBOOK_IMAGE` | `enhancex-notebook:latest` | Built from `infra/notebook` |
| `EX_NOTEBOOK_RUNTIME` | | `runsc` to use gVisor |
| `EX_NOTEBOOK_MEMORY`, `EX_NOTEBOOK_CPUS` | `2g`, `1` | Limit for each notebook |
| `EX_NOTEBOOK_CELL_TIMEOUT` | `120` | Seconds before a cell is stopped |
| `EX_NOTEBOOK_MAX_SESSIONS` | `20` | Notebooks open at the same time |

## Claude

| Setting | Default | Meaning |
|---|---|---|
| `EX_ANTHROPIC_API_KEY` | | Without it, the assistant is unavailable. **Secret** |
| `EX_AI_MODEL` | See `config.py` | See [README_AI.md](../README_AI.md) |

Check your settings with `enhancex-admin check`.
