# Install on Linux

For production, read [README_DEPLOYMENT.md](../ops/README_DEPLOYMENT.md) instead.

You need Docker (your user must be able to run `docker ps`), Python 3.12 or newer with `venv`, and Node.js 20 or newer. Allow 6 GB of memory and 10 GB of disk.

1. Install and start everything:

   ```bash
   infra/dev.sh setup
   ```

2. Create your admin account. The password is shown once:

   ```bash
   cd backend && .venv/bin/enhancex-admin bootstrap --email you@example.com
   ```

3. Start the app from the project folder and open http://localhost:8000:

   ```bash
   infra/dev.sh run
   ```

Emails are saved as files in `backend/var/mail` instead of being sent. Look there for invitation links and key files.

| Task | Command |
|---|---|
| Run the tests | `cd backend && .venv/bin/pytest` |
| Check every connection | `cd backend && .venv/bin/enhancex-admin check` |
| Stop Postgres and Besu | `infra/dev.sh stop` (this also deletes the development blockchain) |

After `stop`, run `setup` again to make a new, empty blockchain. Projects made before that cannot be written to it, so use new ones.
