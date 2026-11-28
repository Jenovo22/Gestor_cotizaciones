#!/usr/bin/env bash
set -Eeuo pipefail

cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
id=$(docker compose exec -T postgres psql -U postgres_admin -d n8n -At -v ON_ERROR_STOP=1 \
    -c "SELECT id FROM credentials_entity WHERE name='BoletoAI Webhook Header' AND type='httpHeaderAuth'")
[[ "$id" =~ ^[a-zA-Z0-9-]+$ ]] || { printf 'Expected one BoletoAI Webhook Header credential.\n' >&2; exit 1; }
if [[ $(docker compose exec -T postgres psql -U postgres_admin -d n8n -At -v ON_ERROR_STOP=1 \
    -c "SELECT count(*) FROM workflow_entity WHERE id='BoletoAIDemoCheckout'") != 0 ]]; then
    printf 'Checkout workflow already exists; update it in the editor.\n' >&2
    exit 1
fi
docker compose exec -T n8n sh -ec '
    umask 077
    file=$(mktemp)
    trap "rm -f $file" EXIT
    node -e '\''const fs = require("node:fs"); const workflow = JSON.parse(fs.readFileSync(0, "utf8"));
    for (const node of workflow.nodes) node.credentials = {httpHeaderAuth: {id: process.argv[2], name: "BoletoAI Webhook Header"}};
    fs.writeFileSync(process.argv[1], JSON.stringify(workflow));'\'' "$file" "$1"
    n8n import:workflow --input="$file"
    n8n publish:workflow --id=BoletoAIDemoCheckout
' sh "$id" < n8n/checkout.json
docker compose restart n8n
