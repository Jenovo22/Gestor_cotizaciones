import os
import unittest
from contextlib import nullcontext
from datetime import datetime, timezone
from unittest.mock import Mock, patch
from uuid import uuid4

from app import checkout_api as api
from app import telegram_checkout as telegram


def quote_row(quote_id, session_id):
    return {
        "cotizacion_id": quote_id,
        "session_id": session_id,
        "cantidad": 2,
        "total_pagar": 250272,
        "vence_en": datetime(2030, 5, 7, tzinfo=timezone.utc),
        "consumida_en": None,
        "localidad": "Platea",
        "nombre_evento": "Rock de Medianoche (DEMO)",
        "fecha_hora": datetime(2030, 5, 6, 23, 0, tzinfo=timezone.utc),
    }


class QuotePdfDeliveryUnitTests(unittest.TestCase):
    def setUp(self):
        self.session_id = uuid4()
        self.quote_id = uuid4()
        self.delivery_id = uuid4()
        self.codes = ["DEMO-" + "A" * 32, "DEMO-" + "B" * 32]
        self.quote = quote_row(self.quote_id, self.session_id)
        self.body = {
            "accion": "enviar_cotizacion_telegram",
            "session_id": str(self.session_id),
            "cotizacion_id": str(self.quote_id),
            "nombre_completo": "Cliente Ficticio BoletoAI",
            "confirmacion_explicita": True,
        }
        self.db = Mock()
        self.result_db = Mock()
        self.db.execute.side_effect = [
            Mock(fetchone=Mock(return_value=self.quote)),
            Mock(fetchone=Mock(return_value=None)),
            Mock(fetchone=Mock(return_value={"delivery_id": self.delivery_id})),
            *[Mock(fetchone=Mock(return_value={"ticket_code": code})) for code in self.codes],
        ]

    @patch.object(api, "deliver_quote_pdf", return_value={"message_id": 9876})
    @patch.object(api, "render_quote_pdf", return_value=b"%PDF-demo")
    @patch.object(api, "telegram_chat_config", return_value=("123:mock-token", 1574816832))
    @patch.object(api, "connect")
    def test_valid_confirmed_quote_sends_pdf_to_configured_chat_and_returns_real_message_id(
        self, connect, chat_config, render_pdf, send_pdf,
    ):
        connect.side_effect = [nullcontext(self.db), nullcontext(self.result_db)]

        with patch.object(api.secrets, "token_hex", side_effect=["A" * 32, "B" * 32]):
            result = api.send_quote_pdf(self.body)

        self.assertEqual(result["estado"], "SENT")
        self.assertEqual(result["telegram_message_id"], 9876)
        chat_config.assert_called_once_with()
        render_pdf.assert_called_once_with(
            ticket_codes=self.codes,
            customer_name="Cliente Ficticio BoletoAI",
            event_name="Rock de Medianoche (DEMO)",
            event_date=self.quote["fecha_hora"],
            locality="Platea",
            quantity=2,
            quoted_total=250272,
        )
        send_pdf.assert_called_once_with("123:mock-token", 1574816832, b"%PDF-demo", unittest.mock.ANY)
        self.assertIn("Cliente Ficticio BoletoAI", send_pdf.call_args.args[3])
        self.assertIn("250.272 COP", send_pdf.call_args.args[3])
        self.assertEqual(self.result_db.execute.call_args.args[1], ("SENT", 9876, "SENT", self.delivery_id))
        self.assertNotIn("chat_id", self.body)
        self.assertNotIn("telefono", self.body)

    @patch.object(api, "deliver_quote_pdf", side_effect=telegram.TelegramRejected)
    @patch.object(api, "render_quote_pdf", return_value=b"%PDF-demo")
    @patch.object(api, "telegram_chat_config", return_value=("123:mock-token", 1574816832))
    @patch.object(api, "connect")
    def test_real_telegram_rejection_is_reported_as_failed(self, connect, chat_config, render_pdf, send_pdf):
        connect.side_effect = [nullcontext(self.db), nullcontext(self.result_db)]

        result = api.send_quote_pdf(self.body)

        self.assertEqual(result["estado"], "FAILED")
        self.assertEqual(result["mensaje"], "Telegram rechazó el documento.")
        self.assertEqual(self.result_db.execute.call_args.args[1], ("FAILED", None, "FAILED", self.delivery_id))
        send_pdf.assert_called_once()

    @patch.object(api, "deliver_quote_pdf", side_effect=telegram.TelegramUncertain)
    @patch.object(api, "render_quote_pdf", return_value=b"%PDF-demo")
    @patch.object(api, "telegram_chat_config", return_value=("123:mock-token", 1574816832))
    @patch.object(api, "connect")
    def test_uncertain_telegram_result_is_not_retried(self, connect, chat_config, render_pdf, send_pdf):
        connect.side_effect = [nullcontext(self.db), nullcontext(self.result_db)]

        result = api.send_quote_pdf(self.body)

        self.assertEqual(result["estado"], "UNCERTAIN")
        self.assertEqual(self.result_db.execute.call_args.args[1], ("UNCERTAIN", None, "UNCERTAIN", self.delivery_id))
        send_pdf.assert_called_once()

    @patch.object(api, "connect")
    @patch.object(api, "telegram_chat_config")
    def test_explicit_confirmation_is_required_before_config_or_database(self, chat_config, connect):
        body = {**self.body, "confirmacion_explicita": False}
        with self.assertRaisesRegex(api.CheckoutError, "confirmación explícita"):
            api.send_quote_pdf(body)
        chat_config.assert_not_called()
        connect.assert_not_called()

    @patch.object(api, "connect")
    @patch.object(api, "telegram_chat_config")
    def test_full_name_is_required_before_telegram_or_database(self, chat_config, connect):
        body = {**self.body, "nombre_completo": "Ana"}
        with self.assertRaisesRegex(api.CheckoutError, "nombre completo"):
            api.send_quote_pdf(body)
        chat_config.assert_not_called()
        connect.assert_not_called()

    @patch.object(api, "connect")
    @patch.object(api, "telegram_chat_config")
    def test_extra_destination_or_personal_fields_are_rejected(self, chat_config, connect):
        body = {**self.body, "chat_id": 1574816832}
        with self.assertRaisesRegex(api.CheckoutError, "campos permitidos"):
            api.dispatch(body)
        chat_config.assert_not_called()
        connect.assert_not_called()

    @patch.object(api, "deliver_quote_pdf")
    @patch.object(api, "render_quote_pdf")
    @patch.object(api, "telegram_chat_config", return_value=("123:mock-token", 1574816832))
    @patch.object(api, "connect")
    def test_duplicate_sent_or_uncertain_delivery_never_sends_again(
        self, connect, chat_config, render_pdf, send_pdf,
    ):
        for status in ("SENDING", "SENT", "UNCERTAIN"):
            with self.subTest(status=status):
                db = Mock()
                db.execute.side_effect = [
                    Mock(fetchone=Mock(return_value=self.quote)),
                    Mock(fetchone=Mock(return_value={"delivery_id": self.delivery_id,
                                                     "status": status, "telegram_message_id": 7654})),
                ]
                connect.return_value = nullcontext(db)
                result = api.send_quote_pdf(self.body)
                self.assertEqual(result["estado"], status)
                send_pdf.assert_not_called()
                render_pdf.assert_not_called()

    @patch.dict(os.environ, {"TELEGRAM_BOT_TOKEN": "123:mock-token", "TELEGRAM_CHAT_ID": "1574816832"})
    def test_fixed_telegram_configuration_is_parsed_without_model_destination(self):
        self.assertEqual(api.telegram_chat_config(), ("123:mock-token", 1574816832))

    @patch.dict(os.environ, {"TELEGRAM_BOT_TOKEN": "123:mock-token", "TELEGRAM_CHAT_ID": "not-a-chat"})
    def test_invalid_fixed_chat_configuration_fails_closed(self):
        with self.assertRaisesRegex(api.CheckoutError, "chat fijo"):
            api.telegram_chat_config()

    @patch.object(api, "connect")
    def test_old_link_actions_are_not_active(self, connect):
        for action in ("preparar_entrega_cotizacion", "estado_entrega_cotizacion"):
            with self.subTest(action=action), self.assertRaisesRegex(api.CheckoutError, "enlaces"):
                api.dispatch({"accion": action})
        connect.assert_not_called()


class TelegramQuoteDocumentTests(unittest.TestCase):
    @patch.object(telegram, "telegram", return_value={"message_id": 55})
    def test_send_document_uses_fixed_chat_caption_and_pdf_multipart(self, send):
        result = telegram.deliver_quote_pdf("123:mock-token", 1574816832, b"%PDF-demo", "Cotización ficticia")
        self.assertEqual(result, {"message_id": 55})
        send.assert_called_once_with("123:mock-token", "sendDocument", data={
            "chat_id": 1574816832, "caption": "Cotización ficticia",
        }, files={
            "document": ("boletoai-cotizacion-demo.pdf", b"%PDF-demo", "application/pdf"),
        })

    @patch.object(telegram, "telegram", side_effect=telegram.TelegramRejected)
    def test_send_document_does_not_retry_rejected_request(self, send):
        with self.assertRaises(telegram.TelegramRejected):
            telegram.deliver_quote_pdf("123:mock-token", 1574816832, b"%PDF-demo", "Caption")
        send.assert_called_once()


if __name__ == "__main__":
    unittest.main(verbosity=2)
