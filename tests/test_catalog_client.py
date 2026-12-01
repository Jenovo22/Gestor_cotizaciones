import unittest
from unittest.mock import patch

from app.catalog_client import CatalogError, load_catalog


def catalog_row():
    return {
        "evento_id": "DEMO-001",
        "nombre_evento": "Festival Ficticio (DEMO)",
        "categoria": "conciertos",
        "ciudad": "Bogotá",
        "recinto": "Teatro Demo",
        "fecha_hora": "2030-05-06T23:00:00+00:00",
        "localidad": "Platea",
        "precio_base": 120000,
        "aforo_total": 40,
        "aforo_disponible": 12,
        "edad_minima": 0,
        "politica_reembolso": "Según términos de demostración",
        "parqueadero": False,
        "accesibilidad": None,
        "origen_datos": "sintetico",
    }


class CatalogClientTests(unittest.TestCase):
    @patch("app.catalog_client.requests.post")
    def test_uses_authenticated_fixed_read_only_action_and_validates_rows(self, post):
        post.return_value.ok = True
        post.return_value.json.return_value = {"eventos": [catalog_row()]}

        rows = load_catalog("http://n8n:5678/webhook/boletoai-compra", "service-key")

        self.assertEqual(rows, [catalog_row()])
        post.assert_called_once_with(
            "http://n8n:5678/webhook/boletoai-compra",
            headers={"X-BoletoAI-Key": "service-key"},
            json={"accion": "consultar_catalogo_dashboard"},
            timeout=(4, 30),
            allow_redirects=False,
        )

    @patch("app.catalog_client.requests.post")
    def test_rejects_live_origin_and_non_integer_cop(self, post):
        row = catalog_row()
        row["origen_datos"] = "real"
        post.return_value.ok = True
        post.return_value.json.return_value = {"eventos": [row]}
        with self.assertRaisesRegex(CatalogError, "solo muestra datos sintéticos"):
            load_catalog("http://n8n:5678/webhook/boletoai-compra", "service-key")

        row["origen_datos"] = "sintetico"
        row["precio_base"] = 120000.0
        with self.assertRaisesRegex(CatalogError, "contrato numérico"):
            load_catalog("http://n8n:5678/webhook/boletoai-compra", "service-key")

    @patch("app.catalog_client.requests.post")
    def test_rejects_non_success_or_invalid_webhook_payload(self, post):
        post.return_value.ok = False
        with self.assertRaisesRegex(CatalogError, "No se pudo consultar"):
            load_catalog("http://n8n:5678/webhook/boletoai-compra", "service-key")
        post.return_value.ok = True
        post.return_value.json.return_value = {"error": "not a catalog result"}
        with self.assertRaisesRegex(CatalogError, "respuesta de catálogo no válida"):
            load_catalog("http://n8n:5678/webhook/boletoai-compra", "service-key")


if __name__ == "__main__":
    unittest.main(verbosity=2)
