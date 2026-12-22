# Test server

Runs all of EnhanceX on one Ubuntu server: the app, notebooks, database and a 4-node blockchain. **Use made-up data only.** For real data, follow [README_DEPLOYMENT.md](../ops/README_DEPLOYMENT.md).

GitHub tests this setup on a new Ubuntu 24.04 machine after every change: install, HTTPS, an update, a restart, the full journey in a browser and a backup.

## What you need

- A new server with **Ubuntu 24.04**, 16 GB of memory (8 GB is enough for one or two people) and 40 GB of disk. Use it for nothing else.
- **If your team will test too:** a domain name whose DNS A record points to the server, and ports 80 and 443 open in your provider's firewall. Browsers allow the security keys only over HTTPS.

## Install

Log in to the server and get the code:

```bash
sudo git clone -b claude/quirky-davinci-0bwa4n https://github.com/Prajwal90089/hyperledger-inspired-db-data-engineering.git /opt/enhancex
```

Then choose one.

**Only for you**, without a domain:

```bash
sudo /opt/enhancex/infra/test-server.sh setup --admin you@example.com
```

The app is then reachable only through an SSH tunnel. Run this on your own computer, leave it open, and go to http://localhost:8000:

```bash
ssh -N -L 8000:localhost:8000 YOUR_LOGIN@SERVER_ADDRESS
```

**For your team**, with your domain:

```bash
sudo /opt/enhancex/infra/test-server.sh setup --domain test.example.com --admin you@example.com
```

Setup prints the admin's temporary password once. It works for one login within 24 hours. You can run setup again at any time, for example to add a domain later or to repair something.

## Email

Without a mail server, emails are kept on the server. This shows the latest ones with their links, and copies the key files to `enhancex-inbox` in your home folder:

```bash
sudo /opt/enhancex/infra/test-server.sh inbox
```

Download the key files from your own computer:

```bash
scp -r YOUR_LOGIN@SERVER_ADDRESS:enhancex-inbox .
```

To send real email, connect a mail server that supports STARTTLS. It asks for the password without showing it:

```bash
sudo /opt/enhancex/infra/test-server.sh mail
```

## Look after it

| Task | Command, after `sudo /opt/enhancex/infra/test-server.sh` |
|---|---|
| See what is running | `status` |
| Get the newest code. Backs up first. Open datasets close, so choose a quiet time | `update` |
| Back up to `/var/backups/enhancex` | `backup` |
| Read the app's log | `journalctl -u enhancex -u enhancex-worker` (on its own, with `sudo`) |

- Everything starts again after a reboot.
- Settings are in `/etc/enhancex/enhancex.env`. After a change, run `sudo systemctl restart enhancex enhancex-worker`.
- **S3:** each project's connection needs an AWS role, and the server needs AWS access to use it. See [README_CONFIGURATION.md](README_CONFIGURATION.md).
- **Lost admin password:** `sudo /opt/enhancex/infra/test-server.sh admin reset --email you@example.com`

## Why this is not for real data

- The four blockchain nodes share one machine, so they protect against mistakes, not against someone who controls the server.
- The key that protects the key backups is a file on the same server, not in AWS KMS.
- Notebooks run in locked-down containers, but without gVisor.
- There is one server, so a fault stops everything.
