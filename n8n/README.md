# Workflow de BoletoAI

## Importar

### Compra demo (instalación o actualización explícita)

El workflow `BoletoAI - Compra demo` permanece inactivo en el template. Para instalarlo por primera vez, ejecutá:

```bash
bash scripts/publish_checkout.sh
```

Si ya existe y querés reemplazar su definición desde `n8n/checkout.json`, solicitá la actualización expresamente:

```bash
bash scripts/publish_checkout.sh --update
```

El modo predeterminado rechaza un workflow existente; `--update` solo acepta el ID estable `BoletoAIDemoCheckout` y rechaza un workflow homónimo con otro ID. El publicador requiere exactamente una credencial `BoletoAI Webhook Header` de tipo `httpHeaderAuth`. Al actualizar, cada uno de los dos nodos protegidos debe tener ese nombre y el ID actual resuelto; cualquier diferencia detiene la operación. Las credenciales se asignan solo a `Webhook compra demo` y `Servicio de compra`. El JSON versionado no contiene credenciales; nunca se vinculan a nodos Code. Los helpers y sus regresiones usan fixtures sintéticos y no acceden a la base activa.

La actualización local se completó correctamente con `--update`: el workflow de checkout conserva su ID estable, quedó activo y sus credenciales existentes se preservaron. La lectura posterior confirmó los workflows activos y las credenciales asociadas a los nodos protegidos. La aplicación y n8n responden correctamente en sus endpoints de salud. No se ejecutó ninguna operación real de pago ni se envió un mensaje o documento real por Telegram; la entrega de boletas no se probó en vivo.

Desde la raíz del proyecto, ejecutá:

```bash
./scripts/n8n_import.sh
```

El importador no reemplaza un workflow del mismo nombre y n8n lo deja inactivo. Abrí `http://localhost:5678`, seleccioná **BoletoAI - Consulta y cotización** y asigná las credenciales requeridas:

| Nodo | Credencial | Configuración |
|---|---|---|
| OpenRouter Chat Model | `OpenRouter account` | Credencial ya guardada en n8n; seleccionala en el nodo. El modelo inicial es `nvidia/nemotron-3.5-super-vl:free`; si ya no aparece o no ofrece tool calling, elegí un modelo disponible para tu cuenta que sí soporte herramientas. |
| Google Gemini Chat Model - Fallback | Google Gemini(PaLM) API | Creá una credencial en [Google AI Studio](https://aistudio.google.com/apikey) y asignala al nodo. El modelo inicial es `models/gemini-2.5-flash`; n8n muestra los modelos disponibles para esa credencial. |
| Postgres Chat Memory | `BoletoAI Chat Memory PostgreSQL` | Credencial ya importada. Host `postgres`, puerto `5432`, base `n8n`, usuario `n8n_user`; la tabla `n8n_chat_histories` queda separada de las tablas BoletoAI. |
| Ambos Postgres Tool | `BoletoAI PostgreSQL Tools` | Credencial existente. Host `postgres`, puerto `5432`, base `boletoai`, usuario `boletoai_tools_login`. Ejecuta las funciones acotadas de catálogo y cotización. |

OpenRouter queda como modelo primario y Gemini como fallback del mismo agente. El fallback opera ante errores del modelo primario; asigná y guardá credenciales válidas en ambos nodos. La instancia tiene guardada la credencial OpenRouter, pero todavía no se verificó con una llamada al proveedor ni existe una credencial Gemini.

### Sesión del chat y actualización del flujo (CQS-01)

El gateway de sesión firmada ya está desplegado en la instancia local: el dashboard envía cada turno a `checkout:/chat`; checkout verifica y consume la prueba en PostgreSQL y a n8n solo reenvía `session_id`, el mensaje y la acción. **No importes ni publiques un flujo que vuelva a enviar `attestation`, nonce o timestamp a n8n.**

Verifica la migración y el límite de confianza antes de actualizar:

```bash
bash scripts/db_test_isolated.sh
.venv/bin/python -m unittest discover -s tests -v
```

El flujo n8n no tiene autenticación propia porque su ruta solo se consume a través del gateway local de checkout; el puerto `5678` debe seguir enlazado a loopback y nunca publicarse a una red externa. `bash scripts/n8n_import.sh --update` conserva las credenciales por nombre de nodo y el helper asigna el vínculo PostgreSQL ya existente a los nodos deterministas nuevos; no guarda IDs ni secretos en el JSON del repositorio. La importación desactiva el workflow: publícalo explícitamente y reiniciá n8n para aplicar cambios. No modifiques el workflow de compra.

### Cotización determinista (CQS-02)

La cotización no depende de que el modelo decida invocar una herramienta. Tras la respuesta del agente, el workflow compara los nombres explícitos del mensaje con el catálogo (hasta 50 filas) y solo calcula si encuentra un evento y una localidad únicos y una cantidad explícita de 1 a 6. Para eventos con sufijo descriptivo entre paréntesis, como `Risas a 2.150 Metros (DEMO)`, también acepta el nombre base `Risas a 2.150 Metros` si identifica un solo evento; si varios eventos comparten esa base, solicita una aclaración. El resto de las coincidencias sigue siendo exacto, sin aproximaciones. Si faltan datos o hay varias coincidencias, pide precisión; no elige por la persona. El cálculo usa `calcular_cotizacion_exacta`, no reserva cupos ni envía Telegram. La consulta es deliberadamente conservadora: si no encuentra el evento entre las primeras 50 filas disponibles, no cotiza. Como la ruta determinista corre después del agente, un fallo del proveedor del modelo también detiene el turno.

Las consultas abiertas o filtradas del catálogo, como ciudad o categoría, muestran los resultados sin exigir un nombre de evento. La aclaración de datos se conserva para solicitudes de cotización incompletas.

El catálogo contiene nombres descriptivos sintéticos de demostración, por ejemplo `Rock de Medianoche (DEMO)`. Las consultas abiertas muestran esos nombres junto con fecha, ciudad y recinto en la evidencia del catálogo que consume el dashboard. Los identificadores `DEMO-00x` se conservan como claves internas estables para cotizaciones y reservas; no son nombres para mostrar ni representan eventos reales. La etiqueta `(DEMO)` permanece visible para evitar confundir la oferta sembrada con eventos reales.

Este ajuste está desplegado en la instancia local. Probá en `http://localhost:8501` con `¿Qué eventos hay disponibles?` o `¿Qué conciertos hay en Bogotá?`; no hice una llamada nueva al proveedor después del cambio.

La plantilla con alias de nombre base se importó y publicó en la instancia local; ambos nodos Postgres deterministas quedaron asociados a la credencial existente. Streamlit está disponible en `http://localhost:8501` y el editor n8n en `http://localhost:5678`. Tras redeplegar el alias, una prueba en caliente autorizada devolvió una cotización para `Risas a 2.150 Metros (DEMO)`, localidad `General`, 2 entradas, por `79.996 COP`; `reserva_confirmada` fue `null`. No se pagó, reservó ni envió nada por Telegram.

Para revertir tras un despliegue, restaura Streamlit y el chat juntos. La migración `006` es aditiva: no borres sesiones ni cotizaciones.

Las credenciales no se incluyen en `workflow.json`. No pegues claves en el workflow ni en el prompt. La cuenta de OpenRouter y los modelos gratuitos disponibles dependen del proveedor; no se puede afirmar que una llamada externa funcionó hasta probarla con la credencial configurada.

## Contrato y límites

- Streamlit envía el turno firmado a `checkout:/chat`. Checkout verifica la firma y consume el nonce antes de reenviar `session_id`, `mensaje` y `accion` al webhook interno de n8n. **No reenvía firma, nonce ni prueba de sesión**.
- El webhook n8n no valida la firma: solo recibe chat ya autorizado desde la red local de Compose. Mantén el puerto 5678 enlazado a loopback; no publiques n8n ni expongas el webhook a una red externa.
- El cuerpo recibido por n8n usa `session_id`, `mensaje` y `accion: "chat"`. La verificación de titularidad se realiza en checkout/PostgreSQL antes de iniciar la ejecución del agente.
- `confirmar_prereserva` devuelve `RESERVATION_FLOW_NOT_READY`: esa rama se habilitará en T-06, fuera del AI Agent.
- Antes del agente, checkout verifica HMAC/timestamp/nonce y PostgreSQL consume el nonce, registra el UUID del chat en el primer turno o renueva el mismo chat por 15 minutos. No renueva cotizaciones. Un UUID de compra o una prueba vencida/reutilizada recibe `403`; un fallo de autorización de PostgreSQL devuelve `503`. Solo el UUID autorizado y el mensaje pasan al agente.
- El flujo permanece inactivo hasta asignar credenciales y validar una ejecución de chat/catálogo en local. No actives el envío de Telegram desde este workflow.

La memoria usa Postgres Chat Memory de n8n; búsquedas y cotizaciones usan exclusivamente las funciones parametrizadas `consultar_catalogo_eventos` y `calcular_cotizacion_exacta`.

### Entrega explícita de cotización por Telegram (TQD-01–03)

El mismo webhook autenticado permite `preparar_entrega_cotizacion` y `estado_entrega_cotizacion`, con cuerpo cerrado `{accion, session_id, cotizacion_id}`. Estas operaciones se despachan directamente a checkout y nunca al AI Agent. PostgreSQL valida sesión propietaria y expiración; `quote_delivery_intents` conserva hash del token y estado, con expiración limitada a `cotizaciones.vence_en`. La respuesta de preparación incluye el deep link privado. La persona debe abrirlo y pulsar Iniciar; solo un `/start` en chat privado con remitente igual al `chat_id` puede iniciar el envío.

Checkout genera el texto usando únicamente la cotización y evento persistidos y envía `sendMessage` al chat recibido en Start. No se pide teléfono, no se acepta destinatario del cliente, y no hay reserva, compra, pago ni mutación de aforo. El botón de estado activa el polling y muestra solo un estado sanitizado. Rechazo definido queda `FAILED` y permite una nueva intención mientras la cotización siga vigente; éxito (`SENT`) y resultado ambiguo (`UNCERTAIN`) no se reintentan automáticamente. Este flujo quedó publicado en la instancia local; las pruebas automatizadas usan Telegram mock y no se hizo un envío real.
