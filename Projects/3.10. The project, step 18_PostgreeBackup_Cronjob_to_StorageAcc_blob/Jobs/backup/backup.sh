#!/bin/sh
set -eu

: "${POSTGRES_HOST:?POSTGRES_HOST must be set}"
: "${POSTGRES_USER:?POSTGRES_USER must be set}"
: "${POSTGRES_DB:?POSTGRES_DB must be set}"
: "${PGPASSWORD:?PGPASSWORD must be set}"
: "${AZURE_STORAGE_CONNECTION_STRING:?AZURE_STORAGE_CONNECTION_STRING must be set}"
: "${AZURE_CONTAINER_NAME:?AZURE_CONTAINER_NAME must be set}"

backup_dir="$(mktemp -d)"
trap 'rm -rf "$backup_dir"' EXIT

backup_name="todo-db-$(date -u +%Y%m%dT%H%M%SZ)-$(basename "$backup_dir").dump"
backup_file="$backup_dir/$backup_name"
blob_prefix="${AZURE_BLOB_PREFIX:-todo-db}"
blob_name="$blob_prefix/$backup_name"

echo "Creating PostgreSQL backup: $backup_name"
pg_dump \
  --host="$POSTGRES_HOST" \
  --port="${POSTGRES_PORT:-5432}" \
  --username="$POSTGRES_USER" \
  --dbname="$POSTGRES_DB" \
  --format=custom \
  --no-owner \
  --no-acl \
  --file="$backup_file"

echo "Uploading backup to Azure Blob Storage: $AZURE_CONTAINER_NAME/$blob_name"
az storage blob upload \
  --container-name "$AZURE_CONTAINER_NAME" \
  --name "$blob_name" \
  --file "$backup_file" \
  --overwrite false \
  --only-show-errors

echo "Backup uploaded successfully."
