# When something goes wrong

## A key file was leaked

A key file alone is not enough: it opens only with the person's own security key, on an account in the right team. Still:

1. The person uses **Key problem** on the dataset and chooses the option to replace the key.
2. The manager approves it under **Approvals**. The dataset is encrypted again with a new key, and the old key file stops working.

## Someone's account or laptop was taken

1. Company admin: **People**, then **Disable**. This signs them out at once.
2. Manager: **Teams**, then **Remove** in each project. Every key they could use is replaced.
3. Read the Blockchain tab for "Dataset unlocked" entries under their name.

## The blockchain check reports a problem

| Message | Meaning | Do |
|---|---|---|
| Does not match the blockchain | The database history was edited | Treat it as a security incident. Keep a copy, then compare with backups |
| The encrypted file was changed or is missing | Disk fault or tampering | Restore that file from a backup |
| Blocks missing from the database | The database is older than the chain | Expected after a restore |
| Database record does not match the ledger | An old file, key or record was put back | Treat it as a security incident |
| Could not be reached | Besu is down | See below |

A dataset with such a problem cannot be unlocked or exported. If the history itself was changed, this applies to the whole project.

## Besu is down

People can keep working, and entries wait in the database. One node of four can fail without any effect. With two down, blocks stop until one returns.

## The master key may be exposed

Whoever has the master key **and** a copy of the vault and data can read everything. Take the servers offline, move to a new KMS key, replace the key of every dataset, and follow your legal duties to tell customers.

## Data left the platform

Every export is on the ledger with who asked, who approved and when. Files that have already been downloaded cannot be recalled.
