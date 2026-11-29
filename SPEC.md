# Especificación de BoletoAI

BoletoAI descubre eventos, prepara cotizaciones exactas y, cuando la persona lo pide, las entrega por Telegram después de que inicie el bot. El alcance activo incluye solo cotizaciones; compras, reservas y entrega de tickets están inactivas. El catálogo es sintético y nunca representa una oferta real.

## Alcance del MVP

| Incluido | Excluido |
|---|---|
| Catálogo sintético de eventos y localidades consultado desde PostgreSQL | Scraping y disponibilidad comercial real |
| Chat en español mediado por Streamlit, n8n y un LLM con herramientas | Entrenamiento de un modelo propio |
| Cotización determinista con tarifas, IVA de servicio y cupón | Cálculo autoritativo de dinero por el LLM |
| Entrega opcional de cotización persistida al chat privado que inicia el enlace | Compras, reservas, pagos, tickets QR/PDF y cualquier mutación de aforo |
| Acciones del agente acotadas a catálogo, cotización exacta e intención/estado de entrega | Pagos reales, pasarelas, reembolsos monetarios o SQL libre generado por el LLM |

## Historias y requisitos

- **HU-01 Descubrir:** la persona busca por ciudad, categoría, fechas, cantidad y presupuesto; las respuestas de disponibilidad y políticas provienen del catálogo.
- **HU-02 Grounding:** cada atributo ausente se declara desconocido; no se inventan eventos, precios, cupos ni políticas.
- **HU-03 Cotizar:** la persona recibe un desglose persistido por sesión. El cálculo usa subtotal, servicio del 12%, IVA del 19% sobre el servicio y descuento sobre el subtotal.
- **HU-04 Bloquear compras:** la interfaz y el webhook rechazan acciones de preparación/confirmación de compras; no se crean reservas ni se descuenta aforo.
- **HU-07 Compartir cotización:** la persona solicita explícitamente el envío desde una cotización persistida; el bot la envía como texto solo al chat privado que inicia el vínculo de un solo uso.

## Reglas de negocio

El código, esquema y registros históricos de compra/PDF se conservan para una posible reactivación futura; el contrato activo de checkout rechaza la preparación y confirmación de compras. No están disponibles en el dashboard ni para el agente.

El AI Agent de n8n orquesta descubrimiento, creación exacta de cotizaciones y la intención/consulta de entrega explícita. Sus dos herramientas HTTP aceptan únicamente el `cotizacion_id` actual; `session_id` proviene del contexto validado y la acción está fija en el nodo. Checkout valida titularidad/vigencia y crea un enlace de un solo uso únicamente tras una solicitud explícita; el polling ocurre cuando la persona vuelve al chat y dice “ya inicié”. Un `/start <token>` privado vincula al destinatario; checkout construye el mensaje desde datos persistidos. El modelo no proporciona teléfono, chat ID, importe ni texto. Los estados evitan reenvíos a ciegas; los resultados inciertos de Telegram no se reenvían.

1. PostgreSQL es la fuente de verdad; todos los precios son COP enteros y el LLM no calcula importes.
2. La cantidad permitida es de 1 a 6. Los eventos vencidos, cupones inválidos y cupos insuficientes no se cotizan como disponibles.
3. La consulta y la cotización pueden producir evidencia/cotizaciones, nunca una reserva.
4. El agente solo puede invocar herramientas de catálogo de lectura, cotización exacta y entrega/estado restringidos; únicamente checkout consulta Telegram y envía el texto de la cotización persistida.
5. Los datos iniciales son sintéticos, se identifican como tales y no representan disponibilidad real.
6. El repositorio docente Clase 10 inspira el patrón webhook → agente → modelo/memoria/herramientas; no se copia su agente logístico, hojas de cálculo, credenciales ni configuración Codespaces.

## Contratos principales

- Streamlit → checkout autenticado con `X-BoletoAI-Key` y turno HMAC vinculado a `session_id`, texto, timestamp y nonce. Streamlit genera el UUID en estado servidor; no acepta IDs del navegador.
- Streamlit → n8n checkout: `datos_personales_cifrados` es el único medio permitido para teléfono, nombre, apellido y cédula. La acción `confirmar` requiere `pago_demo_confirmado: true`; no se aceptan campos personales en claro. La cédula se persiste solo como HMAC temporal, borrado tras entrega exitosa.
- Checkout verifica la firma y consume el nonce en PostgreSQL antes de llamar al webhook privado de n8n. A n8n solo se reenvían `session_id`, `mensaje` y `accion`; ninguna firma o nonce entra en la ejecución n8n. El primer turno registra la sesión; nuevos turnos firmados por el mismo Streamlit la renuevan 15 minutos. La renovación no cambia la vigencia de cotizaciones ni aforo.
- Tool `consultar_catalogo_eventos`: solo lectura, filtros validados, límite de filas y orden estable.
- Tool `calcular_cotizacion_exacta`: calcula y persiste una cotización corta ligada a la sesión; nunca modifica aforo.
- Agent tools `preparar_entrega_cotizacion` and `estado_entrega_cotizacion` call authenticated checkout with a fixed action, validated session context and only the model-selected persisted quote ID. They do not accept amount, event, destination, phone or message.
- The response formatter exposes delivery state and a validated Telegram deep link only from an actual Agent tool observation; Streamlit renders the link as a dedicated Start action and never initiates delivery itself.

## Aceptación

| Criterio | Estado |
|---|---|
| Esquema y catálogo sintético; vista `eventos_localidades`; restricciones básicas | Implementado y verificado |
| Cotización del fixture de 2 Platea con VERANO10 = 250272 COP | Función y fixture verificados |
| Búsqueda parametrizada mediante función SQL; rol de tool sin lectura/escritura directa de tablas | Implementado y verificado |
| Cotización exacta persistida, ligada a sesión y sin modificar aforo | Implementado y verificado |
| Workflow con agente, OpenRouter primario, Gemini alternativo, memoria Postgres y herramientas de catálogo/cotización/entrega | Plantilla actualizada; despliegue no realizado en este cambio |
| Sesión de cotización registrada antes del agente; la atestación nunca entra en n8n | Función, proxy y pruebas aisladas implementados; despliegue local pendiente |
| Dos sesiones aisladas y memoria persistente tras reinicio | Pendiente |
| Herramientas del agente conectadas a catálogo, cotización exacta e intención/estado de entrega | Verificado en workflow offline; no hubo llamada al proveedor |
| Sin ruta post-agente que cree cotizaciones duplicadas | Verificado por contrato y grafo; una sola herramienta escribe cotizaciones |
| Start privado y posterior polling devuelven estado y envío derivado de PostgreSQL | Unitarias con mocks e integración SQL aislada; sin envío real |
| UI y API rechazan compras sin crear reservas ni mutar aforo | Verificado con pruebas UI/contrato; no hubo escritura de compra |

No marcar una aceptación como real si solo se probó con mocks o por inspección estática.
