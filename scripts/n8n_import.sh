#!/usr/bin/env bash
set -Eeuo pipefail

project_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
postgres_container="boletoai-postgres-1"
n8n_container="boletoai-n8n-1"
workflow_name="BoletoAI - Consulta y cotización"
workflow_id="b0a00000-0000-4000-8000-000000000014"
checkout_workflow_id="BoletoAIDemoCheckout"
workflow_file="$project_root/n8n/workflow.json"
credential_rows="$(docker exec "$postgres_container" psql -U postgres_admin -d n8n -qAt \
    -c "SELECT COALESCE(json_agg(id), '[]'::json)::text FROM public.credentials_entity WHERE name = 'BoletoAI Webhook Header' AND type = 'httpHeaderAuth'")"
credential_id="$(printf '%s' "$credential_rows" | node "$project_root/scripts/resolve_checkout_credential.js")"

existing_id="$(docker exec "$postgres_container" psql -U postgres_admin -d n8n -qAt \
    -c "SELECT id FROM public.workflow_entity WHERE id = '$workflow_id' LIMIT 1")"
existing_name="$(docker exec "$postgres_container" psql -U postgres_admin -d n8n -qAt \
    -c "SELECT id FROM public.workflow_entity WHERE name = '$workflow_name' AND id <> '$workflow_id' LIMIT 1")"

if [[ -n "$existing_name" ]]; then
    printf 'A different workflow already uses this name; refusing to overwrite it.\n' >&2
    exit 1
fi
if [[ -n "$existing_id" && "${1:-}" != "--update" ]]; then
    printf 'Workflow already exists. Use --update to replace it from the repository JSON.\n' >&2
    exit 1
fi
if [[ -n "${1:-}" && "${1:-}" != "--update" ]]; then
    printf 'Usage: %s [--update]\n' "${0##*/}" >&2
    exit 2
fi

docker cp "$workflow_file" "$n8n_container:/tmp/boletoai-template.json"
if [[ -n "$existing_id" ]]; then
    docker cp "$project_root/scripts/merge_n8n_workflow_credentials.js" \
        "$n8n_container:/tmp/merge-boletoai-workflow.js"
    docker exec "$n8n_container" n8n export:workflow --id="$workflow_id" --output=/tmp/boletoai-existing.json
    docker exec "$n8n_container" n8n export:workflow --id="$checkout_workflow_id" --output=/tmp/boletoai-checkout-existing.json
    docker exec "$n8n_container" node /tmp/merge-boletoai-workflow.js \
        /tmp/boletoai-existing.json /tmp/boletoai-template.json \
        /tmp/boletoai-checkout-existing.json "$credential_id" /tmp/boletoai-update.json
    docker exec "$n8n_container" n8n import:workflow --input=/tmp/boletoai-update.json
    docker exec "$n8n_container" rm -f /tmp/merge-boletoai-workflow.js /tmp/boletoai-existing.json \
        /tmp/boletoai-checkout-existing.json /tmp/boletoai-update.json
else
    docker cp "$project_root/scripts/merge_n8n_workflow_credentials.js" \
        "$n8n_container:/tmp/merge-boletoai-workflow.js"
    docker exec "$n8n_container" sh -c 'printf "%s" "{\"nodes\":[]}" > /tmp/boletoai-existing.json'
    docker exec "$n8n_container" n8n export:workflow --id="$checkout_workflow_id" --output=/tmp/boletoai-checkout-existing.json
    docker exec "$n8n_container" node /tmp/merge-boletoai-workflow.js \
        /tmp/boletoai-existing.json /tmp/boletoai-template.json \
        /tmp/boletoai-checkout-existing.json "$credential_id" /tmp/boletoai-install.json
    docker exec "$n8n_container" n8n import:workflow --input=/tmp/boletoai-install.json
    docker exec "$n8n_container" rm -f /tmp/merge-boletoai-workflow.js /tmp/boletoai-existing.json \
        /tmp/boletoai-checkout-existing.json /tmp/boletoai-install.json
fi
docker exec "$n8n_container" rm -f /tmp/boletoai-template.json
