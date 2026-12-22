# API

Base address: `/api/v1`. A running server has interactive documentation at `/api/docs`, generated from the code, with every field.

| Topic | File |
|---|---|
| Sign-in, companies, people | [README_API_AUTH.md](README_API_AUTH.md) |
| Projects, teams, approvals | [README_API_PROJECTS.md](README_API_PROJECTS.md) |
| Datasets, filters, notebooks, features, exports | [README_API_DATA.md](README_API_DATA.md) |
| Unlocking and key recovery | [README_API_KEYS.md](README_API_KEYS.md) |
| Blockchain | [README_API_LEDGER.md](README_API_LEDGER.md) |
| Claude | [README_API_AI.md](README_API_AI.md) |

## Rules for every request

- Sign in first. The session is the `ex_session` cookie. There are no API tokens yet.
- Everything except GET needs the header `X-EnhanceX: 1`.
- Send and receive JSON. The exceptions are uploads (raw file body) and downloads.
- Times are UTC.

```bash
curl -c jar -H 'X-EnhanceX: 1' -H 'Content-Type: application/json' -d '{"email":"you@example.com","password":"..."}' https://HOST/api/v1/auth/login
```

## Errors

`{"detail": "A sentence that can be shown to the user"}`. For status 422, `detail` can also be a list of fields.

| Status | Meaning |
|---|---|
| 401 | Not signed in |
| 402 | The subscription has ended, so nothing can be changed |
| 403 | Not allowed for this role or team, or the header is missing |
| 404 | Does not exist, or belongs to another company |
| 409 | Not possible right now, such as something already decided |
| 410 | The session or approved download has expired |
| 413, 422 | Too large, or not valid |
| 429 | Too many attempts, or the AI limit was reached |
| 502, 503 | AWS, Claude or the notebook is not available |

Lists are returned in full, except table rows, which use `offset` and `limit` (up to 500).

## Health

`GET /health/live` and `GET /health/ready` need no sign-in.
