import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from streamlit.testing.v1 import AppTest

from app.webhook import send_message, ChatError
from app.chat_attestation import verify_turn
from app.catalog_client import CatalogError


DASHBOARD = Path(__file__).resolve().parents[1] / "app" / "dashboard.py"
SIGNING_KEY = "01" * 32


class DashboardTests(unittest.TestCase):
    @patch.dict("os.environ", {"N8N_WEBHOOK_SECRET": "test-key", "BOLETOAI_CHAT_SIGNING_KEY": SIGNING_KEY,
                                "BOLETOAI_CHECKOUT_URL": "http://n8n:5678/webhook/boletoai-compra"})
    @patch("app.catalog_client.load_catalog")
    def test_database_dashboard_fetches_synthetic_rows_via_n8n_and_displays_summary(self, load_catalog):
        load_catalog.return_value = [{
            "evento_id": "DEMO-001", "nombre_evento": "Festival Ficticio (DEMO)",
            "categoria": "conciertos", "ciudad": "Bogotá", "recinto": "Teatro Demo",
            "fecha_hora": "2030-05-06T23:00:00+00:00", "localidad": "Platea",
            "precio_base": 120000, "aforo_total": 40, "aforo_disponible": 12,
            "edad_minima": 0, "politica_reembolso": "Según términos de demostración",
            "parqueadero": False, "accesibilidad": None, "origen_datos": "sintetico",
        }]
        view = AppTest.from_file(str(DASHBOARD)).run()
        view.radio[0].set_value("Base de datos").run()

        self.assertFalse(view.exception)
        load_catalog.assert_called_once_with("http://n8n:5678/webhook/boletoai-compra", "test-key")
        self.assertIn("Eventos", [metric.label for metric in view.metric])
        display = view.dataframe[0].value.to_string()
        self.assertIn("Festival Ficticio (DEMO)", display)
        self.assertIn("120.000 COP", display)
        self.assertTrue(any("Cupos disponibles" == metric.label for metric in view.metric))

    @patch("app.catalog_client.load_catalog", side_effect=CatalogError("n8n no disponible"))
    @patch.dict("os.environ", {"N8N_WEBHOOK_SECRET": "test-key", "BOLETOAI_CHAT_SIGNING_KEY": SIGNING_KEY,
                                "BOLETOAI_CHECKOUT_URL": "http://n8n:5678/webhook/boletoai-compra"})
    def test_database_dashboard_displays_catalog_client_error(self, load_catalog):
        view = AppTest.from_file(str(DASHBOARD)).run()
        view.radio[0].set_value("Base de datos").run()

        self.assertFalse(view.exception)
        self.assertTrue(any("n8n no disponible" in element.value for element in view.error))
        load_catalog.assert_called_once()

    @patch.dict("os.environ", {"N8N_WEBHOOK_SECRET": "test-key", "BOLETOAI_CHAT_SIGNING_KEY": SIGNING_KEY})
    @patch("app.webhook.requests.post")
    def test_chat_retries_explicitly_and_isolates_new_conversation(self, post):
        def reply(*args, **kwargs):
            response = post.return_value
            response.status_code = 503 if post.call_count == 1 else 200
            response.json.return_value = {
                "status": "ok", "session_id": kwargs["json"]["session_id"],
                "respuesta": "Hay cupos en Platea.",
                "propuesta_reserva": {"cotizacion_id": "quote-123", "total_pagar": 250272, "lista_para_confirmar": True},
                "evidencia_grounding": {"fuente": "eventos_localidades", "registros_consultados": [
                    {"evento_id": "DEMO-001", "nombre_evento": "Rock de Medianoche (DEMO)", "fecha_hora": "2030-01-01T00:00:00Z", "ciudad": "Bogotá", "recinto": "Teatro", "localidad": "Platea", "aforo_disponible": 60, "precio_base": 120000},
                ]},
            }
            return response

        post.side_effect = reply
        view = AppTest.from_file(str(DASHBOARD)).run()
        chat_id = view.session_state["chat_session_id"]
        view.chat_input[0].set_value("¿Hay cupos?").run()
        self.assertFalse(view.exception)
        self.assertTrue(view.error)
        view.run()
        self.assertEqual(post.call_count, 1)

        next(button for button in view.button if button.label == "Reintentar consulta").click().run()
        self.assertFalse(view.exception)
        self.assertEqual(post.call_count, 2)
        self.assertEqual(post.call_args.kwargs["json"]["session_id"], chat_id)
        first, second = [call.kwargs["json"] for call in post.call_args_list]
        for call, body in zip(post.call_args_list, (first, second)):
            self.assertEqual(set(call.kwargs["headers"]), {"X-BoletoAI-Key"})
            self.assertEqual(set(body), {"session_id", "mensaje", "accion", "nonce", "timestamp", "attestation"})
            self.assertEqual(str(verify_turn(bytes.fromhex(SIGNING_KEY), body)[0]), chat_id)
        self.assertNotEqual(first["nonce"], second["nonce"])
        self.assertNotEqual(first["attestation"], second["attestation"])
        self.assertIn("Total: 250.272 COP", [item.value for item in view.text])
        self.assertIn("Precio base: 120.000 COP", [item.value for item in view.text])
        self.assertIn("Rock de Medianoche (DEMO)", [item.value for item in view.text])
        self.assertNotIn("DEMO-001", [item.value for item in view.text])
        self.assertTrue(view.info)
        view.sidebar.button[0].click().run()
        self.assertFalse(view.chat_message)
        self.assertNotEqual(view.session_state["chat_session_id"], chat_id)
        self.assertEqual(post.call_count, 2)

    @patch.dict("os.environ", {"N8N_WEBHOOK_SECRET": "test-key", "BOLETOAI_CHAT_SIGNING_KEY": SIGNING_KEY})
    def test_purchase_form_and_dashboard_quote_delivery_controls_are_hidden(self):
        view = AppTest.from_file(str(DASHBOARD)).run()
        self.assertFalse(view.exception)
        source = DASHBOARD.read_text(encoding="utf-8")
        self.assertNotIn("render_checkout", source)
        self.assertNotIn("render_quote_delivery", source)
        self.assertIn('data.get("resultado_envio_cotizacion")', source)
        self.assertIn('st.success(f"Telegram confirmó el envío del PDF', source)
        self.assertNotIn("link_button", source)
        labels = [button.label for button in view.button]
        self.assertFalse(any("comprar" in label.lower() or "telegram" in label.lower() for label in labels))

    @patch.dict("os.environ", {"N8N_WEBHOOK_SECRET": "test-key", "BOLETOAI_CHAT_SIGNING_KEY": SIGNING_KEY})
    @patch("app.webhook.requests.post")
    def test_success_status_comes_from_telegram_message_id_in_webhook_response(self, post):
        post.return_value.status_code = 200
        post.return_value.json.return_value = {
            "status": "ok",
            "session_id": None,
            "respuesta": "PDF enviado.",
        }

        view = AppTest.from_file(str(DASHBOARD)).run()
        session_id = view.session_state["chat_session_id"]
        post.return_value.json.return_value["session_id"] = session_id
        post.return_value.json.return_value["resultado_envio_cotizacion"] = {
            "estado": "SENT", "telegram_message_id": 9876,
        }
        view.chat_input[0].set_value("Envía el PDF").run()

        self.assertFalse(view.exception)
        self.assertTrue(any("Telegram confirmó" in item.value for item in view.success))
        self.assertTrue(any("9876" in item.value for item in view.success))
    @patch("app.webhook.requests.post")
    def test_client_rejects_response_from_another_session(self, post):
        post.return_value.status_code = 200
        post.return_value.json.return_value = {
            "status": "ok", "session_id": "another", "respuesta": "Private response",
        }
        with self.assertRaises(ChatError):
            send_message("http://n8n:5678/webhook/boletoai-agente", "test-key", str(uuid4()), bytes(32), "Hola")
        self.assertFalse(post.call_args.kwargs["allow_redirects"])

    @patch("app.webhook.requests.post")
    def test_client_distinguishes_session_rejection_from_header_auth(self, post):
        response = post.return_value
        response.status_code = 403
        args = ("http://n8n:5678/webhook/boletoai-agente", "test-key", str(uuid4()), bytes(32), "Hola")
        response.json.return_value = {"error": {"codigo": "FORBIDDEN"}}
        with self.assertRaisesRegex(ChatError, "conversación nueva"):
            send_message(*args)
        response.json.side_effect = ValueError()
        with self.assertRaisesRegex(ChatError, "configuración del webhook"):
            send_message(*args)
