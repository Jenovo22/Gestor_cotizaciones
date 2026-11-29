# Plan técnico de BoletoAI

## Arquitectura

```text
Navegador → Streamlit (8501) → webhook autenticado n8n (5678)
                                  ├─ AI Agent → OpenRouter
                                  ├─ memoria de sesión → PostgreSQL
                                  └─ herramientas acotadas → PostgreSQL BoletoAI
PostgreSQL → rama determinista de confirmación → outbox → n8n → renderer QR/PDF → Telegram
Streamlit → checkout autenticado → intención de cotización → /start privado → checkout → Telegram sendMessage
```

Streamlit es cliente delgado y no se conecta a PostgreSQL. n8n orquesta agente, memoria, herramientas y notificaciones. PostgreSQL separa la base de metadatos de n8n de `boletoai`, que contiene el dominio. La aplicación solo utiliza datos sintéticos hasta nueva decisión.

## Decisiones vigentes

| Área | Decisión |
|---|---|
| Persistencia | PostgreSQL 18.3 en Compose; bases `n8n` y `boletoai`, roles separados. Memoria conversacional debe quedar separada del catálogo/reservas. |
| Agente | n8n AI Agent con OpenRouter primario y Google Gemini fallback; ambos deben soportar tool calling y tener credenciales válidas. Temperatura 0 no garantiza determinismo. |
| Búsqueda | Función SQL parametrizada y vista compatible `eventos_localidades`; nunca SQL generado libremente por el LLM. |
| Permisos de herramientas | Rol de grupo `boletoai_tools` sin LOGIN; `boletoai_tools_login` solo hereda EXECUTE de búsqueda/cotización `SECURITY DEFINER` con `search_path` fijo. No tiene DML ni SELECT directo sobre las tablas. |
| Dinero | COP entero; redondeo por componente con `round(numeric)` de PostgreSQL; fórmula de SPEC. |
| Cotización | Persistida, ligada a sesión y con vigencia técnica propuesta de 15 minutos; no retiene aforo. |
| Confirmación | Rama fuera del agente; función SQL transaccional futura con bloqueo de localidad, validación y clave idempotente. |
| Credenciales | `.env` local ignorado; credenciales de proveedor/DB se configuran en n8n y no se exportan en JSON. |
| Datos personales | Streamlit cifra los campos con AES-GCM + RSA-OAEP antes de n8n; la clave privada solo está montada en checkout. Cédula nunca en claro en DB; HMAC temporal se borra tras entrega exitosa. |
| Compra demo | Simulación explícita sin cobro/proveedor; checkout exige `pago_demo_confirmado=true` y datos personales cifrados. |
| Entrega de cotización | Acciones autenticadas `preparar_entrega_cotizacion` / `estado_entrega_cotizacion`; token de un uso hasheado y limitado por expiración de la cotización. Solo `chat_id` privado del `/start` es destinatario; sin PII/teléfono, reserva o herramienta de agente. |
| Reintento de cotización | Intención atómica por entrega. `FAILED` definitiva permite intención nueva si la cotización vive; `UNCERTAIN` no se reenvía automáticamente. |
| Claves de compra | Tras instalar requirements, generar una sola vez con `.venv/bin/python scripts/generate_personal_data_keys.py`; script no sobrescribe y guarda privada/HMAC en `.local/secrets` con permisos restringidos. Iniciar Compose como `BOLETOAI_CHECKOUT_UID="$(id -u)" docker compose up -d` para que checkout lea la clave privada montada 0600 como el propietario host. No ejecutar automáticamente ni durante pruebas de esta tarea. |
| Despliegue | Compose local, puertos enlazados a loopback; evitar `latest` y no usar configuración Codespaces. |

## Límites de seguridad

- El LLM recibe únicamente resultados acotados y no tiene permisos de escritura sobre reservas.
- Checkout verifica y consume la atestación de un turno; n8n recibe solo el UUID autorizado y el mensaje, nunca el HMAC/nonce. El webhook n8n permanece local-only detrás del gateway.
- El renderer acepta un snapshot confirmado y no decide precio ni registra reservas.
- El chat_id de Telegram se obtiene solo de un vínculo verificado; nunca del navegador.
- Credenciales, tokens y datos personales no aparecen en workflows JSON, fixtures ni evidencia.
- El workflow de compra valida y reenvía solamente el sobre cifrado; no se conecta al AI Agent y deshabilita la retención de progreso/ejecuciones.
- La intención de entrega conserva FK compuesta a cotización/sesión, hash del token, expiración acotada y metadatos de consumo/chat/estado. Start reclama `PENDING` en transacción antes de contactar Telegram; el contenido se reconstruye desde tablas persistidas. Un timeout/resultado ambiguo queda `UNCERTAIN`.

## Verificación

- SQL: migraciones, seed repetible, restricciones, aislamiento de permisos, fixture 250272 COP, cupo e idempotencia.
- Python: unit tests del cliente HTTP/serialización y del render QR/PDF; no simular éxito de servicios externos como integración real.
- n8n: importar JSON sin IDs de credenciales, configurar credenciales manualmente y probar webhook de producción en local.
- E2E: dos sesiones, errores del LLM, búsqueda sin coincidencias, solicitud de reserva por chat, concurrencia del último cupo, reintento y fallo Telegram.

## Dependencias y estado

- Instaladas: Python 3.12 y pins de `requirements.txt`; Docker/Compose; imágenes `n8nio/n8n:2.32.5` y `postgres:18.3`.
- Operativo: PostgreSQL y n8n en local; esquema inicial y catálogo sintético aplicados.
- n8n tiene credenciales PostgreSQL importadas para tools y memoria, y una credencial OpenRouter guardada; hay que asignarlas a los nodos del workflow.
- Pendiente de configurar: credencial Google Gemini (API key de Google AI Studio), validar ambas rutas de modelo y configurar token/chat de prueba Telegram.
- El motor de Python task runner dentro de la imagen n8n no está habilitado; los workflows deben usar nodos soportados o el renderer Python separado.
