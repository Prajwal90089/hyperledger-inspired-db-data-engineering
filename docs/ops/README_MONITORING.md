# Monitoring

| Check | How | Alert when |
|---|---|---|
| App is up | `GET /api/v1/health/live` | It fails twice |
| Database is reachable | `GET /api/v1/health/ready` | It returns 503 |
| Mail and blockchain keep up | `enhancex-admin status`, every 5 minutes | It exits with 1 |
| Besu | Block number, and `net_peerCount` of at least `0x3` | Blocks stop, or a node is missing |
| Memory and `/dev/shm` | Server metrics | Above 80% |
| Disk | Server metrics | Above 80% |
| Certificate | Your HTTPS monitor | Under 14 days left |

`enhancex-admin status` prints a line such as:

```
open_sessions=2 mail_late=0 mail_failed=0 ledger_late=0
```

- `mail_failed` above 0 means a key file or invitation was given up on after 8 tries. Fix the mail settings, then send the invitation again or have the person report a lost key.
- `ledger_late` above 0 means entries have waited more than 10 minutes for Besu. Nothing is lost, and they are sent when Besu returns.

Logs go to the system journal (`journalctl -u enhancex -u enhancex-worker`). They hold error types and record IDs, never dataset values, keys or passwords. The web server log includes file names in upload addresses.

There is no Prometheus endpoint or dashboard yet.
