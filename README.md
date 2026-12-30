# EnhanceX

A web platform for cleaning and preparing data in three stages, each worked by its own team. Every dataset is encrypted, every key is personal, and every step is recorded on a private Hyperledger Besu blockchain.

| Bronze | Silver | Gold |
|---|---|---|
| Brings in raw CSV and Excel files from S3 or a computer | Cleans them with filters or a Python notebook | Chooses the best columns for regression models and saves the final dataset |

![Filter preview with outliers highlighted](docs/images/filter.png)

![Notebook with a table shown as a chart](docs/images/notebook.png)

![Practice datasets for every layer](docs/images/practice.png)

## Start

- Development on [macOS](docs/install/README_INSTALL_MAC.md) or [Linux](docs/install/README_INSTALL_LINUX.md): `infra/dev.sh setup`, then `infra/dev.sh run`
- [Test server](docs/install/README_TEST_SERVER.md) for you or your team: one command on an Ubuntu server, with HTTPS
- First admin: [INITIAL_ADMIN_README.md](INITIAL_ADMIN_README.md)
- What works and what does not yet: [CHECKLIST.md](CHECKLIST.md)
- Full specification: [PROJECT.md](PROJECT.md)

## Architecture

[Diagrams of the whole system](architecture/README.md): parts, workflow, encryption, blockchain, database, security and deployment.

## Documentation

| For | Read |
|---|---|
| Users | [Admin](docs/user/README_ADMIN.md), [Manager](docs/user/README_MANAGER.md), [Employee](docs/user/README_EMPLOYEE.md) |
| Installing | [Settings](docs/install/README_CONFIGURATION.md), [Besu nodes](docs/install/README_BESU_NODES.md), [Deployment](docs/ops/README_DEPLOYMENT.md) |
| Running | [Scaling](docs/ops/README_SCALING.md), [Monitoring](docs/ops/README_MONITORING.md), [Backup](docs/ops/README_BACKUP_RESTORE.md), [Incidents](docs/ops/README_INCIDENTS.md), [Load tests](docs/ops/README_LOAD_TESTING.md) |
| Developers | [API](docs/api/README_API.md), [Database](docs/README_DATABASE.md), [Security](docs/README_SECURITY.md), [AI](docs/README_AI.md) |

## Where things are

| Folder | Contents |
|---|---|
| `backend/enhancex` | API, filters, feature selection, encryption, worker |
| `frontend/src` | Web app |
| `blockchain/contracts` | Smart contracts |
| `architecture` | Diagrams of how it all works |
| `infra` | Development script, Besu, notebook container, services, backups |
| `backend/tests`, `frontend/e2e` | Tests |
