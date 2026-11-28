#!/usr/bin/env bash
set -Eeuo pipefail

project_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
container="boletoai-postgres-1"

docker inspect "$container" >/dev/null

for test_file in "$project_root"/database/tests/*.sql; do
    [[ -f "$test_file" ]] || continue
    filename="${test_file##*/}"
    docker cp "$test_file" "$container:/tmp/$filename"

    printf 'Running %s\n' "$filename"
    case "$filename" in
        tools_login.sql)
            docker exec "$container" sh -c 'PGPASSWORD="$BOLETOAI_AGENT_DB_PASSWORD" psql -h 127.0.0.1 -U boletoai_tools_login -d boletoai -v ON_ERROR_STOP=1 -f /tmp/tools_login.sql'
            ;;
        t04_*|cqs01_*)
            docker exec "$container" psql -U postgres_admin -d boletoai -v ON_ERROR_STOP=1 -f "/tmp/$filename"
            ;;
        *)
            docker exec "$container" psql -U boletoai_user -d boletoai -v ON_ERROR_STOP=1 -f "/tmp/$filename"
            ;;
    esac
done
