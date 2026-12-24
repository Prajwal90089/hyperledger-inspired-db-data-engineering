# Architecture

Three teams refine encrypted data in turn. PostgreSQL runs the work, and a private Besu blockchain proves the history was not changed.

## The whole system

![Browser, app server, storage, Besu network and outside services](images/architecture-system.svg)

- Solid arrows point from the part that starts the exchange. The dashed arrow only reads.
- Yellow boxes hold unlocked data.
- The worker also uses the master key, to seal imported keys and open queued emails.
- In production, PostgreSQL and the Besu nodes belong on separate machines. See [Deployment](ops/README_DEPLOYMENT.md).

## How a dataset moves

![A dataset moves through Bronze, Silver and Gold to an approved export](images/architecture-dataset-journey.svg)

The receiving team signs its accept or reject decision. Results cannot be saved from a dataset until its handoff is accepted. The manager chooses which outputs the quality rules apply to.

## How a key reaches one person

![Sequence from creating a dataset key to opening the dataset](images/architecture-keys.svg)

Blue marks the dataset key on the move. It is locked to one person in the email, and protected by HTTPS on its way back. If a key file is stolen, the manager approves a rotation: the dataset is encrypted again and the old key stops working. More in [Security](README_SECURITY.md).

## How the history is protected

![Ledger blocks are written to PostgreSQL, mirrored to Besu and verified](images/architecture-ledger.svg)

The database is written first, so users never wait for the blockchain. Yellow marks a block still waiting to be sent. Names, emails, keys and data never go on the chain.

## How the records connect

![Core tables and their relationships](images/architecture-data-model.svg)

Core relationships only. Arrows run from the owner to what it owns. Every table and column is in [Database](README_DATABASE.md).

## What happens when a part fails

| Part | Effect |
|---|---|
| Besu | Work carries on. Blocks wait in PostgreSQL with an empty `tx_hash` and are sent later. One of the four nodes can fail with no effect |
| Mail server | Emails wait, encrypted, in the outbox. After 8 attempts, about two hours, an email is marked failed and not tried again, key files included |
| Claude | Only the assistant stops |
| S3 | A manual import shows the error, and a failed export can be approved again. Schedules keep trying and tell the team once |
| App server reboot | Open datasets are in memory, so unsaved steps are lost and people unlock again |
| PostgreSQL | The platform stops, so give it a standby |
