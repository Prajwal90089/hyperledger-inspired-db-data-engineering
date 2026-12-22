#!/usr/bin/env bash
# Backs up the database, the encrypted datasets and the wrapped keys.
#   PG_DUMP="pg_dump -Fc postgresql://..." DATA_DIR=... VAULT_DIR=... infra/backup.sh DEST_DIR
# The master key is NOT included. Keep it somewhere else: whoever has both can read everything.
set -euo pipefail
umask 077
dest="${1:?usage: backup.sh DEST_DIR}/enhancex-$(date -u +%Y%m%dT%H%M%SZ)"
mkdir -p "$dest"
# The database first: files are written before their rows, so every row in the dump has its file.
${PG_DUMP:?set PG_DUMP} > "$dest/database.dump"
tar -C "${DATA_DIR:?}" -cf "$dest/data.tar" .
tar -C "${VAULT_DIR:?}" -cf "$dest/vault.tar" .
(cd "$dest" && sha256sum database.dump data.tar vault.tar > SHA256SUMS)
echo "$dest"
