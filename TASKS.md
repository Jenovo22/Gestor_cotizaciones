# Plan de trabajo

Estados basados en evidencia del entorno; no equivalen a criterios de aceptación finales.

| ID | Frente | Estado | Dependencia | Criterio de cierre | Verificación |
|---|---|---|---|---|---|
| T-01 | SDD y contrato | Completa | — | SPEC, PLAN, TASKS y AGENTS coherentes con el contexto | Revisión cruzada de documentos |
| T-02 | Infraestructura | Completa | T-01 | Compose con versiones fijas, persistencia y puertos locales | `docker compose ps`, healthcheck y `/healthz/readiness` |
| T-03 | Esquema y seed | Completa | T-01/T-02 | Migración inicial y 12 eventos sintéticos verificables | `database/tests/catalog_integrity.sql` |
| T-04 | Herramientas de datos | Completa | T-03 | Búsqueda parametrizada y cotización persistida, sin reserva | `./scripts/db_test.sh` |
| T-05 | Workflow conversacional | Completa localmente | T-04 | Webhook, validación, agente OpenRouter-only, Gemini desconectado temporalmente, memoria y respuesta JSON | Workflow activo; nueva credencial OpenRouter verificada con consulta de catálogo desde Streamlit |
| T-06 | Confirmación y outbox | En curso | T-04/T-05 | Transacción, autorización, bloqueo, idempotencia y outbox | Checkout demo implementado; prueba de integración con PostgreSQL y reintento sin doble descuento. Falta prueba de concurrencia. |
| T-07 | Streamlit | Completa localmente | T-05/T-06 | Chat, evidencia, cotización y estado de envío autenticados; sin formulario de compra activo | AppTest E2E muestra el message_id devuelto por Telegram. |
| T-08 | QR/PDF y Telegram | Completa para cotizaciones demo | T-06/T-07 | PDF de cotización con código/QR único por entrada y envío al chat fijo | sendMessage test y sendDocument E2E confirmados; purchase ticket PDF sigue inactivo. |
| T-09 | Calidad | Pendiente | T-04 a T-08 | Suite y persistencia documentadas con resultados reales | Unitarias, integración, E2E |
| T-10 | Entrega | Pendiente | T-09 | README, presentación, guion y revisión de seguridad | Arranque limpio y checklist de aceptación |
| DPP-01 | Compra demo cifrada | Implementado; pendiente verificación del padre | T-06/T-07 | Confirmación simulada sin cobro, datos personales cifrados y validación en checkout | Suite unitaria y base aislada aún por ejecutar en esta unidad |
| DPP-02 | PDF demo y envío Telegram | Implementado localmente; pendiente verificación | DPP-01 | PDF en memoria, una página/QR por boleta y entrega única con reintento seguro | Pruebas unitarias PDF/multipart; suite completa pendiente |
| TQD-01–03 | Entrega opt-in por enlaces privados | Histórico, supersedido por TQD-06 | CQS-01/CQS-02 | No forma parte del flujo activo actual | Migración/código legado conservados; sin polling/enlaces en el agente actual |
| TQD-04 | Orquestación de cotizaciones por AI Agent | Completa y desplegada | TQD-01–03 | Agente conectado a catálogo, cálculo y validación read-only de envío; HTTP sender determinista posterior | Workflow runtime y credenciales verificados |
| TQD-05 | Desactivar compras en alcance activo | Completa y desplegada | TQD-04 | Sin formulario ni acciones de preparación/confirmación; preservar código y datos históricos | UI/contract/fail-closed tests pasan; sin compra/pago/reserva |
| TQD-06 | Envío de PDF de cotización al chat Telegram fijo de demo | Completa | TQD-04/TQD-05 | Sin teléfono ni enlaces temporales; nombre y confirmación; PDF con códigos/QR únicos; estado de Bot API visible en Streamlit; sin cobros | Suite 57 tests (1 skip), DB aislada, `sendMessage` real y E2E Streamlit→n8n→checkout→`sendDocument` confirmado por message_id |
| T-11 | Dashboard de datos de demostración | Completa localmente | T-05/T-07 | Vista principal Streamlit con métricas, filtros y tabla catálogo; lectura mediada por webhook n8n; sin acceso directo a PostgreSQL | Unitarias cliente/contrato pasan; AppTest E2E mostró 12 eventos y 24 localidades sintéticos |

No se asignan responsables nominales porque el equipo no los indicó. T-02/T-03 se completaron antes de abrir este plan; T-01 y T-04 se completaron antes de T-05.
