# Dashboard BoletoAI

Desde la raíz del proyecto, genera una sola vez las claves locales ignoradas y luego inicia el dashboard y el servicio de checkout:

```bash
.venv/bin/python scripts/generate_personal_data_keys.py
BOLETOAI_CHECKOUT_UID="$(id -u)" docker compose up -d --build app checkout
```

El generador crea `.local/secrets/`; no subas esos archivos ni los imprimas. Si ya existen, no hace falta generarlos de nuevo. Aplica las migraciones con `./scripts/db_migrate.sh` cuando la base aún no esté actualizada.

Abre [localhost:8501](http://localhost:8501). Para consultas reales, termina la configuración del [workflow de n8n](../n8n/README.md) y publícalo. Compose configura la URL interna y pasa el secreto del webhook al servidor Streamlit.

El dashboard muestra las respuestas, los resultados del catálogo y el desglose de cotización que devuelve n8n. Una conversación nueva genera otro identificador y borra el historial visible de la sesión anterior. El formulario de compra crea su propia sesión de cotización, separada del chat.

## Comprar boletas de demostración

1. Configura `TELEGRAM_BOT_TOKEN` y `TELEGRAM_BOT_USERNAME` en el `.env` local con un bot de BotFather dedicado a BoletoAI. El bot debe usar polling, sin webhook ni otro consumidor de `getUpdates`.
2. Confirma que las claves locales ya estén generadas y que la migración esté aplicada; si hace falta, sigue el [arranque rápido](#dashboard-boletoai).
3. Si el workflow de compra aún no está publicado, ejecuta `bash scripts/publish_checkout.sh`.
4. Abre **Comprar boletas de demostración**. Elige localidad, cantidad (1 a 6) y tu propio número internacional.
5. Abre el bot y pulsa **Iniciar**. En el dashboard pulsa **Verificar Telegram** para que el bot solicite tu contacto; compártelo y vuelve a pulsar **Verificar Telegram**.
6. Ingresa nombre, apellido y cédula; confirma explícitamente la compra demo, que simula el pago y no cobra dinero ni contacta una pasarela. Tras confirmar, el servicio intenta entregar al chat privado verificado un único PDF con una página por boleta, cada una con su código y QR distinto. Si Telegram rechaza el envío, puedes reintentarlo sin volver a descontar cupos; si el resultado es incierto, no se reenvía automáticamente. La disponibilidad del flujo no demuestra que se haya realizado una entrega real.

La compra demo no cobra dinero: la confirmación acredita únicamente una compra simulada, no un pago real. El PDF marca cada boleta como demostración y no pagada; cada QR contiene únicamente su código opaco. La entrega del PDF depende de Telegram y no se afirma como completada sin evidencia del resultado. La confirmación y el envío se gestionan fuera del agente. No se guarda el número ni la cédula en claro; se guarda un hash autenticado para la comparación con el contacto y, hasta la entrega, un HMAC de cédula para validar reintentos.

## Verificación local

```bash
.venv/bin/python -m unittest discover -s tests -v
docker compose exec -T -e TEST_CHECKOUT_DATABASE=1 checkout python - < tests/test_checkout.py
curl --fail http://localhost:8501/_stcore/health
```

Las pruebas de interfaz simulan la respuesta del webhook. La prueba de compra usa PostgreSQL, revierte los datos de prueba y simula Telegram. La comprobación HTTP verifica el arranque de Streamlit.
