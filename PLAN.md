# Plan técnico de BoletoAI

## Arquitectura

```text
Navegador → Streamlit (8501) → webhook autenticado n8n (5678)
                                   ├─ AI Agent → OpenRouter → tools de catálogo/cotización/entrega de cotización
                                  ├─ memoria de sesión → PostgreSQL
                                  └─ herramientas acotadas → PostgreSQL BoletoAI
AI Agent → checkout autenticado → intención de cotización → /start privado → polling por tool de estado → checkout → Telegram sendMessage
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
| Alcance activo | Solo catálogo, cotización y entrega optativa de cotización. Compras, reservas, pagos, tickets y cambios de aforo quedan desactivados, con código/datos históricos preservados. |
| Credenciales | `.env` local ignorado; credenciales de proveedor/DB se configuran en n8n y no se exportan en JSON. |
| Datos personales históricos | El cifrado de compra permanece en el código legado, pero no forma parte del contrato ni flujo activo de cotizaciones. |
| Entrega de cotización | El AI Agent invoca dos HTTP tools restringidas, con acción fija y solo `cotizacion_id` del modelo; sesión de contexto validado. Checkout crea enlace solo a pedido explícito y envía después de Start privado y posterior polling desde “ya inicié”. Sin teléfono, destino o mensaje controlados por el modelo. |
| Resultado Telegram en UI | El formateador expone estado/enlace validados desde observaciones reales de tools; Streamlit solo presenta el enlace devuelto y no inicia envíos. |
| Reintento de cotización | Intención atómica por entrega. `FAILED` definitiva permite intención nueva si la cotización vive; `UNCERTAIN` no se reenvía automáticamente. |
| Claves de compra | Tras instalar requirements, generar una sola vez con `.venv/bin/python scripts/generate_personal_data_keys.py`; script no sobrescribe y guarda privada/HMAC en `.local/secrets` con permisos restringidos. Iniciar Compose como `BOLETOAI_CHECKOUT_UID="$(id -u)" docker compose up -d` para que checkout lea la clave privada montada 0600 como el propietario host. No ejecutar automáticamente ni durante pruebas de esta tarea. |
| Despliegue | Compose local, puertos enlazados a loopback; evitar `latest` y no usar configuración Codespaces. |

## Límites de seguridad

- El LLM recibe resultados acotados; sus únicas escrituras habilitadas son las cotizaciones exactas autorizadas por función SQL. No tiene acceso a reservas ni mutación de aforo.
- Checkout verifica y consume la atestación de un turno; n8n recibe solo el UUID autorizado y el mensaje, nunca el HMAC/nonce. El webhook n8n permanece local-only detrás del gateway.
- El renderer QR/PDF pertenece a la implementación histórica y no se activa en el alcance actual.
- El chat_id de Telegram se obtiene solo de un vínculo verificado; nunca del navegador.
- Credenciales, tokens y datos personales no aparecen en workflows JSON, fixtures ni evidencia.
- El workflow de compra permanece fuera del agente y sus acciones de preparación/confirmación se rechazan por contrato. No eliminar los registros históricos ni el código latente.
- La intención de entrega conserva FK compuesta a cotización/sesión, hash del token, expiración acotada y metadatos de consumo/chat/estado. Start reclama `PENDING` en transacción antes de contactar Telegram; el contenido se reconstruye desde tablas persistidas. Un timeout/resultado ambiguo queda `UNCERTAIN`.

## Verificación

- SQL: migraciones, seed repetible, permisos acotados, fixture 250272 COP, aislamiento de cotización y entrega.
- Python: pruebas unitarias, mocks de Telegram, rechazo de acciones de compra y harness PostgreSQL aislado; no simular éxito externo como integración real.
- n8n: validar conexiones AI Tool, campos cerrados y credencial en fixtures sintéticos; no importar ni publicar durante este cambio.
- Flujo: descubrimiento sin nombre de evento, cotización única explícita, intención de envío, Start privado y posterior polling; verificar expiración, replay y sesiones cruzadas sin compras ni stock writes.

## Dependencias y estado

- Instaladas: Python 3.12 y pins de `requirements.txt`; Docker/Compose; imágenes `n8nio/n8n:2.32.5` y `postgres:18.3`.
- Operativo: PostgreSQL y n8n en local; esquema inicial y catálogo sintético aplicados.
- n8n tiene credenciales PostgreSQL importadas para tools y memoria, y una credencial OpenRouter guardada; hay que asignarlas a los nodos del workflow.
- Pendiente de configurar: credencial Google Gemini (API key de Google AI Studio), validar ambas rutas de modelo y configurar token/chat de prueba Telegram.
- El motor de Python task runner dentro de la imagen n8n no está habilitado; los workflows deben usar nodos soportados o el renderer Python separado.
