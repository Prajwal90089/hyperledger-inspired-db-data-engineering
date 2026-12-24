# API: projects, teams and approvals

| Request | Who | Body or result |
|---|---|---|
| `GET /projects` | Company members | Admins see all, managers their own, employees the ones they are in |
| `POST /projects` | Manager | `name`, `purpose`, and lists of user IDs: `bronze`, `silver`, `gold`. Alerts everyone |
| `GET /projects/{id}` | Project members | Teams, progress, S3 connections |
| `PUT /projects/{id}/quality-rules` | Manager | `min_score`, `max_missing_pct`, `min_rows`, `no_duplicates`, `no_personal_details`, `required_columns`, `applies_to`. Send `{}` to turn the rules off |
| `POST /projects/{id}/complete` | Manager | |
| `POST /teams/{id}/members` | Manager | `user_id`. Sends key files for waiting datasets |
| `DELETE /teams/{id}/members/{user_id}` | Manager | Replaces every key the person could use |
| `POST /projects/{id}/s3-connections` | Manager | `name`, `bucket`, `prefix`, `region`, `role_arn`. Returns `external_id` for the role |
| `PUT /s3-connections/{id}` | Manager | Same fields as above. The bucket and folder cannot change while a scheduled import or unfinished export uses them |
| `DELETE /s3-connections/{id}` | Manager | Not while a scheduled import or unfinished export uses it. Imported data stays |
| `GET /projects/{id}/approvals` | Manager | Export requests and key problems |
| `POST /exports/{id}/decide` | Manager | `accept`, `reason`, `signature` |
| `POST /recovery-requests/{id}/decide` | Manager | `approve` |
| `POST /handoffs/{id}/decide` | Receiving team | `accept`, `reason` (needed when rejecting), `signature` |

## Signatures

Sign this text with the person's ECDSA key and SHA-256. Send the 64-byte result (r then s) as base64:

```
enhancex:v1:{handoff or export}:{id}:{accept or reject}:{sha256 of the dataset}:{reason}
```
