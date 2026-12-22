#!/usr/bin/env bash
# Restores a backup into an EMPTY database and EMPTY folders.
#   PG_RESTORE="pg_restore -d postgresql://..." DATA_DIR=... VAULT_DIR=... infra/restore.sh BACKUP_DIR
set -euo pipefail
umask 077
from="${1:?usage: restore.sh BACKUP_DIR}"
(cd "$from" && sha256sum -c SHA256SUMS)
for d in "${DATA_DIR:?}" "${VAULT_DIR:?}"; do
  mkdir -p "$d"
  [ -z "$(ls -A "$d")" ] || { echo "$d is not empty, stopping"; exit 1; }
done
${PG_RESTORE:?set PG_RESTORE} < "$from/database.dump"
tar -C "$DATA_DIR" -xf "$from/data.tar"
tar -C "$VAULT_DIR" -xf "$from/vault.tar"
echo "Restored. Start the app, then run Check now on each project's Blockchain tab."
