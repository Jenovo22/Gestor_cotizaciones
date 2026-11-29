# Plan de trabajo

Estados basados en evidencia del entorno; no equivalen a criterios de aceptación finales.

| ID | Frente | Estado | Dependencia | Criterio de cierre | Verificación |
|---|---|---|---|---|---|
| T-01 | SDD y contrato | Completa | — | SPEC, PLAN, TASKS y AGENTS coherentes con el contexto | Revisión cruzada de documentos |
| T-02 | Infraestructura | Completa | T-01 | Compose con versiones fijas, persistencia y puertos locales | `docker compose ps`, healthcheck y `/healthz/readiness` |
| T-03 | Esquema y seed | Completa | T-01/T-02 | Migración inicial y 12 eventos sintéticos verificables | `database/tests/catalog_integrity.sql` |
| T-04 | Herramientas de datos | Completa | T-03 | Búsqueda parametrizada y cotización persistida, sin reserva | `./scripts/db_test.sh` |
| T-05 | Workflow conversacional | En curso | T-04 | Webhook, validación, agente, OpenRouter primario, Gemini fallback, memoria y respuesta JSON | Template nuevo saneado; flujo activo en n8n aún debe actualizarse y asignar credenciales |
| T-06 | Confirmación y outbox | En curso | T-04/T-05 | Transacción, autorización, bloqueo, idempotencia y outbox | Checkout demo implementado; prueba de integración con PostgreSQL y reintento sin doble descuento. Falta prueba de concurrencia. |
| T-07 | Streamlit | En curso | T-05/T-06 | Chat, evidencia y propuesta autenticados; sin formulario de compra activo | CQS-01 pasa pruebas aisladas; TQD-05 oculta la compra demo. |
| T-08 | QR/PDF y Telegram | En curso | T-06/T-07 | Pase autorizado, vínculo y envío/reintento | QR PNG por boleta y envío simulado verificados; pendientes bot real y PDF. |
| T-09 | Calidad | Pendiente | T-04 a T-08 | Suite y persistencia documentadas con resultados reales | Unitarias, integración, E2E |
| T-10 | Entrega | Pendiente | T-09 | README, presentación, guion y revisión de seguridad | Arranque limpio y checklist de aceptación |
| DPP-01 | Compra demo cifrada | Implementado; pendiente verificación del padre | T-06/T-07 | Confirmación simulada sin cobro, datos personales cifrados y validación en checkout | Suite unitaria y base aislada aún por ejecutar en esta unidad |
| DPP-02 | PDF demo y envío Telegram | Implementado localmente; pendiente verificación | DPP-01 | PDF en memoria, una página/QR por boleta y entrega única con reintento seguro | Pruebas unitarias PDF/multipart; suite completa pendiente |
| TQD-01–03 | Entrega opt-in de cotización por Telegram | Implementado y verificado localmente; pendiente revisión del padre | CQS-01/CQS-02 | Intento persistido por sesión, Start privado, contenido desde DB, estado idempotente y sin teléfono | 49 unit tests passed (1 existing DB-dependent skip); isolated PostgreSQL harness passed; contract/syntax checks passed |
| TQD-04 | Orquestación de cotizaciones por AI Agent | Implementada localmente; pendiente verificación del padre | TQD-01–03 | Agente conectado a catálogo, cotización exacta y tools restringidas de entrega/estado; sin escritor duplicado | 55 unit tests (1 PostgreSQL-dependent skip); isolated DB harness; workflow/credential-merge/syntax/diff checks passed |
| TQD-05 | Desactivar compras en alcance activo | Implementada localmente; pendiente verificación del padre | TQD-04 | Sin formulario ni acciones de preparación/confirmación; preservar código y datos históricos | UI/contract/fail-closed tests pass; no live deployment |

No se asignan responsables nominales porque el equipo no los indicó. T-02/T-03 se completaron antes de abrir este plan; T-01 y T-04 se completaron antes de T-05.
