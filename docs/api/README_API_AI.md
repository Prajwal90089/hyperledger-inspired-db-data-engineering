# API: Claude

| Request | Who | Body or result |
|---|---|---|
| `GET /ai-settings` | Company members | `enabled`, `configured`, limit and use this month |
| `PUT /ai-settings` | Company admin | `enabled`, `monthly_token_limit`, `blocked_columns` |
| `POST /sessions/{id}/ai/clean` | Employee | `suggestions`: filters that exist, for columns that exist |
| `POST /sessions/{id}/ai/code` | Employee | `question`, `code`, `error` (the error type only) |
| `POST /sessions/{id}/ai/features` | Employee | `result` from the feature suggestions |
| `POST /sessions/{id}/ai/chat` | Employee | `question`, `history` |
| `POST /projects/{id}/ai/summary` | Manager | |

Replies hold `text`, except `clean`. Status 403 means the assistant is off, 429 that the monthly limit is reached, and 502 or 503 that Claude is not available. See [README_AI.md](../README_AI.md) for what is sent.
