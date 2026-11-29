# Workflows de BoletoAI

El alcance activo está limitado a descubrimiento, cotización y entrega opcional de cotizaciones. El AI Agent orquesta las herramientas; compras, reservas, pagos y tickets QR/PDF permanecen inactivos.

## Workflow de chat

`n8n/workflow.json` contiene el agente, memoria de sesión y estas herramientas:

| Herramienta | Responsabilidad | Restricción |
|---|---|---|
| `consultar_catalogo_eventos` | Buscar en el catálogo sintético | SQL parametrizado de solo lectura; admite búsqueda sin nombre de evento |
| `calcular_cotizacion_exacta` | Calcular y persistir una cotización | Solo después de resolver evento/localidad únicos y cantidad explícita; PostgreSQL calcula los importes |
| `preparar_entrega_cotizacion` | Crear enlace de un solo uso | Solo ante pedido explícito; el modelo entrega solo `cotizacion_id` |
| `estado_entrega_cotizacion` | Consultar polling/estado | Se invoca cuando la persona vuelve al chat tras pulsar Start y dice “ya inicié” |

Los cuatro nodos de herramientas se conectan al único puerto `Tool` del agente con índice `0`; los índices de fallback de los modelos son independientes.

Las dos herramientas de entrega usan **Tool HTTP Request** (`@n8n/n8n-nodes-langchain.toolHttpRequest`, typeVersion 1), conectadas al puerto Tool del agente; llaman al endpoint interno autenticado `checkout:8000/checkout`. El identificador de sesión se toma del contexto validado, la acción está fijada en cada nodo y el único placeholder del modelo es `cotizacion_id`. Esta versión de la herramienta usa `DynamicTool` para invocar directamente el HTTP helper. No se aceptan del modelo teléfono, `chat_id`, importe ni mensaje. Checkout valida la cotización, consume el Start privado, construye el texto desde PostgreSQL y lo envía al chat que inició el enlace. El formateador adjunta a la respuesta solo estado y deep link validados desde una observación real; Streamlit muestra el enlace sin iniciar otro envío. Un resultado `UNCERTAIN` no se reintenta automáticamente.

## Credenciales e importación

El JSON del repositorio no contiene secretos ni IDs locales. Configura las credenciales de modelo y memoria en n8n. `scripts/n8n_import.sh` consulta la credencial por nombre y tipo, exige exactamente una mediante `scripts/resolve_checkout_credential.js`, y compara ese ID con los nodos protegidos del workflow checkout antes de asociarla exclusivamente a `preparar_entrega_cotizacion` y `estado_entrega_cotizacion`. La importación se detiene si falta, está duplicada o no coincide exactamente. Los fixtures de regresión usan IDs sintéticos; no importan ni publican workflows.

`scripts/n8n_import.sh --update` importa el workflow de chat y conserva las credenciales existentes; luego publica el ID estable con `n8n publish:workflow`. `scripts/publish_checkout.sh --update` actualiza el contrato quote-only, conserva sus dos credenciales, publica el workflow checkout y reinicia n8n. Para reconstruir la app y checkout, Compose requiere el UID dueño de `.local/secrets`; se puede proporcionar solo al comando sin agregarlo a `.env`:

```bash
BOLETOAI_CHECKOUT_UID="$(stat -c '%u' .local/secrets)" docker compose up -d --build app checkout
bash scripts/n8n_import.sh --update
docker exec boletoai-n8n-1 n8n publish:workflow --id=b0a00000-0000-4000-8000-000000000014
BOLETOAI_CHECKOUT_UID="$(stat -c '%u' .local/secrets)" bash scripts/publish_checkout.sh --update
```

Mantén el webhook de chat accesible solo a través del proxy interno de checkout y no expongas n8n a redes externas.

## Acciones de compra históricas

El workflow `BoletoAI - Compra demo`, sus tablas, migraciones y código de PDF se conservan por compatibilidad histórica. El contrato activo de `n8n/checkout.json` solo acepta `preparar_entrega_cotizacion` y `estado_entrega_cotizacion`; la API de checkout rechaza `preparar`, `estado` y `confirmar`. No conectes herramientas de compra al agente ni importes/publiques workflows como parte de la validación.

## Verificación offline

```bash
.venv/bin/python -m unittest discover -s tests -v
bash scripts/db_test_isolated.sh
node tests/test_workflow_agent_orchestration.js
bash -n scripts/n8n_import.sh
node --check scripts/merge_n8n_workflow_credentials.js
```

Las pruebas de Telegram usan mocks; no se llama al proveedor ni se envía ningún mensaje real. Una prueba automatizada no demuestra que el bot esté configurado ni que haya ocurrido una entrega real.
