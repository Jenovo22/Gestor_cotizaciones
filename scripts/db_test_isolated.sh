#!/usr/bin/env bash
# Runs against a disposable local PostgreSQL container, never Compose or .env.
set -Eeuo pipefail

root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
container="$(docker run --detach --rm --pull=never --network none \
    --tmpfs /var/lib/postgresql --env POSTGRES_USER=postgres_admin \
    --env POSTGRES_HOST_AUTH_METHOD=trust --env BOLETOAI_AGENT_DB_PASSWORD=fixture-only \
    --mount "type=bind,src=$root/database,dst=/suite,readonly" postgres:18.3)"
trap 'docker stop "$container" >/dev/null' EXIT

sql() { docker exec "$container" psql -X -h 127.0.0.1 -U "$1" -d "$2" -v ON_ERROR_STOP=1 "${@:3}"; }
for ((i=0; i<30; i++)); do
    if docker exec "$container" pg_isready -h 127.0.0.1 -U postgres_admin -d postgres >/dev/null; then
        break
    fi
    sleep 1
done

sql postgres_admin postgres -c 'CREATE ROLE boletoai_user LOGIN' \
    -c 'CREATE DATABASE boletoai OWNER boletoai_user'
for file in "$root"/database/migrations/*.sql; do
    user=postgres_admin
    [[ ${file##*/} != 001_* ]] || user=boletoai_user
    sql "$user" boletoai -f "/suite/migrations/${file##*/}"
done
sql boletoai_user boletoai -f /suite/seed.sql
for file in "$root"/database/tests/*.sql; do
    case "${file##*/}" in
        tools_login.sql) user=boletoai_tools_login ;;
        t04_*|cqs01_*) user=postgres_admin ;;
        *) user=boletoai_user ;;
    esac
    sql "$user" boletoai -f "/suite/tests/${file##*/}"
done
