import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from streamlit.testing.v1 import AppTest

from app.webhook import send_message, ChatError
from app.chat_attestation import verify_turn


DASHBOARD = Path(__file__).resolve().parents[1] / "app" / "dashboard.py"
SIGNING_KEY = "01" * 32


class DashboardTests(unittest.TestCase):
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
    @patch("app.checkout_ui.call_checkout", return_value={"intent_id": "intent-1", "enlace": "https://t.me/MockBot?start=abcdefghijklmnopqrstuvwxyz123456", "estado": "PENDING"})
    @patch("app.webhook.send_message")
    def test_quote_delivery_button_creates_link_and_new_chat_clears_intent(self, send_message, checkout):
        send_message.return_value = {
            "status": "ok", "session_id": "session", "respuesta": "Cotización disponible.",
            "propuesta_reserva": {"cotizacion_id": "quote-123", "total_pagar": 250272, "vence_en": "2030-01-01T00:00:00Z"},
        }
        view = AppTest.from_file(str(DASHBOARD)).run()
        view.chat_input[0].set_value("Envíamela por Telegram").run()
        self.assertFalse(view.exception)
        self.assertTrue(any(button.label == "Enviar cotización por Telegram" for button in view.button))
        button = next(button for button in view.button if button.label == "Enviar cotización por Telegram")
        button.click().run()
        checkout.assert_called_once_with("test-key", "preparar_entrega_cotizacion",
                                         session_id=view.session_state["chat_session_id"], cotizacion_id="quote-123")
        self.assertTrue(view.session_state["quote_delivery_by_quote"]["quote-123"]["enlace"].startswith("https://t.me/"))
        self.assertIn("quote-123", view.session_state["quote_delivery_by_quote"])
        old_session = view.session_state["chat_session_id"]
        view.sidebar.button[0].click().run()
        self.assertNotEqual(view.session_state["chat_session_id"], old_session)
        self.assertNotIn("quote_delivery_by_quote", view.session_state)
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
