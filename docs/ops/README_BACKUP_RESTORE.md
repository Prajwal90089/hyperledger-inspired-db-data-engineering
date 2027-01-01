# Backup and restore

## What to back up

| What | Where | Without it |
|---|---|---|
| Database | Postgres | Accounts, projects and history are lost |
| Encrypted datasets | `EX_DATA_DIR` | The data is lost |
| Wrapped keys | `EX_VAULT_DIR` | Datasets open only with key files people still have |
| Master key | KMS, or `EX_MASTER_KEY_FILE` | **No key backup can ever be opened** |
| Blockchain | See the Besu guide | The independent proof is lost |
| Chain writer key | `EX_CHAIN_WRITER_KEY_FILE` | Existing projects cannot be written to |

Keep the master key and the writer key **apart** from the other backups. Someone holding everything together can read all data.

## Back up

```bash
PG_DUMP="pg_dump -Fc postgresql://USER@HOST/enhancex" DATA_DIR=/srv/enhancex/data VAULT_DIR=/srv/enhancex/vault infra/backup.sh /backups
```

Run it daily and copy the result to another location. Put the database password in `~/.pgpass`, not in the command.

## Restore

Into an empty database and empty folders:

```bash
PG_RESTORE="pg_restore -d postgresql://USER@HOST/enhancex" DATA_DIR=/srv/enhancex/data VAULT_DIR=/srv/enhancex/vault infra/restore.sh /backups/enhancex-DATE
```

Then start the app and run **Check now** on a project's Blockchain tab. If the backup is older than the blockchain, the check reports blocks missing from the database. That is correct: those steps happened after the backup.

Datasets of such a project stay locked, because an old backup looks the same as someone undoing a key replacement. If **you** did the restore, add the project's ID (it is in the address of its page) to `EX_RESTORED_PROJECTS` and restart. From then on, unlocking compares that project with the database's copy of the ledger only. Keys replaced after the backup are valid again, so replace them once more.

## Tested

A full backup was restored into a new database and new folders. All 4 datasets were decrypted with the restored keys, and the ledger was intact. Repeat this test every three months. Restoring the Besu nodes and a KMS key has not been tested.
