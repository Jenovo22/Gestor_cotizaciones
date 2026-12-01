# Especificación de BoletoAI

BoletoAI descubre eventos y prepara cotizaciones exactas. Si la persona solicita compartir una cotización, el agente pide su nombre completo y confirmación explícita; checkout genera un PDF de demostración con códigos QR únicos y lo envía al chat Telegram fijo configurado para la demo. No se piden teléfonos, no se usan enlaces temporales ni se requiere que el cliente inicie un bot. Compras, reservas, pagos y entradas siguen inactivos. El catálogo y el PDF son sintéticos y no representan oferta comercial ni entradas válidas.

## Alcance del MVP

| Incluido | Excluido |
|---|---|
| Catálogo sintético de eventos y localidades consultado desde PostgreSQL | Scraping y disponibilidad comercial real |
| Chat en español mediado por Streamlit, n8n y un LLM con herramientas | Entrenamiento de un modelo propio |
| Cotización determinista con tarifas, IVA de servicio y cupón | Cálculo autoritativo de dinero por el LLM |
| Dashboard de solo lectura en Streamlit para visualizar eventos/localidades sintéticos vía webhook interno n8n | Conexión directa de Streamlit a PostgreSQL; vistas con PII, tokens o historial de otras sesiones |
| Envío optativo de PDF de cotización al chat Telegram fijo de demostración; nombre aportado por el cliente, confirmación explícita y QR únicos de demostración | Compras, reservas, pagos, entradas, contacto telefónico, chat binding y mutaciones de aforo |
| Acciones del agente acotadas a catálogo, cotización exacta e intención/estado de entrega | Pagos reales, pasarelas, reembolsos monetarios o SQL libre generado por el LLM |

## Historias y requisitos

- **HU-01 Descubrir:** la persona busca por ciudad, categoría, fechas, cantidad y presupuesto; las respuestas de disponibilidad y políticas provienen del catálogo.
- **HU-02 Grounding:** cada atributo ausente se declara desconocido; no se inventan eventos, precios, cupos ni políticas.
- **HU-03 Cotizar:** la persona recibe un desglose persistido por sesión. El cálculo usa subtotal, servicio del 12%, IVA del 19% sobre el servicio y descuento sobre el subtotal.
- **HU-04 Bloquear compras:** la interfaz y el webhook rechazan acciones de preparación/confirmación de compras; no se crean reservas ni se descuenta aforo.
- **HU-07 Compartir cotización:** después de consultar una cotización vigente, la persona pide compartirla; el agente solicita nombre completo y confirmación explícita. Checkout renderiza un PDF con el nombre, evento, fecha, localidad, cantidad, valor cotizado, código único y QR por entrada, y lo envía al chat fijo de demostración. Streamlit muestra el resultado devuelto por Telegram.

## Reglas de negocio

El código, esquema y registros históricos de compra/PDF se conservan para una posible reactivación futura; el contrato activo de checkout rechaza la preparación y confirmación de compras. No están disponibles en el dashboard ni para el agente.

El AI Agent de n8n orquesta descubrimiento, creación exacta de cotizaciones y envío explícito. Su herramienta de envío recibe únicamente `cotizacion_id` y `nombre_completo`; `session_id` proviene del contexto validado, el destino se lee de `TELEGRAM_CHAT_ID` en el servidor y la acción está fija en el nodo. Checkout vuelve a validar titularidad/vigencia y requiere una confirmación reconocible en el turno actual antes de crear PDF o contactar Telegram. No se solicitan teléfonos, ni se generan deep links ni se hace polling para vincular chats. El modelo no proporciona destinatario, importe, códigos o texto del archivo. El estado de Streamlit y la respuesta al agente se derivan del `message_id` o error real de Telegram. Los resultados inciertos no se reenvían automáticamente.

1. PostgreSQL es la fuente de verdad; todos los precios son COP enteros y el LLM no calcula importes.
2. La cantidad permitida es de 1 a 6. Los eventos vencidos, cupones inválidos y cupos insuficientes no se cotizan como disponibles.
3. La consulta y la cotización pueden producir evidencia/cotizaciones, nunca una reserva.
4. El agente solo puede invocar herramientas de catálogo de lectura, cotización exacta y envío de cotización restringido; solo checkout accede al token/chat configurados, renderiza el PDF y llama a Telegram `sendDocument`.
5. El chat de destino es una configuración fija del servidor para la demostración; nunca procede del modelo ni del navegador. Los nombres de prueba deben ser ficticios.
6. Los datos iniciales son sintéticos, se identifican como tales y no representan disponibilidad real.
7. El repositorio docente Clase 10 inspira el patrón webhook → agente → modelo/memoria/herramientas; no se copia su agente logístico, hojas de cálculo, credenciales ni configuración Codespaces.

## Contratos principales

- Streamlit → checkout autenticado con `X-BoletoAI-Key` y turno HMAC vinculado a `session_id`, texto, timestamp y nonce. Streamlit genera el UUID en estado servidor; no acepta IDs del navegador.
- Streamlit → webhook n8n de checkout autenticado con acción fija `consultar_catalogo_dashboard`, sin filtros suministrados por el navegador y con salida acotada a columnas sintéticas de eventos/localidades.
- Streamlit → n8n checkout: `datos_personales_cifrados` es el único medio permitido para teléfono, nombre, apellido y cédula. La acción `confirmar` requiere `pago_demo_confirmado: true`; no se aceptan campos personales en claro. La cédula se persiste solo como HMAC temporal, borrado tras entrega exitosa.
- Checkout verifica la firma y consume el nonce en PostgreSQL antes de llamar al webhook privado de n8n. A n8n solo se reenvían `session_id`, `mensaje` y `accion`; ninguna firma o nonce entra en la ejecución n8n. El primer turno registra la sesión; nuevos turnos firmados por el mismo Streamlit la renuevan 15 minutos. La renovación no cambia la vigencia de cotizaciones ni aforo.
- Tool `consultar_catalogo_eventos`: solo lectura, filtros validados, límite de filas y orden estable.
- Tool `calcular_cotizacion_exacta`: calcula y persiste una cotización corta ligada a la sesión; nunca modifica aforo.
- Agent tool `enviar_cotizacion_telegram` calls authenticated checkout with a fixed action, validated session context, model-provided `cotizacion_id` and `nombre_completo`, and a deterministic explicit-confirmation flag from the current user turn. It does not accept destination, phone, amount, code or message content.
- The response formatter exposes `ENVIADO`, `FALLIDO` or `INCIERTO` and Telegram `message_id` only from the real tool observation. Streamlit reports the confirmed outcome; it never reports success from model prose alone.

## Aceptación

| Criterio | Estado |
|---|---|
| Esquema y catálogo sintético; vista `eventos_localidades`; restricciones básicas | Implementado y verificado |
| Cotización del fixture de 2 Platea con VERANO10 = 250272 COP | Función y fixture verificados |
| Búsqueda parametrizada mediante función SQL; rol de tool sin lectura/escritura directa de tablas | Implementado y verificado |
| Cotización exacta persistida, ligada a sesión y sin modificar aforo | Implementado y verificado |
| Workflow con agente OpenRouter-only, Gemini desconectado temporalmente, memoria Postgres y herramientas de catálogo/cotización/validación de envío | Desplegado localmente; consulta de catálogo en Streamlit verificada con la nueva API key; Telegram E2E previo completado |
| Sesión de cotización registrada antes del agente; la atestación nunca entra en n8n | Función, proxy, pruebas aisladas y despliegue local verificados |
| Dos sesiones aisladas y memoria persistente tras reinicio | Pendiente |
| Herramientas del agente conectadas a catálogo, cotización exacta y validación de envío PDF | Verificado offline y en el workflow desplegado; E2E realizado |
| Sin ruta post-agente que cree cotizaciones duplicadas | Verificado por contrato y grafo; una sola herramienta escribe cotizaciones |
| Nombre y confirmación explícita producen PDF sintético enviado al chat fijo; Streamlit refleja resultado real de Bot API | Verificado E2E con nombre ficticio; Telegram `sendDocument` devolvió `message_id` y Streamlit lo mostró |
| UI y API rechazan compras sin crear reservas ni mutar aforo | Verificado con pruebas UI/contrato; no hubo escritura de compra |
| Envío de PDF de cotización a chat fijo, con nombre y confirmación, QR únicos y resultado Telegram real visible en Streamlit | Completo: `sendMessage` y `sendDocument` aceptados por Telegram; Streamlit mostró `message_id` real |
| Dashboard Streamlit muestra resumen/filtros/tabla de eventos y localidades vía n8n autenticado, sin conexión directa a PostgreSQL | Implementado y comprobado en AppTest E2E: 12 eventos, 24 localidades |

No marcar una aceptación como real si solo se probó con mocks o por inspección estática.
