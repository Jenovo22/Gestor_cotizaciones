# Dashboard BoletoAI

Para iniciar todo BoletoAI después de apagar el equipo, ejecuta este único comando desde la raíz del proyecto:

```bash
./scripts/start_local.sh
```

El script arranca Compose, espera PostgreSQL, aplica solo las migraciones pendientes, reconstruye los servicios de aplicación y verifica Streamlit, n8n y la configuración del chat Telegram de demostración. Calcula internamente el UID requerido para checkout y abre ambas páginas si hay escritorio gráfico; en modo headless imprime sus direcciones. No vuelve a cargar el seed ni elimina los volúmenes.

Solo si es la primera instalación y faltan las claves locales, genéralas una vez con `.venv/bin/python scripts/generate_personal_data_keys.py`. No leas, imprimas ni subas `.env` o `.local/secrets/`.

Abre [localhost:8501](http://localhost:8501). n8n queda accesible localmente en [localhost:5678](http://localhost:5678). Compose configura la URL interna y pasa el secreto del webhook al servidor Streamlit.

La vista **Chat** muestra las respuestas, evidencia y cotizaciones devueltas por n8n. La vista **Base de datos** presenta métricas, filtros por ciudad/categoría y una tabla de eventos/localidades sintéticos; consulta los datos mediante el webhook autenticado de n8n y nunca abre una conexión PostgreSQL desde Streamlit. Una conversación nueva genera otro identificador y borra el historial visible. No se ofrecen formularios de compra.

## Enviar una cotización solicitada

1. El destino de demostración se configura en `.env` mediante `TELEGRAM_CHAT_ID`; el token existente permanece secreto en la configuración del proyecto.
2. Pide en el chat que envíen una cotización vigente por Telegram. El agente solicita el nombre completo y una confirmación explícita.
3. Al confirmar, checkout genera un PDF sintético con un código y QR únicos por entrada, y lo envía al chat fijo mediante `sendDocument`.
4. Streamlit muestra el éxito solo cuando Telegram devuelve un `message_id`; también informa fallos definitivos o resultados inciertos.

No se solicita teléfono ni se usa un enlace temporal. El agente no controla el destino, el importe, los códigos QR ni el texto personalizado de Telegram. El PDF no es una entrada válida ni una reserva. No se realizan compras, reservas ni cobros.

## Verificación local

```bash
.venv/bin/python -m unittest discover -s tests -v
bash scripts/db_test_isolated.sh
curl --fail http://localhost:8501/_stcore/health
```

Las pruebas de interfaz simulan la respuesta del webhook. El harness de PostgreSQL usa una instancia aislada; no apuntes pruebas a la base activa. Telegram se simula con mocks y no se envían mensajes reales.
