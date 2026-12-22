# Install on macOS (development)

> The steps are the same as on Linux, where they are tested. They have not been tried on a Mac yet.

1. Install [Docker Desktop](https://www.docker.com/products/docker-desktop/) and start it. Then:

   ```bash
   brew install python@3.13 node@22 git
   ```

2. Get the code and set everything up. This starts Postgres and four Besu nodes in Docker:

   ```bash
   infra/dev.sh setup
   ```

3. Create your admin account. The password is shown once:

   ```bash
   cd backend && .venv/bin/enhancex-admin bootstrap --email you@example.com
   ```

4. Start the app from the project folder and open http://localhost:8000:

   ```bash
   infra/dev.sh run
   ```

In development, emails are not sent. They are saved in `backend/var/mail`, including invitation links and key files.

macOS has no memory-only folder, so unlocked data is kept in `backend/var/workspace`. Do not use real customer data on a development Mac.

To run the tests: `cd backend && .venv/bin/pytest`
