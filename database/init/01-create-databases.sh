#!/usr/bin/env bash
set -Eeuo pipefail

psql \
  --set=ON_ERROR_STOP=1 \
  --username "$POSTGRES_USER" \
  --dbname "$POSTGRES_DB" \
  --set=n8n_password="$N8N_DB_PASSWORD" \
  --set=boletoai_password="$BOLETOAI_DB_PASSWORD" <<'SQL'
CREATE ROLE n8n_user LOGIN PASSWORD :'n8n_password';
CREATE DATABASE n8n OWNER n8n_user;

CREATE ROLE boletoai_user LOGIN PASSWORD :'boletoai_password';
CREATE DATABASE boletoai OWNER boletoai_user;
SQL
