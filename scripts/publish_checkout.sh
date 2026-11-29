#!/usr/bin/env bash
set -Eeuo pipefail

cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
mode=install
if [[ ${1:-} == --update ]]; then mode=update; shift; fi
[[ $# == 0 ]] || { printf 'Usage: %s [--update]\n' "$0" >&2; exit 2; }
credential_rows=$(docker compose exec -T postgres psql -U postgres_admin -d n8n -At -v ON_ERROR_STOP=1 \
    -c "SELECT COALESCE(json_agg(id), '[]'::json)::text FROM credentials_entity WHERE name='BoletoAI Webhook Header' AND type='httpHeaderAuth'")
id=$(printf '%s' "$credential_rows" | node scripts/resolve_checkout_credential.js)
[[ "$id" =~ ^[a-zA-Z0-9-]+$ ]] || { printf 'Expected one BoletoAI Webhook Header credential.\n' >&2; exit 1; }
workflow_state=$(docker compose exec -T postgres psql -U postgres_admin -d n8n -At -F $'\t' -v ON_ERROR_STOP=1 \
    -c "SELECT id, name FROM workflow_entity WHERE id='BoletoAIDemoCheckout' OR name='BoletoAI - Compra demo' ORDER BY id")
existing_id=''
if [[ -n $workflow_state ]]; then
    while IFS=$'\t' read -r found_id found_name; do
        if [[ $found_name == 'BoletoAI - Compra demo' && $found_id != 'BoletoAIDemoCheckout' ]]; then
            printf 'Refusing same-name checkout workflow with different ID: %s\n' "$found_id" >&2
            exit 1
        fi
        if [[ $found_id == 'BoletoAIDemoCheckout' && $found_name != 'BoletoAI - Compra demo' ]]; then
            printf 'Refusing stable checkout ID with unexpected workflow name: %s\n' "$found_name" >&2
            exit 1
        fi
        [[ $found_id == 'BoletoAIDemoCheckout' ]] && existing_id=$found_id
    done <<< "$workflow_state"
fi
if [[ $mode == install && -n $existing_id ]]; then
    printf 'Checkout workflow already exists; use --update explicitly.\n' >&2
    exit 1
fi
if [[ $mode == update && -z $existing_id ]]; then
    printf 'Stable checkout workflow does not exist; update refused.\n' >&2
    exit 1
fi
tmp=$(mktemp)
existing=$(mktemp)
trap 'rm -f "$tmp" "$existing"' EXIT
if [[ $mode == update ]]; then
    docker compose exec -T n8n sh -ec 'file=$(mktemp); trap "rm -f $file" EXIT; n8n export:workflow --id=BoletoAIDemoCheckout --output="$file"; cat "$file"' > "$existing"
    node scripts/merge_checkout_workflow.js "$mode" "$id" 'BoletoAI Webhook Header' "$existing" < n8n/checkout.json > "$tmp"
else
    node scripts/merge_checkout_workflow.js "$mode" "$id" 'BoletoAI Webhook Header' < n8n/checkout.json > "$tmp"
fi
docker compose exec -T n8n sh -ec '
    umask 077
    file=$(mktemp)
    trap "rm -f $file" EXIT
    cat > "$file"
    n8n import:workflow --input="$file"
    n8n publish:workflow --id=BoletoAIDemoCheckout
' < "$tmp"
docker compose restart n8n
