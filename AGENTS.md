# Instrucciones para desarrollar BoletoAI

## Arranque local

1. Confirmá que `.env` exista; nunca lo leas, muestres, copies a workflows o agregues a Git.
2. Iniciá el stack con `./scripts/start_local.sh`; verificá que reporte servicios saludables.
3. El script aplica migraciones pendientes. Ejecutá `./scripts/db_seed.sh` solo durante el bootstrap inicial y antes de crear cotizaciones/reservas; no lo ejecutes al reiniciar.
4. Activá Python con `source .venv/bin/activate`.
5. Consultá `SPEC.md`, `PLAN.md`, `TASKS.md` y `CONTEXTO_MAESTRO_BOLETOAI.md` antes de cambiar contratos.

## Límites arquitectónicos

- Streamlit no se conecta directo a PostgreSQL: usa el webhook interno n8n.
- No conectes escritura de reservas como herramienta del AI Agent.
- Tools SQL parametrizadas; jamás ejecutar SQL libre construido por el LLM.
- No crear reservas, enviar Telegram ni contactar personas reales durante pruebas.
- No afirmar que se usó una herramienta, se confirmó una reserva o se envió un PDF sin evidencia de runtime.
- Los registros seed son sintéticos; no representan oferta real.
- Mantener `n8n/workflow.json` libre de secretos e IDs locales de credenciales.

## Cambios y validación

- Migraciones nuevas numeradas, transaccionales cuando PostgreSQL lo permita y aplicadas antes de actualizar seed/tests.
- Montos COP como enteros o `NUMERIC`; nunca `float`. Redondear cada componente explícitamente.
- Antes de modificar contrato HTTP, actualizar SPEC y pruebas de consumidor.
- Ejecutar las pruebas enfocadas de la tarea y reportar exactamente qué pasó. Diferenciar unitarias, integración simulada y validación externa real.
- No ejecutar `docker compose down -v`; conserva volúmenes de datos.
- No instalar servicios globales adicionales ni actualizar imágenes a `latest`.

## Comandos de validación

```bash
docker compose ps
./scripts/db_migrate.sh
./scripts/db_test.sh
.venv/bin/python -m unittest discover -s tests -v
```

`./scripts/db_seed.sh` puede volver a ejecutarse mientras no haya cotizaciones ni reservas. No imprimas `.env` ni valores de credenciales.
