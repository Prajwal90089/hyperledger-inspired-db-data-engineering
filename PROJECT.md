# EnhanceX: Project Master Document

This is the single source of truth for EnhanceX. Anyone, human or AI, should read it fully before working on the project.

**Status:** version 1 is built and works from login to export. It is not ready for real customer data yet. [CHECKLIST.md](CHECKLIST.md) shows what is done, how it was tested and what is missing.

## 0. How to use this file (AI assistants: read first)

1. The owner started the build. Keep changes in line with this document.
2. Every requirement carries one of these labels:
   - **[REQUIRED]** The owner asked for it. Do not drop or change it without asking.
   - **[PROPOSED]** A recommendation the owner has not explicitly confirmed. Follow it by default, and say so when you do.
   - **[OPEN]** Undecided. Ask the owner before building anything that depends on it. See section 14.
3. Tick a box in `CHECKLIST.md` only when the item works and is tested.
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
- A manager can schedule S3 imports. New files are encrypted and handed to Silver automatically. A chosen recipe is applied when Silver unlocks the file, so stored data is still opened only with a person's key file.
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

**Quality rules.** A manager can set rules for a project, such as a lowest quality score or no duplicate rows. The server refuses to save a Silver or Gold result that breaks them. Changes to the rules are recorded on the blockchain.

**Practice data [REQUIRED].** Every layer has example datasets, so any employee can learn by doing several experiments. The examples are made up, separate from projects, and never recorded on the blockchain.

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

Based on the owner's "Hyperledger inspired database" sketch: **Company → Channel (project) → Peers (teams) → Peer data (datasets)**. One channel per project, with three peers inside it. Every table and column is listed in [docs/README_DATABASE.md](docs/README_DATABASE.md).

**Rules**

- Files live in encrypted storage. The database holds only paths and details.
- Passwords are stored only as Argon2id hashes.
- The ledger `index` starts at 0 and is unique within a channel, so each project has one continuous chain.
- When a subscription ends, the company has read-only access. Nothing is deleted without notice.
- Every query is limited to the user's company. Companies must never see each other's data.

## 8. Architecture

Diagrams are in [architecture](architecture/README.md).

| Part | Technology |
|---|---|
| Web app | React and TypeScript, built with Vite and served by the API. Charts are drawn by our own SVG code |
| Backend API | Python, FastAPI |
| Worker | A second Python process that sends mail and copies the ledger to Besu. Its queues are Postgres tables, so nothing is lost in a restart and no Redis is needed |
| Blockchain access | web3.py. Contracts are compiled with `solc` |
| Data processing | pandas, in the API process |
| Notebooks | Our own small Python runner, in one locked-down container for each open dataset |
| Database | PostgreSQL 16 |
| File storage | An encrypted folder on the server. Customer files come from and go to S3 |
| Key vault | Key backups wrapped by AWS KMS or by a master key file |
| Email | Any SMTP service |
| AI | Claude API, called only by the backend |

These differ from the first plan (Next.js, Redis, Hardhat, Jupyter) because fewer parts are easier to secure and run.

**Notebook isolation is critical**, because users run their own code on the server. Every session needs its own container with no root access, no open internet, no access to the database, Besu or cloud credentials, and limits on CPU, memory, disk and time. The Besu guide's "no Docker" rule covers the blockchain nodes; notebooks do need containers.

**Branding:** the single-colour EnhanceX logo, navy `#17233B`, with a white version for dark screens. Bronze, silver and gold colours are used only to mark layers.

## 9. API endpoints

See [docs/api/README_API.md](docs/api/README_API.md). A running server also has interactive documentation at `/api/docs`.

## 10. Module checklist

Moved to [CHECKLIST.md](CHECKLIST.md).

## 11. Documentation

All files are listed in [README.md](README.md).

## 12. Production and scaling

See [docs/ops](docs/ops/README_DEPLOYMENT.md).

- Open datasets and notebooks live in the memory of one app server. To run several, the load balancer must keep each person on one server.
- Notebooks run in containers on the app server. A separate notebook server is a later step.
- Besu does not get faster by adding validators. Entries are kept small.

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
| Q10 | Version 1 uses the technology in section 8 |
