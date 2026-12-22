# Production deployment

> To try EnhanceX on one server with made-up data, use the [test server setup](../install/README_TEST_SERVER.md) instead. It is one command.

> These steps have been written from the tested development setup. They have not been run on a clean production server yet, so rehearse them first.

## What runs where

| Part | Notes |
|---|---|
| App server | Runs the app, the worker and the notebook containers. Bind to localhost, with Caddy or a load balancer providing HTTPS |
| Postgres 16 | Managed, or a separate server with a standby |
| Besu | 4 nodes, ideally on 4 machines. See [README_BESU_NODES.md](../install/README_BESU_NODES.md) |
| AWS KMS | One symmetric key that protects the key backups |

**The app user can control Docker, which is as powerful as root on that server.** Run nothing else there, and use gVisor for notebooks (step 5).

## Install

1. Create the user, folders and code:

   ```bash
   sudo useradd --system --create-home --home-dir /srv/enhancex enhancex
   ```

   ```bash
   sudo install -d -o enhancex -g enhancex -m 700 /srv/enhancex/data /srv/enhancex/vault /srv/enhancex/keys && sudo install -d -m 755 /etc/enhancex
   ```

   Put the code in `/opt/enhancex`. Then, in that folder:

   ```bash
   python3 -m venv backend/.venv && backend/.venv/bin/pip install -e backend && (cd frontend && npm ci && npm run build)
   ```

2. Copy `.env.example` to `/etc/enhancex/enhancex.env`, fill it in, and run `chmod 600` on it. See [README_CONFIGURATION.md](../install/README_CONFIGURATION.md).
3. As the `enhancex` user, with those settings loaded, run these from `/opt/enhancex/backend`:

   ```bash
   set -a; . /etc/enhancex/enhancex.env; set +a; .venv/bin/enhancex-admin init-keys && .venv/bin/enhancex-admin migrate
   ```

   Values with spaces or `<` must be quoted for this command.

   ```bash
   .venv/bin/enhancex-admin deploy-factory
   ```

   Add the printed line to the settings file. Do this **once** for the life of the network.
4. Build the notebook image: `docker build -t enhancex-notebook:latest infra/notebook`
5. Install [gVisor](https://gvisor.dev/docs/user_guide/install/) and set `EX_NOTEBOOK_RUNTIME=runsc`. This gives notebook code its own kernel, so a Linux kernel bug cannot be used to break out. It has not been tested with EnhanceX yet.
6. Turn off swap, or encrypt it. Unlocked data is in memory and must not reach a disk.
7. Install the services and HTTPS:

   ```bash
   sudo cp infra/systemd/*.service /etc/systemd/system/ && sudo systemctl daemon-reload && sudo systemctl enable --now enhancex enhancex-worker
   ```

   Use `infra/Caddyfile` for HTTPS.
8. Run `enhancex-admin check`, then [create the first admin](../../INITIAL_ADMIN_README.md).
9. Set up [backups](README_BACKUP_RESTORE.md) and [monitoring](README_MONITORING.md), and test a restore.

## Upgrade

Back up first. Install the new code, build the web app, run `enhancex-admin migrate`, then restart both services. Restarting ends open datasets, so people need to unlock again: unsaved steps are lost. Choose a quiet time.

## Roll back

Reinstall the previous version and restart. If the upgrade changed the database, restore the backup made before it.
