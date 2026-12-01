# Plan técnico de BoletoAI

## Arquitectura

```text
Navegador → Streamlit (8501) → webhook autenticado n8n (5678)
                                   ├─ AI Agent → OpenRouter → tools de catálogo/cotización/entrega de cotización
                                   ├─ memoria de sesión → PostgreSQL
                                   └─ herramientas acotadas → PostgreSQL BoletoAI
Streamlit dashboard → webhook n8n checkout autenticado → vista sintética de eventos/localidades
AI Agent → checkout autenticado → PDF sintético con QR únicos → Telegram sendDocument al chat fijo de demo → resultado real a Streamlit
```

Streamlit es cliente delgado y no se conecta a PostgreSQL. n8n orquesta agente, memoria, herramientas y notificaciones. PostgreSQL separa la base de metadatos de n8n de `boletoai`, que contiene el dominio. La aplicación solo utiliza datos sintéticos hasta nueva decisión.

## Decisiones vigentes

| Área | Decisión |
|---|---|
| Persistencia | PostgreSQL 18.3 en Compose; bases `n8n` y `boletoai`, roles separados. Memoria conversacional debe quedar separada del catálogo/reservas. |
| Agente | OpenRouter es el único modelo conectado al AI Agent; Gemini queda desconectado temporalmente pero se conserva con su credencial. El usuario confirmó que la nueva API key de OpenRouter ya está cargada en n8n. |
| Búsqueda | Función SQL parametrizada y vista compatible `eventos_localidades`; nunca SQL generado libremente por el LLM. |
| Permisos de herramientas | Rol de grupo `boletoai_tools` sin LOGIN; `boletoai_tools_login` solo hereda EXECUTE de búsqueda/cotización `SECURITY DEFINER` con `search_path` fijo. No tiene DML ni SELECT directo sobre las tablas. |
| Dinero | COP entero; redondeo por componente con `round(numeric)` de PostgreSQL; fórmula de SPEC. |
| Cotización | Persistida, ligada a sesión y con vigencia técnica propuesta de 15 minutos; no retiene aforo. |
| Alcance activo | Solo catálogo, cotización y entrega optativa de cotización. Compras, reservas, pagos, tickets y cambios de aforo quedan desactivados, con código/datos históricos preservados. |
| Credenciales | `.env` local ignorado; credenciales de proveedor/DB se configuran en n8n y no se exportan en JSON. |
| Datos personales históricos | El cifrado de compra permanece en el código legado, pero no forma parte del contrato ni flujo activo de cotizaciones. |
| Entrega de cotización | Un HTTP tool restringido con acción fija y cotización/nombre del modelo; sesión validada, nombre y confirmación explícita comprobados en checkout. Destino único `TELEGRAM_CHAT_ID` de `.env`; sin teléfono, deep links, polling ni destination input del modelo. |
| PDF de cotización | Un código aleatorio por entrada, QR por código, datos de la cotización persistida, nombre aportado y aviso visible de demostración/sin cobro. No representa una reserva ni una entrada válida. |
| Resultado Telegram en UI | Checkout persiste `SENDING/SENT/FAILED/UNCERTAIN` y `message_id`; el formateador y Streamlit muestran el estado real devuelto por Bot API, nunca inferido del texto del agente. |
| Reintento de cotización | Una entrega `SENT` o `UNCERTAIN` no se duplica automáticamente; un rechazo definitivo `FAILED` puede reintentarse tras nueva confirmación mientras la cotización siga vigente. |
| Dashboard de datos | Vista Streamlit solo lectura, cargada por acción HTTP `consultar_catalogo_dashboard` en n8n; checkout ejecuta una consulta fija y limita campos/filas a catálogo sintético. |
| Claves de compra | Tras instalar requirements, generar una sola vez con `.venv/bin/python scripts/generate_personal_data_keys.py`; script no sobrescribe y guarda privada/HMAC en `.local/secrets` con permisos restringidos. Iniciar Compose como `BOLETOAI_CHECKOUT_UID="$(id -u)" docker compose up -d` para que checkout lea la clave privada montada 0600 como el propietario host. No ejecutar automáticamente ni durante pruebas de esta tarea. |
| Despliegue | Compose local, puertos enlazados a loopback; evitar `latest` y no usar configuración Codespaces. |

## Límites de seguridad

- El LLM recibe resultados acotados; sus únicas escrituras habilitadas son las cotizaciones exactas autorizadas por función SQL. No tiene acceso a reservas ni mutación de aforo.
- Checkout verifica y consume la atestación de un turno; n8n recibe solo el UUID autorizado y el mensaje, nunca el HMAC/nonce. El webhook n8n permanece local-only detrás del gateway.
- El renderer QR/PDF para cotizaciones está activo solo para generar artefactos sintéticos de demostración; no crea reservas ni entradas válidas.
- El chat ID de destino se lee de `TELEGRAM_CHAT_ID` solo en checkout; no se recibe del navegador ni del LLM. Las pruebas E2E usan nombres ficticios y un chat de demostración explícitamente configurado.
- Streamlit nunca abre una conexión PostgreSQL. El dashboard de datos usa solo el webhook interno autenticado y no recibe SQL, tabla, columnas ni filtros arbitrarios del navegador.
- Credenciales, tokens y datos personales no aparecen en workflows JSON, fixtures ni evidencia.
- El workflow de compra permanece fuera del agente y sus acciones de preparación/confirmación se rechazan por contrato. No eliminar los registros históricos ni el código latente.
- La intención de entrega conserva FK compuesta a cotización/sesión, hash del token, expiración acotada y metadatos de consumo/chat/estado. Start reclama `PENDING` en transacción antes de contactar Telegram; el contenido se reconstruye desde tablas persistidas. Un timeout/resultado ambiguo queda `UNCERTAIN`.

## Verificación

- SQL: migraciones, seed repetible, permisos acotados, fixture 250272 COP, aislamiento de cotización y entrega.
- Python: pruebas unitarias, mocks de Telegram, rechazo de acciones de compra y harness PostgreSQL aislado; no simular éxito externo como integración real.
- n8n: validar conexiones AI Tool, campos cerrados y credenciales en fixtures sintéticos; workflow importado/publicado localmente con credenciales preservadas.
- Flujo: descubrimiento, cotización persistida, solicitud de nombre y confirmación, validación read-only, PDF con códigos/QR únicos, `sendDocument` directo al chat fijo y estado real en Streamlit. Sin polling, links temporales ni stock writes.

## Dependencias y estado

- Instaladas: Python 3.12 y pins de `requirements.txt`; Docker/Compose; imágenes `n8nio/n8n:2.32.5` y `postgres:18.3`.
- Operativo: PostgreSQL y n8n en local; esquema inicial y catálogo sintético aplicados.
- n8n tiene credenciales PostgreSQL, Gemini, OpenRouter y webhook guardadas; solo OpenRouter está conectado al agente por solicitud del usuario.
- Telegram usa el token existente y `TELEGRAM_CHAT_ID` fijo de `.env`; `sendMessage` y el recorrido PDF con `sendDocument` fueron confirmados por respuestas reales del Bot API.
- El motor de Python task runner dentro de la imagen n8n no está habilitado; los workflows deben usar nodos soportados o el renderer Python separado.
