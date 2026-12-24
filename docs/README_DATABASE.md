# Database

PostgreSQL 16. The tables are defined in `backend/enhancex/db.py`. P marks the primary key and F a link to another table.

The design follows the owner's sketch: a company has **channels** (projects), each channel has three **peers** (teams), and each peer has **peer data** (datasets).

| Table | Columns |
|---|---|
| companies | id P, name, created_at |
| emails | id P, to, subject, content, status, attempts, next_attempt_at, created_at |
| login_attempts | id P, key, at |
| ai_settings | company_id P F, enabled, monthly_token_limit, blocked_columns |
| subscriptions | id P, company_id F, type, start_date, allotted_days |
| users | id P, company_id F, name, email, role, password_hash, must_change_password, temp_password_expires_at, totp_secret, totp_enabled, totp_last_step, encryption_public_key, signing_public_key, active, created_at |
| alerts | id P, user_id F, message, link, created_at, read_at |
| channels | id P, company_id F, manager_id F, name, purpose, status, contract_address, quality_rules, created_at |
| login_sessions | token_hash P, user_id F, mfa_ok, expires_at |
| one_time_tokens | token_hash P, user_id F, purpose, expires_at, used_at |
| ai_requests | id P, company_id F, user_id F, project_id F, feature, model, tokens_used, created_at |
| ledger_blocks | id P, project_id F, index, event, payload, salt, data_hash, previous_hash, block_hash, actor_id F, occurred_at, tx_hash |
| notebooks | id P, project_id F, owner_id F, name, content, updated_at |
| peers | id P, project_id F, layer, name, created_at |
| recipes | id P, project_id F, created_by F, name, layer, steps, created_at |
| import_schedules | id P, project_id F, connection_id F, created_by F, recipe_id F, name, folder, name_contains, every_minutes, active, error, last_run_at, next_run_at, created_at |
| imported_files | id P, connection_id F, schedule_id F, dataset_id F, recipe_id F, key, etag, status, error, at |
| s3_connections | id P, project_id F, name, bucket, prefix, region, role_arn, removed_at |
| peer_data | id P, project_id F, team_id F, created_by F, parent_id F, layer, category, name, tag, file_name, file_type, size_bytes, data_sha256, ciphertext_sha256, storage_path, version_status, summary, created_at |
| peer_members | team_id P F, user_id P F, project_id F, added_at |
| exports | id P, dataset_id F, requested_by F, destination, connection_id F, file_name, format, status, decided_by F, reason, signature, error, created_at, decided_at |
| handoffs | id P, dataset_id F, from_team F, to_team F, status, decided_by F, reason, signature, created_at, decided_at |
| key_records | id P, dataset_id F, fingerprint, vault_ref, status, created_at |
| key_recovery_requests | id P, dataset_id F, requested_by F, kind, reason, status, decided_by F, created_at |
| work_sessions | id P, dataset_id F, sample, user_id F, status, steps, current, created_at, last_active_at |
| key_recipients | key_id P F, user_id P F, sent_at, last_used_at |

## Good to know

- Dataset files are not in the database. `storage_path` points to the encrypted file.
- `ledger_blocks` holds one chain for each project. `tx_hash` is empty until the worker has written the block to Besu.
- `emails` is the outbox. Bodies are encrypted, and deleted once sent.
- `totp_secret`, notebook `content` and email `content` are encrypted with the master key.
- `work_sessions` has either a `dataset_id` or a `sample`, which is an example from Practice.
- `imported_files` has one row for each version of an S3 file, so it is brought in once. `existing` means it was there before the schedule.
- `version_status` is `latest` or `previous`.

## Changing tables

1. Edit `db.py`.
2. Create a migration in `backend/enhancex/migrations/versions` and read it carefully.
3. Run `enhancex-admin migrate`. CI fails if the code and the migrations differ.
