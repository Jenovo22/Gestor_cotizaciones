#!/usr/bin/env bash
set -Eeuo pipefail

project_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd -- "$project_root"

if [[ ! -f .env ]]; then
    printf 'Missing .env in %s. Create/configure it without displaying its contents.\n' "$project_root" >&2
    exit 1
fi

if [[ ! -f .local/secrets/personal-data-private.pem || ! -f .local/secrets/personal-data-public.pem ]]; then
    printf 'Local personal-data keys are missing; run .venv/bin/python scripts/generate_personal_data_keys.py once.\n' >&2
    exit 1
fi

export BOLETOAI_CHECKOUT_UID="$(stat -c '%u' .local/secrets)"

wait_for_postgres() {
    for _ in {1..60}; do
        if docker compose exec -T postgres pg_isready -U postgres_admin -d postgres >/dev/null 2>&1; then
            return 0
        fi
        sleep 2
    done
    printf 'PostgreSQL did not become ready. Check: docker compose logs postgres\n' >&2
    return 1
}

wait_for_http() {
    local url="$1"
    local service_name="$2"
    local compose_service="$3"
    for _ in {1..60}; do
        if curl --fail --silent --show-error --max-time 5 "$url" >/dev/null 2>&1; then
            printf '%s is healthy.\n' "$service_name"
            return 0
        fi
        sleep 2
    done
    printf '%s did not become healthy. Check: docker compose logs %s\n' "$service_name" "$compose_service" >&2
    return 1
}

wait_for_container_health() {
    local compose_service="$1"
    local container_id
    container_id="$(docker compose ps -q "$compose_service")"
    for _ in {1..30}; do
        local status
        status="$(docker inspect --format '{{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}' "$container_id")"
        if [[ "$status" == healthy ]]; then
            printf '%s container healthcheck is healthy.\n' "$compose_service"
            return 0
        fi
        if [[ "$status" == unhealthy ]]; then
            printf '%s container healthcheck reported unhealthy.\n' "$compose_service" >&2
            return 1
        fi
        sleep 2
    done
    printf '%s container healthcheck did not become healthy.\n' "$compose_service" >&2
    return 1
}

open_local_page() {
    local url="$1"
    if command -v xdg-open >/dev/null 2>&1 && \
       { [[ -n "${DISPLAY:-}" ]] || [[ -n "${WAYLAND_DISPLAY:-}" ]]; }; then
        if xdg-open "$url" >/dev/null 2>&1; then
            printf 'Opened in browser: %s\n' "$url"
            return 0
        fi
    fi
    printf 'Open in a browser: %s\n' "$url"
}

printf 'Starting BoletoAI services...\n'
docker compose up -d --build
wait_for_postgres
./scripts/db_migrate.sh

docker compose exec -T checkout python -c "import os,re,sys; token=os.getenv('TELEGRAM_BOT_TOKEN',''); chat=os.getenv('TELEGRAM_CHAT_ID',''); ok=bool(re.fullmatch(r'[0-9]+:[A-Za-z0-9_-]+',token)) and chat=='1574816832'; print('Telegram demo configuration is ready.' if ok else 'Telegram demo configuration is incomplete.'); sys.exit(0 if ok else 1)"

wait_for_http http://127.0.0.1:8501/_stcore/health 'Streamlit' 'app'
wait_for_container_health app
wait_for_http http://127.0.0.1:5678/healthz 'n8n' 'n8n'
docker compose ps
printf 'BoletoAI is ready.\n'
open_local_page http://localhost:8501
open_local_page http://localhost:5678
