#!/usr/bin/env bash
set -Eeuo pipefail

project_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
container="boletoai-postgres-1"

docker inspect "$container" >/dev/null

for migration in "$project_root"/database/migrations/[0-9][0-9][0-9]_*.sql; do
    [[ -f "$migration" ]] || continue
    filename="${migration##*/}"
    version="${filename%%_*}"

    applied="$(docker exec "$container" psql -U postgres_admin -d boletoai -qAt \
        -c "SELECT 1 FROM public.schema_migrations WHERE version = '$version'" 2>/dev/null || true)"
    if [[ "$applied" == "1" ]]; then
        printf 'Already applied: %s\n' "$filename"
        continue
    fi

    case "$version" in
        001) database_user="boletoai_user" ;;
        *) database_user="postgres_admin" ;;
    esac

    docker cp "$migration" "$container:/tmp/$filename"
    docker exec "$container" psql -U "$database_user" -d boletoai -v ON_ERROR_STOP=1 -f "/tmp/$filename"
done
