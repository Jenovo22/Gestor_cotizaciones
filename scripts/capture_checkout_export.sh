#!/usr/bin/env bash
set -Eeuo pipefail

workflow_id=${1:-}
[[ $workflow_id == BoletoAIDemoCheckout ]] || {
    printf 'Refusing to export an unexpected checkout workflow ID.\n' >&2
    exit 2
}

docker compose exec -T n8n sh -ec '
    file=$(mktemp)
    trap "rm -f $file" EXIT
    n8n export:workflow --id="$1" --output="$file" >/dev/null 2>&1
    cat "$file"
' sh "$workflow_id"
