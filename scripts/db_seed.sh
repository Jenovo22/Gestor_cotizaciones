#!/usr/bin/env bash
set -Eeuo pipefail

project_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
container="boletoai-postgres-1"
seed="$project_root/database/seed.sql"

docker inspect "$container" >/dev/null
docker cp "$seed" "$container:/tmp/boletoai_seed.sql"
docker exec "$container" psql -U boletoai_user -d boletoai -v ON_ERROR_STOP=1 -f /tmp/boletoai_seed.sql
