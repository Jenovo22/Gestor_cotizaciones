# Dashboard BoletoAI

Desde la raíz del proyecto, genera una sola vez las claves locales ignoradas y luego inicia el dashboard y el servicio de checkout:

```bash
.venv/bin/python scripts/generate_personal_data_keys.py
BOLETOAI_CHECKOUT_UID="$(id -u)" docker compose up -d --build app checkout
```

El generador crea `.local/secrets/`; no subas esos archivos ni los imprimas. Si ya existen, no hace falta generarlos de nuevo. Aplica las migraciones con `./scripts/db_migrate.sh` cuando la base aún no esté actualizada.

Abre [localhost:8501](http://localhost:8501). Para consultas reales, termina la configuración del [workflow de n8n](../n8n/README.md) y publícalo. Compose configura la URL interna y pasa el secreto del webhook al servidor Streamlit.

El dashboard muestra las respuestas, los resultados del catálogo y el desglose de cotización que devuelve n8n. Una conversación nueva genera otro identificador y borra el historial visible de la sesión anterior. El dashboard no ofrece formularios de compra ni botones de envío: el agente de n8n orquesta cotización y entrega solicitada.

## Enviar una cotización solicitada

1. Configura Telegram solo para el despliegue autorizado; las pruebas usan mocks y no contactan el bot.
2. En el chat, pide explícitamente que se comparta una cotización persistida vigente. El agente prepara y devuelve un enlace de un solo uso.
3. Abre el enlace y pulsa **Start** en el chat privado con el bot.
4. Vuelve a BoletoAI y escribe “ya inicié”. El agente consulta el estado; checkout valida el Start y envía el resumen desde los valores persistidos.

No se solicita teléfono. El agente no controla destinatario, importe ni texto de Telegram; no afirma el envío sin estado confirmado. Compras, reservas, pagos y entrega QR/PDF están inactivos. Su código y datos históricos se conservan, pero la API rechaza las acciones de preparación/confirmación.

## Verificación local

```bash
.venv/bin/python -m unittest discover -s tests -v
bash scripts/db_test_isolated.sh
curl --fail http://localhost:8501/_stcore/health
```

Las pruebas de interfaz simulan la respuesta del webhook. El harness de PostgreSQL usa una instancia aislada; no apuntes pruebas a la base activa. Telegram se simula con mocks y no se envían mensajes reales.
