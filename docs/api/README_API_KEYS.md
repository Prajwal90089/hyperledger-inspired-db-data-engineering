# API: keys

## Unlock

1. Take the key file from the email. It is JSON with `version`, `blockId` (the dataset), `recipientId`, `fileName`, `fingerprint` and `wrappedKey`.
2. Decrypt `wrappedKey` with the person's private key (RSA-OAEP, SHA-256). Do this on their device.
3. Send the result as base64:

| Request | Who | Body or result |
|---|---|---|
| `POST /datasets/{id}/unlock` | People the key was made for | `key`. Returns `session_id` |

It fails with 403 for the wrong team, the wrong key or a replaced key, with 422 if the stored file was changed, and with 409 if the dataset's record does not match the ledger.

## Lost and stolen keys

| Request | Who | Body or result |
|---|---|---|
| `POST /datasets/{id}/recovery-requests` | A person with a key | `kind` (`lost`, `stolen`), `reason` |
| `POST /recovery-requests/{id}/decide` | Manager | `approve` |

Approving `lost` sends a new key file with the same key. Approving `stolen` encrypts the dataset again and sends new key files to everyone who should have one.
