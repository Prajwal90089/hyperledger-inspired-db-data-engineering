# Scaling

## Measured

On 4 CPU cores, with 1,000,000 rows and 10 columns (75 MB as CSV):

| Step | Time |
|---|---|
| Read | 0.9 s |
| Column statistics after a step | 2.9 s |
| Apply a filter | 0.1 s |
| Before and after charts | 0.5 s |
| Peak memory | 0.9 GB |

Besu accepted 100 ledger entries in about 3 seconds, with all four nodes and with one node down.

Repeat with `cd backend && .venv/bin/python -m tests.measure_size 1000000`. Files above 75 MB have not been measured. Plan for **about 12 times the CSV size in memory** for each step being calculated, and set `EX_MAX_UPLOAD_MB` to what your server can hold. For files of several GB, that means a server with a lot of memory.

## What limits you

| Limit | What to do |
|---|---|
| Memory for open datasets | Bigger server, shorter `EX_SESSION_IDLE_MINUTES`, lower `EX_MAX_UPLOAD_MB` |
| Notebooks: up to `EX_NOTEBOOK_MEMORY` each | Lower `EX_NOTEBOOK_MAX_SESSIONS`, or add servers |
| Database | Managed Postgres with a standby. Load is light |
| Besu | More validators do not make it faster. Each project adds a few dozen entries |

## More than one app server

Open datasets live in the memory of the server that unlocked them. To add servers:

1. Use sticky sessions on the load balancer, so each person stays on one server.
2. Put `EX_DATA_DIR` and `EX_VAULT_DIR` on shared storage that every server can reach.
3. Give all servers the same settings and KMS key.
4. Run the worker anywhere. A database lock lets only one write to the blockchain at a time.

If a server stops, people on it unlock again on another one. Unsaved steps are lost. This setup has not been tested with several servers yet.

## When pandas is not enough

pandas holds the whole table in memory. If files regularly pass a few GB, replace the engine behind `filters.py` with DuckDB or Spark. The filters are already defined separately from the web app.
