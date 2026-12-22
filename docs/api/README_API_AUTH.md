# API: sign-in, companies and people

`next` in the reply to login says what the person must do before anything else works: `change_password`, `mfa_setup`, `mfa_verify`, or `ready`.

| Request | Who | Body or result |
|---|---|---|
| `POST /auth/login` | Anyone | `email`, `password` |
| `POST /auth/logout` | Signed in | |
| `GET /auth/me` | Signed in | Name, role, `next`, public key, read-only state |
| `POST /auth/change-password` | Signed in | `current`, `new` (12 characters or more). Signs out other devices |
| `POST /auth/forgot-password` | Anyone | `email`. The reply is the same whether or not the account exists |
| `POST /auth/reset-password` | Anyone with a link | `token`, `password`. Also accepts invitations |
| `POST /auth/mfa/setup` | Signed in | Returns `secret` and `uri` for the QR code |
| `POST /auth/mfa/verify` | Signed in | `code` |
| `PUT /users/me/public-key` | Signed in | `encryption_public_key`, `signing_public_key` (base64 SPKI), `password` |
| `GET /companies` | Platform admin | |
| `POST /companies` | Platform admin | `name`, `admin_name`, `admin_email`, `subscription_type`, `allotted_days` |
| `POST /companies/{id}/subscriptions` | Platform admin | `type`, `allotted_days` |
| `GET /users` | Company admin, manager | Managers see active employees |
| `POST /users` | Company admin | `name`, `email`, `role` (`employee`, `manager`, `company_admin`). Sends an invitation |
| `PATCH /users/{id}` | Company admin | `role`, `active` |
| `POST /users/{id}/invite` | Company admin | Sends the invitation again |
| `GET /alerts`, `POST /alerts/read` | Signed in | |

Security keys are RSA-OAEP 3072 bits with SHA-256 (for key files) and ECDSA P-256 (for signatures).
