# Dashboard BoletoAI

Desde la raíz del proyecto, inicia el dashboard y sus dependencias:

```bash
docker compose up -d --build app
```

Abre [localhost:8501](http://localhost:8501). Para consultas reales, termina la configuración del [workflow de n8n](../n8n/README.md) y publícalo. Compose configura la URL interna y pasa el secreto del webhook al servidor Streamlit.

El dashboard muestra las respuestas, los resultados del catálogo y el desglose de cotización que devuelve n8n. Una conversación nueva genera otro identificador y borra el historial visible de la sesión anterior. El formulario de compra crea su propia sesión de cotización, separada del chat.

## Comprar boletas de demostración

1. Configura `TELEGRAM_BOT_TOKEN` y `TELEGRAM_BOT_USERNAME` en el `.env` local con un bot de BotFather dedicado a BoletoAI. El bot debe usar polling, sin webhook ni otro consumidor de `getUpdates`.
2. Aplica la migración con `./scripts/db_migrate.sh`, inicia `docker compose up -d --build checkout app` y, si aún no está publicado, ejecuta `bash scripts/publish_checkout.sh`.
3. Abre **Comprar boletas de demostración**. Elige localidad, cantidad (1 a 6) y tu propio número internacional.
4. Abre el bot y pulsa **Iniciar**. En el dashboard pulsa **Verificar Telegram** para que el bot solicite tu contacto; compártelo y vuelve a pulsar **Verificar Telegram**.
5. Ingresa el titular y confirma. Telegram recibe un PNG por boleta; para dos o más, se entregan en un álbum. Si Telegram rechaza el envío, puedes reintentarlo sin volver a descontar cupos.

La compra demo no cobra dinero. La confirmación y el envío se gestionan fuera del agente. No se guarda el número en claro; se guarda un hash autenticado para la comparación con el contacto.

## Verificación local

```bash
.venv/bin/python -m unittest discover -s tests -v
docker compose exec -T -e TEST_CHECKOUT_DATABASE=1 checkout python - < tests/test_checkout.py
curl --fail http://localhost:8501/_stcore/health
```

Las pruebas de interfaz simulan la respuesta del webhook. La prueba de compra usa PostgreSQL, revierte los datos de prueba y simula Telegram. La comprobación HTTP verifica el arranque de Streamlit.
