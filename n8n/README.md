# Workflows de BoletoAI

El alcance activo incluye descubrimiento, cotización y envío opcional de un PDF de cotización al chat Telegram fijo de demostración. No se crean compras, reservas, pagos ni entradas válidas.

## Workflow de chat

`n8n/workflow.json` contiene el agente, memoria de sesión y estas herramientas:

| Herramienta | Responsabilidad | Restricción |
|---|---|---|
| `consultar_catalogo_eventos` | Buscar en el catálogo sintético | SQL parametrizado de solo lectura; admite búsqueda sin nombre de evento |
| `calcular_cotizacion_exacta` | Calcular y persistir una cotización | Solo después de resolver evento/localidad únicos y cantidad explícita; PostgreSQL calcula los importes |
| `validar_envio_cotizacion_pdf` | Validar cotización, nombre y confirmación | SQL parametrizado de solo lectura; sesión validada y confirmación del turno actual |

Las tres herramientas se conectan al único puerto `Tool` del agente con índice `0`; los índices de fallback de los modelos son independientes.

La tool SQL `validar_envio_cotizacion_pdf` es de solo lectura. Tras la salida del agente, el workflow comprueba el resultado validado y solo entonces ejecuta el HTTP Request determinista a `checkout:8000/checkout`; ese nodo no está conectado como AI Tool. Checkout obtiene `session_id` del contexto validado, exige nombre y confirmación explícita y lee `TELEGRAM_CHAT_ID` de su entorno; no hay teléfono, deep link, polling ni destinatario controlado por el modelo. El PDF incluye la cotización persistida, un código único y QR por entrada, con avisos de demostración y sin cobro. Streamlit muestra éxito solo si Bot API devuelve un `message_id`; los fallos definitivos e inciertos se muestran con su estado real. Los resultados inciertos no se reenvían automáticamente.

## Credenciales e importación

El JSON del repositorio no contiene secretos ni IDs locales. Configura OpenRouter, Google Gemini y memoria en n8n. Actualmente solo OpenRouter está conectado al AI Agent; Gemini se conserva desconectado temporalmente a pedido del usuario. `scripts/n8n_import.sh` conserva las credenciales y configura el permiso PostgreSQL del tool de validación junto con la cabecera del HTTP sender; nunca exporta valores secretos. Los fixtures de regresión usan IDs sintéticos; no importan ni publican workflows.

El destino fijo está en `.env` como `TELEGRAM_CHAT_ID`; el token BotFather existente permanece configurado como secreto y no se copia a workflows. Para desplegar, aplica migraciones, reconstruye app/checkout, importa/publica el chat y actualiza/publica checkout. Compose requiere el UID dueño de `.local/secrets`; se proporciona solo al comando:

```bash
./scripts/db_migrate.sh
BOLETOAI_CHECKOUT_UID="$(stat -c '%u' .local/secrets)" docker compose up -d --build app checkout
bash scripts/n8n_import.sh --update
docker exec boletoai-n8n-1 n8n publish:workflow --id=b0a00000-0000-4000-8000-000000000014
BOLETOAI_CHECKOUT_UID="$(stat -c '%u' .local/secrets)" bash scripts/publish_checkout.sh --update
```

Mantén el webhook de chat accesible solo a través del proxy interno de checkout y no expongas n8n a redes externas.

## Acciones de compra históricas

El workflow `BoletoAI - Compra demo`, sus tablas y el PDF histórico de entradas se conservan por compatibilidad. El contrato de checkout acepta únicamente la consulta fija `consultar_catalogo_dashboard` y el envío confirmado `enviar_cotizacion_telegram`; rechaza compras y los antiguos flujos de enlace/estado Telegram. No conectes herramientas de compra al agente.

## Verificación offline

```bash
.venv/bin/python -m unittest discover -s tests -v
bash scripts/db_test_isolated.sh
node tests/test_workflow_agent_orchestration.js
bash -n scripts/n8n_import.sh
node --check scripts/merge_n8n_workflow_credentials.js
```

Las pruebas automatizadas de Telegram usan mocks. La prueba autorizada de conexión y el recorrido E2E de demostración se registran aparte con el `message_id` real, sin imprimir el token. Una prueba con mocks no demuestra una entrega real.
