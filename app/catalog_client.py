"""Read-only client for the authenticated n8n catalog dashboard action."""

import requests


class CatalogError(Exception):
    """A sanitized dashboard catalog error."""


TEXT_FIELDS = (
    "evento_id", "nombre_evento", "categoria", "ciudad", "recinto",
    "fecha_hora", "localidad", "politica_reembolso", "accesibilidad", "origen_datos",
)
INTEGER_FIELDS = ("precio_base", "aforo_total", "aforo_disponible", "edad_minima")


def load_catalog(url: str, service_key: str) -> list[dict]:
    if not isinstance(url, str) or not url or not isinstance(service_key, str) or not service_key:
        raise CatalogError("El dashboard de datos no está configurado.")
    try:
        response = requests.post(
            url,
            headers={"X-BoletoAI-Key": service_key},
            json={"accion": "consultar_catalogo_dashboard"},
            timeout=(4, 30),
            allow_redirects=False,
        )
        if not response.ok:
            raise CatalogError("No se pudo consultar el catálogo de demostración en n8n.")
        payload = response.json()
    except CatalogError:
        raise
    except (requests.RequestException, ValueError):
        raise CatalogError("No se pudo conectar con el dashboard de datos.") from None

    if not isinstance(payload, dict) or not isinstance(payload.get("eventos"), list):
        raise CatalogError("n8n devolvió una respuesta de catálogo no válida.")
    if len(payload["eventos"]) > 200:
        raise CatalogError("El catálogo excedió el límite permitido.")

    rows = []
    for row in payload["eventos"]:
        if not isinstance(row, dict):
            raise CatalogError("n8n devolvió una fila de catálogo no válida.")
        safe = {key: row.get(key) for key in (*TEXT_FIELDS, *INTEGER_FIELDS, "parqueadero")}
        if any(not isinstance(safe[key], str) for key in TEXT_FIELDS if key not in ("accesibilidad",)):
            raise CatalogError("La fila de catálogo no cumple el contrato de datos.")
        if safe["accesibilidad"] is not None and not isinstance(safe["accesibilidad"], str):
            raise CatalogError("La fila de catálogo no cumple el contrato de datos.")
        if any(type(safe[key]) is not int or safe[key] < 0 for key in INTEGER_FIELDS):
            raise CatalogError("La fila de catálogo no cumple el contrato numérico.")
        if type(safe["parqueadero"]) is not bool:
            raise CatalogError("La fila de catálogo no cumple el contrato booleano.")
        if safe["origen_datos"] != "sintetico":
            raise CatalogError("El dashboard solo muestra datos sintéticos.")
        rows.append(safe)
    return rows
