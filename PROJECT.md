# EnhanceX: Project Master Document

This is the single source of truth for EnhanceX. Anyone, human or AI, should read it fully before working on the project.

**Status:** planning complete, waiting for the owner to start the build. No application code exists yet. Building starts only when the owner says **"start a build"**.

## 0. How to use this file (AI assistants: read first)

1. Do not write application code until the owner has said "start a build".
2. Every requirement carries one of these labels:
   - **[REQUIRED]** The owner asked for it. Do not drop or change it without asking.
   - **[PROPOSED]** A recommendation the owner has not explicitly confirmed. Follow it by default, and say so when you do.
   - **[OPEN]** Undecided. Ask the owner before building anything that depends on it. See section 14.
3. Build in the order given in section 13, and tick a box in section 10 only when the item works and is tested.
4. Never commit passwords, encryption keys, wallet keys, `.env` files or customer data. **This repository is public.**
5. If code and this file disagree, raise it. Update this file in the same change that alters a decision.

## 1. What EnhanceX is

EnhanceX is a web-based data processing platform, in the style of Databricks and Snowflake, used by many companies through subscriptions. It takes CSV and Excel files from AWS S3 and turns raw data into finished data in three layers: **Bronze, Silver and Gold** (medallion architecture).

What makes it different:

- **Each layer belongs to a separate team of employees.**
- **Data is encrypted between layers** with AES-256-GCM, and the next team needs a key file to open it.
- **Every important action is recorded on a private blockchain** (Hyperledger Besu), so changes can be detected and traced.

### Glossary

| Term | Meaning here |
|---|---|
| Company | A customer with a subscription |
| Channel | One project. Each project has exactly one channel **[REQUIRED]** |
| Peer | A team created by a manager. Each project has three: Bronze, Silver and Gold **[REQUIRED]** |
| Block | One saved version of a dataset, with its hash and its link to the previous block |
| ProjectChain | The smart contract holding one project's chain |
| Key file | The file that lets an authorised employee unlock one dataset |
| Business Ready | Cleaned Silver output delivered directly to clients or other teams |

## 2. Roles and login

**[REQUIRED]** There is **one login page** for everybody. After login, the server reads the user's role and opens the matching panel.

| Role | Panel | Can do |
|---|---|---|
| Platform admin (root) | Admin panel, platform view | Manage companies, subscriptions and company admins |
| Company admin | Admin panel, company view | Create users, assign managers, see all of the company's project statuses |
| Manager | Manager panel | Create projects, connect S3, choose employees and split them into teams, track progress, approve |
| Employee | Work panel for their team | Work on Bronze, Silver or Gold data in assigned projects |

- **[REQUIRED]** The admin assigns managers. Managers start projects and control only their own.
- **[REQUIRED]** Permissions are checked on the server for every request. Hiding a button is not access control.
- **[PROPOSED]** Admins see status and ledger entries but cannot decrypt project data.
- **[PROPOSED]** Admins and managers must use multi-factor authentication.
- An employee can belong to several projects, and chooses one after login. **[PROPOSED]**

First login for the platform admin: see `INITIAL_ADMIN_README.md`.

## 3. End-to-end flow

1. The platform admin creates a company, its subscription and its company admin.
2. The company admin creates users and assigns managers.
3. A manager creates a project. Its `ProjectChain` is created automatically with a genesis block. **[REQUIRED]**
4. The manager selects employees and divides them into Bronze, Silver and Gold teams. **Everyone selected is alerted.** **[REQUIRED]**
5. **Bronze** brings in raw files, which are encrypted immediately. The key file is mailed to the Silver team.
6. **Silver** unlocks, cleans and saves the data as *Business Ready* or *Gold Layer*. Gold Layer data is encrypted and its key file is mailed to the Gold team.
7. **Gold** unlocks the data, selects features, and names and tags the final datasets.
8. The final dataset is transferred to S3 or downloaded.

Each step writes a ledger entry. If a team rejects what it received, the work returns to the previous team with a reason. **[PROPOSED]**

## 4. The three layers

### 4.1 Bronze: raw data

- **[REQUIRED]** Import CSV and Excel from S3, or upload by hand.
- **[REQUIRED]** Encrypt with AES-256-GCM immediately on arrival.
- **[REQUIRED]** Generate the key file and mail it automatically to that project's Silver team.
- **[PROPOSED]** Keep raw content unchanged. Check file type and size, scan for malware, and record source, time and hash.

### 4.2 Silver: cleaning

**Predefined filters [REQUIRED].** Each must be detailed and easy to understand.

| Group | Filters |
|---|---|
| Duplicates | Exact rows, by chosen columns, keep first or last |
| Missing values | Detect NA and disguised blanks (`\N`, `-`, empty text); drop; fill with mean, median, mode, fixed or previous value |
| Outliers | IQR, Z-score, percentile limits; flag, cap or remove |
| Types and format | Data types, dates, text case, extra spaces |
| Validation | Ranges, patterns, unique IDs |
| Structure | Rename, drop, split, merge, flatten nested fields |

Every filter shows a plain explanation, a before/after preview, rows affected, the equivalent pandas code, and undo. **[PROPOSED]**

**Notebook [REQUIRED].** A Databricks-style code editor for Python with pandas, NumPy, Matplotlib and Seaborn, plus other key libraries such as SciPy and scikit-learn. It works on the same dataset as the filters, and notebooks can be saved as `.ipynb`.

**Two output categories [REQUIRED]**

| | Business Ready | Gold Layer |
|---|---|---|
| Processing | Duplicates removed, missing values filled (mean, median and so on) | The above plus outlier handling, finalised by the user |
| Destination | Client's S3, data analytics and other teams | Gold team |
| Delivery | Direct export | Encrypted, key generated and mailed |

- **[PROPOSED]** Handle outliers before mean filling, or use the median, because outliers distort the mean.
- **[PROPOSED]** Flag outliers before removing them, since some are genuine.
- **[PROPOSED]** Business Ready exports need manager approval.

### 4.3 Gold: feature selection and final datasets

- **[REQUIRED]** Same interface as Silver. The employee first unlocks the data with the key file.
- **[REQUIRED]** A feature selection filter for **linear** and **logistic** regression, using a correlation matrix, Select K Best and related methods.
- **[REQUIRED]** The platform suggests matching column sets for each type of regression.
- **[REQUIRED]** The employee picks a set, names it, and it is saved with a tag such as *Linear Regression*.
- **[REQUIRED]** The employee can instead select features in the notebook and save the table with their own tags.
- **[REQUIRED]** The final dataset can be transferred to S3 or downloaded, after the manager approves it.

| | Linear | Logistic |
|---|---|---|
| Target column (chosen first) | Numeric | Categorical |
| Select K Best scoring | `f_regression`, mutual information | `f_classif`, chi-square (non-negative values only), mutual information |
| Extra checks | Linearity | Class balance |

**[PROPOSED]** Also provide VIF, low-variance removal, RFE and Lasso, a reason for each suggestion, and a warning for likely data leakage. Present results as suggestions, not guarantees.

### 4.4 Claude AI assistant

**[REQUIRED]** EnhanceX includes AI features powered by Claude. The features and rules below are **[PROPOSED]**.

| Where | What it does |
|---|---|
| Silver filters | Suggests cleaning steps, with reasons |
| Notebook | Writes, explains and fixes Python code |
| Gold | Explains suggested column sets in plain language |
| Any workspace | Answers questions about the open dataset |
| Manager panel | Summarises project progress |

**Rules**

- Claude suggests and the employee decides. It never changes data, approves, hands off or exports by itself.
- Column sets are calculated by the statistical methods in section 4.3. Claude explains them and does not replace them.
- AI is off until a company admin turns it on. The platform works fully without it.
- **[REQUIRED]** Only column names, data types and summary statistics are sent to Claude. Dataset rows are never sent, and there is no setting to allow it.
- Summaries can still reveal real values (minimum, maximum, most common value, or statistics on very few rows). Leave these out for text and identifier columns and for small groups, and let columns be marked as never sent.
- Notebook outputs and error messages can contain row data, so they are not sent automatically. Send only the code and the error type.
- The chat works from statistics. For questions that need actual rows, it writes code for the employee to run, and the result stays in EnhanceX.
- Encryption keys, key files, passwords and credentials are never sent.
- Text from datasets, including column names, is untrusted. It must not be able to instruct the assistant.
- AI-written code runs only when the employee runs it, inside the isolated notebook container.
- Claude is called from the backend, which holds the API key. The notebook container never receives it.
- Each company has usage limits, and each request is logged without its data content.
- The model name is a configuration setting, chosen from Anthropic's current documentation at build time.

## 5. Encryption and keys

### Rules

- **[REQUIRED]** AES-256-GCM for all stored datasets. Only encrypted data is stored permanently.
- **[REQUIRED]** Decrypted data exists only temporarily, for computation, after an authorised employee unlocks it.
- **[REQUIRED]** A backup of every key exists, so losing a key file does not lose the data.
- **[PROPOSED]** A new random key for every dataset version, and a unique nonce for every encryption with it. Never reuse a nonce with the same key.
- **[PROPOSED]** Large files are encrypted in authenticated chunks, so chunks cannot be reordered or cut off unnoticed.
- **[PROPOSED]** Decrypted data stays in the isolated session workspace, never in the database, logs or backups. It is wiped when the session ends.

### Key file

**[REQUIRED]** The key file carries what is needed to find and decrypt one dataset, and is mailed automatically to the next team.

**[PROPOSED]** It is JSON, not a shell script, and the AES key inside is locked to one recipient:

```json
{
  "version": 1,
  "projectId": "...",
  "blockId": "...",
  "fileName": "...",
  "algorithm": "AES-256-GCM",
  "recipientId": "...",
  "wrappedKey": "AES key encrypted with the recipient's public key",
  "fingerprint": "..."
}
```

Each employee's key pair is created in their browser. The private key is protected by a passphrase and never sent to the server. To unlock data, the browser opens the wrapped key and sends the AES key over TLS for that session only. The server also checks login, project and team. A leaked email is therefore useless on its own.

The server does see data while processing it, so this is **not** end-to-end encryption.

### Backup and recovery

Items without a label are **[PROPOSED]**.

- The backup is made when the key is made, encrypted by an AWS KMS master key, and stored apart from the data.
- **Lost key file:** the manager approves, and the key is re-issued, locked to that employee.
- **Stolen key file:** re-encrypt the data with a new key. Never just restore the old one.
- Someone added to a team later, or who loses their private key, gets a re-issued key the same way.
- **[REQUIRED]** Backups are stored in the vault, and only their fingerprint goes on-chain. This replaces the earlier idea of storing backups on the blockchain, because chain entries are permanent and copied to every node.

## 6. Blockchain

**[REQUIRED]** An in-house Hyperledger Besu network. The full setup is in the owner's `BESU_NODE_SETUP_GUIDE.md`.

- One private network, one `genesis.json`, 4 QBFT validators, chain ID 20261210, free gas.
- `ProjectChainFactory` is deployed once. Creating a project deploys its own `ProjectChain`. No new nodes are needed.
- Only the backend talks to Besu. RPC listens on localhost only.

**Recorded on-chain:** project created, teams assigned, dataset hashes, key issued, key recovered, handoffs, approvals, rejections and exports.

**Never on-chain:** data, raw keys, passwords, names or email addresses.

**[PROPOSED] safeguards**

- Add a random salt before hashing, since simple values can be guessed from a plain hash.
- Employees sign handoffs and approvals with their own key. Otherwise the chain only proves what the backend claimed.
- Compile contracts with `evmVersion: london` to match the genesis file.
- Four nodes on one server do not survive that server failing. For production, use separate machines and store the latest block hash externally on a schedule.

## 7. Database (PostgreSQL)

Based on the owner's "Hyperledger inspired database" sketch: **Company → Channel (project) → Peers (teams) → Data blocks**.
P = primary key, F = foreign key. The structure (one channel per project, three peers inside it) is confirmed. Column details are **[PROPOSED]**.

| Table | Main columns |
|---|---|
| platform_admins | admin_id P, name, email, password_hash, must_change_password |
| companies | company_id P, name, created_at |
| subscriptions | subscription_id P, company_id F, type, start_date, allotted_days, status |
| users | user_id P, company_id F, name, email, password_hash, role, public_key, status |
| channels | channel_id P, company_id F, manager_id F, name, purpose, contract_address, status |
| peers | peer_id P, channel_id F, name, layer (1 Bronze, 2 Silver, 3 Gold), created_at |
| peer_members | peer_id F, user_id F, added_at |
| peer_data | block_id P, channel_id F, peer_id F, created_by F, file_path, file_type, data_sha256, salt, ciphertext_sha256, block_index, previous_hash, block_hash, version_status (previous or latest), output_category, tx_hash |
| key_records | key_id P, block_id F, fingerprint, vault_ref, status |
| key_recipients | key_id F, user_id F, sent_at, last_used_at |
| key_recovery_requests | request_id P, key_id F, requested_by F, approved_by F, reason, status |
| handoffs | handoff_id P, block_id F, from_peer F, to_peer F, status, decided_by F, reason, tx_hash |
| dataset_tags | block_id F, dataset_name, tag |
| notebooks | notebook_id P, channel_id F, owner_id F, name, encrypted_path |
| jobs | job_id P, channel_id F, user_id F, type, parameters, status, started_at, finished_at |
| exports | export_id P, block_id F, destination, requested_by F, approved_by F, status, tx_hash |
| s3_connections | connection_id P, channel_id F, bucket, role_arn |
| alerts | alert_id P, user_id F, message, read_at |
| ai_settings | company_id P and F, enabled, monthly_limit |
| ai_requests | request_id P, user_id F, channel_id F, feature, model, tokens_used, created_at |

**Rules**

- Files live in encrypted storage. The database holds only paths and details.
- Passwords are stored only as Argon2id hashes.
- `block_index` starts at 0 and is unique within a channel, so each project has one continuous chain.
- When a subscription ends, the company has read-only access. Nothing is deleted without notice.
- Every query is limited to the user's company. Companies must never see each other's data.

## 8. Architecture

| Part | Proposed technology **[PROPOSED]** |
|---|---|
| Web app | Next.js, TypeScript |
| Backend API | Python, FastAPI |
| Blockchain access | web3.py in the backend; Hardhat for contracts (the Besu guide's examples use ethers.js) |
| Processing jobs | Python workers with a Redis-backed queue |
| Data processing | pandas first; designed for files up to a few GB. Larger files would need an engine such as Spark |
| Notebooks | Jupyter kernels in isolated containers |
| Database | PostgreSQL 16 |
| File storage | S3, or S3-compatible storage |
| Key vault | AWS KMS plus separate storage for wrapped backups |
| Email | A transactional email service |
| AI | Claude API, called only by the backend |

**Notebook isolation is critical**, because users run their own code on the server. Every session needs its own container with no root access, no open internet, no access to the database, Besu or cloud credentials, and limits on CPU, memory, disk and time. The Besu guide's "no Docker" rule covers the blockchain nodes; notebooks do need containers.

**Branding:** the single-colour EnhanceX logo, navy `#17233B`, with a white version for dark screens. Bronze, silver and gold colours are used only to mark layers.

## 9. API endpoints (planned)

Base path `/api/v1`. All endpoints except login, password reset and health need authentication. The final contract will be the generated OpenAPI file plus the API READMEs in section 11.

| Area | Endpoints |
|---|---|
| Auth | `POST /auth/login`, `POST /auth/logout`, `POST /auth/refresh`, `POST /auth/change-password`, `POST /auth/forgot-password`, `POST /auth/reset-password`, `POST /auth/mfa/setup`, `POST /auth/mfa/verify`, `GET /auth/me` |
| Companies | `GET, POST /companies`, `GET, PATCH /companies/{id}`, `GET, POST /companies/{id}/subscriptions` |
| Users | `GET, POST /users`, `GET, PATCH /users/{id}`, `PUT /users/{id}/role`, `PUT /users/me/public-key` |
| Projects | `GET, POST /projects`, `GET, PATCH /projects/{id}`, `GET /projects/{id}/status` |
| Teams | `GET, POST /projects/{id}/teams`, `POST /teams/{id}/members`, `DELETE /teams/{id}/members/{userId}` |
| S3 | `POST /projects/{id}/s3-connections`, `POST /s3-connections/{id}/test`, `GET /s3-connections/{id}/files` |
| Datasets | `POST /projects/{id}/datasets/upload`, `POST /projects/{id}/datasets/import`, `GET /projects/{id}/datasets`, `GET /datasets/{id}`, `GET /datasets/{id}/lineage` |
| Keys | `POST /datasets/{id}/unlock`, `POST /keys/{id}/recovery-requests`, `POST /recovery-requests/{id}/approve`, `POST /recovery-requests/{id}/reject`, `POST /keys/{id}/rotate` |
| Sessions | `GET, DELETE /sessions/{id}`, `GET /sessions/{id}/preview`, `POST /sessions/{id}/save` |
| Filters | `GET /filters`, `POST /sessions/{id}/filters/preview`, `POST /sessions/{id}/filters/apply`, `POST /sessions/{id}/undo` |
| Notebooks | `GET, POST /projects/{id}/notebooks`, `GET, PUT /notebooks/{id}`, `WS /sessions/{id}/kernel` |
| Features | `POST /sessions/{id}/features/correlation`, `POST /sessions/{id}/features/suggest`, `POST /sessions/{id}/features/save` |
| Handoffs | `POST /datasets/{id}/handoff`, `POST /handoffs/{id}/accept`, `POST /handoffs/{id}/reject` |
| Exports | `POST /datasets/{id}/exports`, `POST /exports/{id}/approve`, `POST /exports/{id}/reject`, `GET /exports/{id}/download` |
| Ledger | `GET /projects/{id}/ledger`, `POST /datasets/{id}/verify` |
| Jobs | `GET /jobs/{id}`, `POST /jobs/{id}/cancel` |
| Alerts | `GET /alerts`, `POST /alerts/{id}/read` |
| AI | `GET, PUT /companies/{id}/ai-settings`, `POST /sessions/{id}/ai/clean-suggestions`, `POST /sessions/{id}/ai/code`, `POST /sessions/{id}/ai/explain-features`, `POST /sessions/{id}/ai/chat`, `POST /projects/{id}/ai/summary`, `GET /companies/{id}/ai-usage` |
| System | `GET /health/live`, `GET /health/ready` |

## 10. Module checklist

### M1. Foundation
- [ ] Repository structure, linting, tests and CI
- [ ] Database migrations for section 7
- [ ] Configuration and secrets kept outside the code
- [ ] Local development setup on Mac and Linux

### M2. Login, roles and users
- [ ] One shared login page that opens the panel for the user's role
- [ ] First platform admin created as in `INITIAL_ADMIN_README.md`
- [ ] Forced password change, password reset, login rate limits and MFA
- [ ] Server-side role, project and team checks on every endpoint
- [ ] Company isolation tests

### M3. Admin panel
- [ ] Companies and subscriptions, including read-only access after expiry
- [ ] User creation and manager assignment
- [ ] Project status overview without access to data

### M4. Manager panel, projects and teams
- [ ] Project creation
- [ ] Employee selection and split into Bronze, Silver and Gold
- [ ] Progress tracking, approvals and recovery requests

### M5. Alerts and email
- [ ] In-app alerts
- [ ] Project alerts to all selected employees
- [ ] Automatic key file emails with retries and delivery status

### M6. Blockchain
- [ ] 4-node Besu network and fault test
- [ ] `ProjectChain` and `ProjectChainFactory` with tests
- [ ] Chain created automatically for each project
- [ ] Reliable transaction queue, so database and chain stay in step
- [ ] Ledger viewer and data verification

### M7. Encryption and keys
- [ ] AES-256-GCM encryption and decryption, including large files
- [ ] Employee key pairs and locked key files
- [ ] Unlock flow with team checks
- [ ] Automatic key backup, recovery and rotation
- [ ] Tests for wrong key, wrong user, altered file and lost key

### M8. Bronze
- [ ] S3 connection, testing and file browsing
- [ ] CSV and Excel import and manual upload
- [ ] Immediate encryption, hash and ledger entry
- [ ] Key file sent to the Silver team

### M9. Silver
- [ ] Workspace with data preview and column statistics
- [ ] All filter groups in section 4.2, with preview, code and undo
- [ ] Business Ready output and export
- [ ] Gold Layer output, encryption and key file sent to the Gold team

### M10. Notebook
- [ ] Code and text cells, tables and charts
- [ ] Required Python libraries
- [ ] Isolated containers with resource and network limits
- [ ] Encrypted autosave and session clean-up
- [ ] Container escape and data leak testing

### M11. Gold
- [ ] Target column choice and correlation matrix
- [ ] Select K Best and the other methods in section 4.3
- [ ] Column set suggestions with reasons and leakage warnings
- [ ] Naming, tagging and saving, from filters and the notebook

### M12. Export
- [ ] Transfer to S3
- [ ] Controlled, recorded downloads
- [ ] Approval flow

### M14. Claude AI assistant (built before M13)
- [ ] Company on/off setting, usage limits and usage view
- [ ] Cleaning suggestions, code help, feature explanations, dataset questions and project summaries
- [ ] Data limits enforced on the server, including never-sent columns
- [ ] Tests proving that no dataset rows, notebook outputs or blocked columns reach Claude
- [ ] Tests for hostile text in column names and for AI turned off
- [ ] Clear behaviour when the AI service is slow or unavailable

### M13. Production readiness
- [ ] Monitoring, logs without sensitive data, and alerting
- [ ] Backups of database, files, keys and chain, with a tested restore
- [ ] Load testing and documented limits
- [ ] Independent security review
- [ ] All README files in section 11 written and tested on clean machines

## 11. README files to deliver

These are written alongside the module they describe, so that they match working code. Only the first two exist now.

| File | Purpose | Status |
|---|---|---|
| `PROJECT.md` | This document | Written |
| `INITIAL_ADMIN_README.md` | First admin password and login | Written (procedure to be implemented in M2) |
| `README.md` | Short introduction and links | Planned |
| `docs/install/README_INSTALL_MAC.md` | Installation on macOS, for development | Planned |
| `docs/install/README_INSTALL_LINUX.md` | Installation on Linux, for development and production | Planned |
| `docs/install/README_CONFIGURATION.md` | Every environment variable | Planned |
| `docs/install/README_BESU_NODES.md` | Besu nodes, from the owner's guide | Planned |
| `docs/api/README_API.md` | API overview, errors, paging and rate limits | Planned |
| `docs/api/README_API_AUTH.md` | Auth, companies and users | Planned |
| `docs/api/README_API_PROJECTS.md` | Projects, teams, handoffs, alerts | Planned |
| `docs/api/README_API_DATA.md` | S3, datasets, sessions, filters, features, notebooks, jobs, exports | Planned |
| `docs/api/README_API_KEYS.md` | Unlock, recovery and rotation | Planned |
| `docs/api/README_API_LEDGER.md` | Ledger and verification | Planned |
| `docs/api/README_API_AI.md` | AI endpoints and settings | Planned |
| `docs/README_AI.md` | What the assistant does, what data is sent, how to turn it off | Planned |
| `docs/README_DATABASE.md` | Schema and migrations | Planned |
| `docs/README_SECURITY.md` | Threats, encryption and key handling | Planned |
| `docs/user/README_ADMIN.md`, `README_MANAGER.md`, `README_EMPLOYEE.md` | User guides for each panel | Planned |

## 12. Production and scaling files to deliver

| File | Purpose |
|---|---|
| `docs/ops/README_DEPLOYMENT.md` | Production deployment, upgrades and rollback |
| `docs/ops/README_SCALING.md` | Scaling each part, with measured limits |
| `docs/ops/README_MONITORING.md` | Metrics, logs and alerts |
| `docs/ops/README_BACKUP_RESTORE.md` | Backup and tested restore steps |
| `docs/ops/README_INCIDENTS.md` | Leaked key, failed node and data breach steps |
| `docs/ops/README_LOAD_TESTING.md` | Load tests and results |
| `.env.example` | Variable names with no real values |
| `Dockerfile` for web, API, worker and notebook | Repeatable builds |
| `infra/` | Infrastructure definitions |
| `.github/workflows/` | Tests, security scans and releases |

**Scaling approach [PROPOSED]**

- The web app and API keep no local state, so more copies can run behind a load balancer.
- Heavy work runs in the job queue. Add workers as the queue grows.
- Notebooks run on separate machines from the API, with per-company limits.
- PostgreSQL uses connection pooling, indexes and a standby copy.
- Besu does not get faster by adding validators. Keep entries small, and measure its throughput.

## 13. Build order

| Phase | Modules | Result |
|---|---|---|
| 1 | M1, M2, M3 | People can log in to the right panel |
| 2 | M4, M5, M6 | Projects, teams, alerts and project chains work |
| 3 | M7, M8 | Raw data arrives, is encrypted, and reaches Silver |
| 4 | M9, M10 | Cleaning by filter and notebook |
| 5 | M11, M12 | The full flow to final export |
| 6 | M14 | Claude AI features |
| 7 | M13 | Ready for production |

**The complete flow is accepted when** a file from S3 passes through all three teams to export, each team can open only its own layer, a wrong or stolen key file fails, a lost key is recovered, a changed file is detected, and the ledger shows every step.

## 14. Decisions

There are no open questions. Add new ones here with the label **[OPEN]**.

| # | Decision |
|---|---|
| Q1 | One channel is one project, with three peers (Bronze, Silver and Gold teams) inside it |
| Q2 | The platform is cloud-hosted and includes AI features using Claude |
| Q3 | Key backups are kept in a vault, with only their fingerprint on Besu |
| Q4 | Files up to a few GB are supported, using pandas |
| Q5 | The manager approves Gold data before it is exported or downloaded |
| Q6 | When a subscription ends, access becomes read-only, with no deletion without notice |
| Q7 | Data type "P" means "previous" |
| Q8 | Contracts are designed from section 6, unless the owner shares `BLOCKCHAIN_ARCHITECTURE.md` |
| Q9 | Claude receives only column details and statistics, never dataset rows |
