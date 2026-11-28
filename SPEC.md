# Especificación de BoletoAI

BoletoAI ayuda a descubrir eventos, responder con datos de catálogo y preparar cotizaciones verificables. El MVP registra **pre-reservas sin pago real** únicamente después de una confirmación explícita; no vende entradas ni garantiza admisión.

## Alcance del MVP

| Incluido | Excluido |
|---|---|
| Catálogo sintético de eventos y localidades consultado desde PostgreSQL | Scraping y disponibilidad comercial real |
| Chat en español mediado por Streamlit, n8n y un LLM con herramientas | Entrenamiento de un modelo propio |
| Cotización determinista con tarifas, IVA de servicio y cupón | Cálculo autoritativo de dinero por el LLM |
| Confirmación web explícita, pre-reserva transaccional e idempotente | Pagos, reembolsos monetarios o reserva por texto libre |
| Pase QR/PDF y entrega al chat de Telegram verificado | Envíos a destinatarios no autorizados o SMTP |

## Historias y requisitos

- **HU-01 Descubrir:** la persona busca por ciudad, categoría, fechas, cantidad y presupuesto; las respuestas de disponibilidad y políticas provienen del catálogo.
- **HU-02 Grounding:** cada atributo ausente se declara desconocido; no se inventan eventos, precios, cupos ni políticas.
- **HU-03 Cotizar:** la persona recibe un desglose persistido por sesión. El cálculo usa subtotal, servicio del 12%, IVA del 19% sobre el servicio y descuento sobre el subtotal.
- **HU-04 Bloquear escritura:** pedir “reservar” en el chat no crea reservas ni descuenta aforo.
- **HU-05 Pre-reservar:** formulario y consentimiento explícitos habilitan una transacción con revalidación, control de aforo e idempotencia; el mensaje aclara que no hubo pago.
- **HU-06 Obtener pase:** solo una pre-reserva autorizada genera el QR/PDF; Telegram se usa tras verificar el vínculo.

## Reglas de negocio

La compra demo del dashboard se confirma fuera del agente por `POST /webhook/boletoai-compra`. La API ofrece catálogo, preparación, estado y confirmación/reintento. Antes de confirmar, el bot debe verificar que el contacto propio de un chat privado coincide con el número internacional indicado. Una confirmación consume la cotización, descuenta aforo y genera un identificador QR aleatorio por boleta. Un fallo de Telegram no repite la compra.

1. PostgreSQL es la fuente de verdad; todos los precios son COP enteros y el LLM no calcula importes.
2. La cantidad permitida es de 1 a 6. Los eventos vencidos, cupones inválidos y cupos insuficientes no se cotizan como disponibles.
3. La consulta y la cotización pueden producir evidencia/cotizaciones, nunca una reserva.
4. Solo una rama determinista, separada del AI Agent, puede confirmar una pre-reserva.
5. Los datos iniciales son sintéticos, se identifican como tales y no representan disponibilidad real.
6. El repositorio docente Clase 10 inspira el patrón webhook → agente → modelo/memoria/herramientas; no se copia su agente logístico, hojas de cálculo, credenciales ni configuración Codespaces.

## Contratos principales

- Streamlit → checkout autenticado con `X-BoletoAI-Key` y turno HMAC vinculado a `session_id`, texto, timestamp y nonce. Streamlit genera el UUID en estado servidor; no acepta IDs del navegador.
- Checkout verifica la firma y consume el nonce en PostgreSQL antes de llamar al webhook privado de n8n. A n8n solo se reenvían `session_id`, `mensaje` y `accion`; ninguna firma o nonce entra en la ejecución n8n. El primer turno registra la sesión; nuevos turnos firmados por el mismo Streamlit la renuevan 15 minutos. La renovación no cambia la vigencia de cotizaciones ni aforo.
- Tool `consultar_catalogo_eventos`: solo lectura, filtros validados, límite de filas y orden estable.
- Tool `calcular_cotizacion_exacta`: calcula y persiste una cotización corta ligada a la sesión; nunca modifica aforo.
- La futura rama `confirmar_prereserva` valida consentimiento, cotización e idempotencia sin depender del texto del LLM.

## Aceptación

| Criterio | Estado |
|---|---|
| Esquema y catálogo sintético; vista `eventos_localidades`; restricciones básicas | Implementado y verificado |
| Cotización del fixture de 2 Platea con VERANO10 = 250272 COP | Función y fixture verificados |
| Búsqueda parametrizada mediante función SQL; rol de tool sin lectura/escritura directa de tablas | Implementado y verificado |
| Cotización exacta persistida, ligada a sesión y sin modificar aforo | Implementado y verificado |
| Workflow con agente, OpenRouter primario, Gemini fallback, memoria Postgres y tools acotadas | Template saneado en el repositorio; n8n activo aún conserva la versión anterior; despliegue pendiente |
| Sesión de cotización registrada antes del agente; la atestación nunca entra en n8n | Función, proxy y pruebas aisladas implementados; despliegue local pendiente |
| Dos sesiones aisladas y memoria persistente tras reinicio | Pendiente |
| Texto libre nunca escribe una reserva | Pendiente |
| Confirmación atómica, revalidación de cupo e idempotencia | Pendiente |
| PDF QR decodificable y envío a Telegram de prueba autorizado | Pendiente |

No marcar una aceptación como real si solo se probó con mocks o por inspección estática.
