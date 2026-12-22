# EnhanceX: Initial Admin Password

How the first platform admin gets access to a new EnhanceX installation.

> **Status:** this is the agreed procedure for module M2 in `PROJECT.md`. The command below does not exist until M2 is built.

## There is no default password

No password is written here on purpose. This repository is public, and a shared default such as `admin123` would give anyone access to every new installation. Each installation creates its own random password.

## First login

1. On the server, after the database is set up, run:

   ```bash
   enhancex-admin bootstrap --email you@example.com
   ```

2. The command shows a random temporary password **once**. Save it in a password manager. It is not written to logs or files.
3. Open the normal EnhanceX login page. **Admins, managers and employees all use this same page.**
4. Sign in with the email and temporary password.
5. Choose a new password and set up multi-factor authentication. Nothing else is available until both are done.
6. The **admin panel** opens.

## Rules the command must follow

- The password is randomly generated, with at least 128 bits of randomness.
- It works for one login and expires after 24 hours.
- Only its Argon2id hash is stored.
- The command refuses to run if a platform admin already exists.

## What happens next

| Step | Who | Action |
|---|---|---|
| 1 | Platform admin | Creates a company, its subscription and its company admin |
| 2 | Company admin | Creates users and assigns managers |
| 3 | Manager | Creates projects and teams |

New users receive a single-use invitation link to set their own password. Admins never see or choose other people's passwords.

| Role | Panel opened after login |
|---|---|
| Platform admin, company admin | Admin panel |
| Manager | Manager panel |
| Employee | Work panel for their Bronze, Silver or Gold team |

## If the temporary password is lost or expires

Someone with server access runs:

```bash
enhancex-admin reset --email you@example.com
```

This creates a new temporary password, signs out existing sessions, and records the reset in the audit log.

## Never

- Commit a real password to this repository, or put one in a README, chat or ticket.
- Share one admin account between people. Create a separate account for each admin.
