# EnhanceX checklist

Version 1, 22 December 2026.

- [x] Built, and tested by running it
- [ ] Not done, or not fully tested. The reason follows

**Result: 53 of 61 items of the original plan are done.** The complete journey works, from S3 or upload through Bronze, Silver and Gold to an approved export. **Do not store real customer data yet**: see [Before launch](#before-launch).

## How it was tested

| Test | Result |
|---|---|
| 104 backend tests, with a real Postgres, four real Besu nodes and real notebook containers | All pass |
| Full journey in a real browser: all roles, no page errors, phone size included | Passes |
| Install from a fresh copy with the documented commands on Linux | Works |
| Backup restored into an empty system, then every dataset decrypted | Works |
| One of four Besu nodes stopped while writing 100 entries | All 100 saved |
| 1,000,000 rows (75 MB): statistics, filter, charts | 2.9 s, 0.1 s, 0.5 s |
| Known security problems in libraries | None found |

AWS and Claude were replaced by stand-ins in these tests, and emails were saved to files. The real services need your accounts.

## M1. Foundation
- [x] Repository structure, linting and tests
- [x] Database migrations, checked against the code
- [x] Configuration and secrets kept outside the code
- [x] Local development setup on Linux
- [ ] Local development setup on Mac. Written, but there was no Mac to try it on
- [x] Automatic tests on GitHub (CI), on a clean machine for every push

## M2. Login, roles and users
- [x] One shared login page that opens the panel for the user's role
- [x] First platform admin created as in `INITIAL_ADMIN_README.md`
- [x] Forced password change, password reset, login rate limits and sign-in codes
- [x] Role, project and team checks on the server
- [x] Company isolation tests

## M3. Admin panel
- [x] Companies and subscriptions, with read-only access after expiry
- [x] User creation and manager assignment
- [x] Project status overview without access to data

## M4. Manager panel, projects and teams
- [x] Project creation
- [x] Employee selection and split into Bronze, Silver and Gold
- [x] Progress tracking, approvals and recovery requests

## M5. Alerts and email
- [x] In-app alerts
- [x] Project alerts to all selected employees
- [ ] Automatic key file emails. Creation, queue and retries work. Sending through a real mail server is untested

## M6. Blockchain
- [x] 4-node Besu network and fault test
- [x] `ProjectChain` and `ProjectChainFactory` contracts, tested through the backend
- [x] Chain created automatically for each project
- [x] Reliable queue, so the database and chain stay in step
- [x] Ledger viewer and data verification

## M7. Encryption and keys
- [x] AES-256-GCM encryption and decryption, in pieces so large files fit
- [x] Employee key pairs and locked key files
- [x] Unlock flow with team checks
- [x] Automatic key backup, recovery and rotation
- [x] Tests for wrong key, wrong user, altered file, lost key and stolen key

## M8. Bronze
- [x] S3 connection, testing and file browsing (with a stand-in for AWS)
- [x] The manager can edit and delete S3 connections, unless an import or export still uses them
- [x] CSV and Excel import and manual upload
- [x] Immediate encryption, hash and ledger entry
- [x] Key file made for each person in the Silver team

## M9. Silver
- [x] Workspace with data preview and column statistics
- [x] All filter groups, with preview, code and undo
- [x] Business Ready output and export
- [x] Gold Layer output, encryption and key files for the Gold team

## M10. Notebook
- [x] Code and text cells, tables and charts
- [x] pandas, NumPy, Matplotlib, Seaborn, SciPy, scikit-learn and statsmodels
- [x] Isolated containers with no network, and limits on memory, CPU and time
- [x] Encrypted notebooks and session clean-up
- [ ] Container escape testing by a specialist. Our own tests cover network, privileges, read-only files, links and memory

## M11. Gold
- [x] Target column choice and correlation matrix
- [x] Select K Best and the other methods
- [x] Column set suggestions with reasons and leakage warnings
- [x] Naming, tagging and saving, from filters and the notebook

## M12. Export
- [x] Transfer to S3 (with a stand-in for AWS)
- [x] Controlled, recorded downloads
- [x] Approval flow, with signed decisions

## M13. Production readiness
- [ ] Monitoring. Health checks, a status command and clean logs exist. Dashboards and alerts do not
- [ ] Backups. Database, files and keys restore correctly. Blockchain nodes and KMS were not tested
- [ ] Load testing. One large table was measured. Many users at once, and files over 75 MB, were not
- [ ] Independent security review
- [ ] All README files tested on clean machines. All are written. Only the Linux development install was tested

## M14. Claude AI assistant
- [x] Company on/off setting, usage limits and usage view
- [x] Cleaning suggestions, code help, feature explanations, questions and project summaries (with a stand-in for Claude)
- [x] Data limits enforced on the server, including blocked columns
- [x] Tests that no rows, notebook outputs or blocked columns reach Claude
- [x] Tests for hostile text in column names and for AI turned off
- [x] Clear behaviour when the AI service is slow or unavailable

## Practice data
- [x] Two example datasets for each layer, open to every employee
- [x] 38 guided experiments with an explanation of what each one teaches
- [x] Filter experiments tick themselves, and can be done for you
- [x] Tests that every filter and notebook experiment works, and that Gold examples score well and hide a trap
- [x] Kept apart from projects, keys and the blockchain

## Quality rules
- [x] The manager sets rules for a project: lowest score, missing values, rows, needed columns, duplicates and personal details
- [x] The server refuses results that break a rule, so they never reach Gold or an export. "Save anyway" does not get past it
- [x] Silver and Gold see which rules are met after every step
- [x] Every change to the rules is recorded on the blockchain, and the teams are told
- [x] Tests for each rule, exact limits, who may change rules, and a stopped handoff

## Scheduled imports
- [x] The manager chooses an S3 folder, how often to look, and a cleaning recipe (tested with a stand-in for AWS)
- [x] New files are encrypted and handed to Silver, with key files mailed. Each version of a file comes in once
- [x] The recipe is applied when Silver unlocks the file, and every step can be undone
- [x] Unusable files and AWS outages are reported once, and do not hold up other files
- [x] EnhanceX's own exports are never imported back
- [x] Imports stop when the project is completed or the subscription ends
- [x] Every import and every change to a schedule is recorded on the blockchain

## Home page
- [x] Public page at the site address that shows the real services, with sign-in on its own page
- [x] Live charts with example data, in light and dark, on computers, tablets and phones

## Test server
- [x] One command installs everything on an Ubuntu 24.04 server, with or without a domain
- [x] GitHub runs it on a new machine after every change: install, HTTPS, adding a domain later, update, restart, full browser journey and backup
- [x] Fixed: notebooks could not start under the strict file permissions of a real server
- [ ] A public domain certificate and a real mail server. They need your domain and your mail account

## Enhancements added

**Graphs**
- [x] Before and after charts for every filter, with changed values and removed rows shown
- [x] Data quality score, with a chart of how each step changed it
- [x] Explore tab with five chart types, kept side by side
- [x] Any notebook table switches to a chart, and ready-made chart cells
- [x] Notebook charts match the app in light and dark mode
- [x] Data trail: a picture of where each dataset came from
- [x] Predicted against actual chart for suggested models

**Working faster**
- [x] Suggested fixes, without AI
- [x] Undo and redo to any step
- [x] Recipes: save cleaning steps and use them on the next file
- [x] Import and export of `.ipynb` notebooks

**Safety**
- [x] Personal data warning and a masking filter
- [x] One-click check of the database, files and blockchain
- [x] Warning when a column gives away the answer to a model

## Before launch

| Needed | Who |
|---|---|
| AWS account, KMS key and one customer S3 role to test with | You |
| Mail server | You |
| Claude API key, if you want the assistant | You |
| Production servers, with Besu nodes on separate machines | You, with the deployment guide |
| Independent security review | A specialist |
| Load test with your real file sizes and number of users | On the production servers |
| Malware scanning of uploads, if your customers need it | To build |

## Ideas for next versions

1. **Compare two versions** of a dataset side by side
2. **Shared dashboards** built from kept charts
3. **More sources:** databases, Google Drive and web services
4. **DuckDB engine** for files too large for memory
