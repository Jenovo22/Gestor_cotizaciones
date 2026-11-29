import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock, patch
from uuid import UUID, uuid4

from app import checkout_api as api
from app import telegram_checkout as telegram


class QuoteDeliveryUnitTests(unittest.TestCase):
    def test_quote_summary_uses_persisted_row_and_contains_required_disclosures(self):
        expiry = datetime.now(timezone.utc) + timedelta(minutes=4)
        event_date = datetime(2030, 5, 6, 23, 0, tzinfo=timezone.utc)
        row = {
            "cantidad": 2, "codigo_cupon": "VERANO10", "subtotal": 240000,
            "tarifa_servicio": 28800, "iva_servicio": 5472, "descuento": 24000,
            "total_pagar": 250272, "vence_en": expiry, "moneda": "COP",
            "nombre_evento": "Rock de Medianoche (DEMO)", "fecha_hora": event_date,
            "ciudad": "Bogotá", "recinto": "Movistar Arena", "localidad": "Platea",
        }
        db = Mock()
        db.execute.return_value.fetchone.return_value = row
        text = api.quote_message(db, uuid4(), uuid4())
        self.assertIn("Rock de Medianoche (DEMO)", text)
        self.assertIn("Subtotal: 240.000 COP", text)
        self.assertIn("Servicio: 28.800 COP", text)
        self.assertIn("IVA del servicio: 5.472 COP", text)
        self.assertIn("Descuento: 24.000 COP", text)
        self.assertIn("Total: 250.272 COP", text)
        self.assertIn("VERANO10", text)
        self.assertIn("No reserva asientos", text)
        self.assertIn("sintéticos de demostración", text)
        self.assertIn("Colombia", text)

    @patch.object(telegram, "telegram")
    def test_send_message_uses_only_start_chat_id_and_plain_text(self, send):
        telegram.deliver_quote("mock-token", 712, "persisted quote")
        send.assert_called_once_with("mock-token", "sendMessage", data={
            "chat_id": 712, "text": "persisted quote",
        })

    @patch.object(telegram, "telegram", side_effect=telegram.TelegramRejected)
    def test_definite_send_failure_is_not_retried_by_wrapper(self, send):
        with self.assertRaises(telegram.TelegramRejected):
            telegram.deliver_quote("mock-token", 712, "text")
        send.assert_called_once()

    @patch.object(telegram, "telegram", side_effect=telegram.TelegramUncertain)
    def test_uncertain_send_is_not_retried_by_wrapper(self, send):
        with self.assertRaises(telegram.TelegramUncertain):
            telegram.deliver_quote("mock-token", 712, "text")
        send.assert_called_once()

    def test_non_private_or_mismatched_sender_start_is_ignored(self):
        db = Mock()
        api.process_update(db, "mock-token", {"message": {
            "from": {"id": 10}, "chat": {"id": 11, "type": "group"},
            "text": "/start " + "A" * 32,
        }})
        api.process_update(db, "mock-token", {"message": {
            "from": {"id": 10}, "chat": {"id": 11, "type": "private"},
            "text": "/start " + "A" * 32,
        }})
        db.execute.assert_not_called()

    @patch.object(api, "telegram")
    def test_quote_only_poll_ignores_purchase_start_and_contact(self, send):
        db = Mock()
        db.execute.return_value.fetchone.return_value = None
        sender_chat = {"from": {"id": 42}, "chat": {"id": 42, "type": "private"}}

        api.process_update(db, "mock-token", {"message": {
            **sender_chat, "text": "/start " + "B" * 32,
        }}, quote_only=True)
        api.process_update(db, "mock-token", {"message": {
            **sender_chat, "contact": {"user_id": 42, "phone_number": "12025550123"},
        }}, quote_only=True)

        self.assertEqual(db.execute.call_count, 1)  # Only the quote-token lookup ran.
        self.assertIn("quote_delivery_intents", db.execute.call_args.args[0])
        send.assert_not_called()

    @patch.object(api, "claim_quote_delivery")
    def test_valid_private_start_claims_intent_for_that_chat_only(self, claim):
        db = Mock()
        db.execute.return_value.fetchone.return_value = {
            "intent_id": "intent", "cotizacion_id": "quote", "session_id": "session",
        }
        token = "A" * 32
        api.process_update(db, "mock-token", {"message": {
            "from": {"id": 42}, "chat": {"id": 42, "type": "private"},
            "text": f"/start {token}",
        }})
        claim.assert_called_once_with(db, "mock-token", db.execute.return_value.fetchone.return_value, 42)
        self.assertIn("i.status = 'PENDING'", db.execute.call_args.args[0])
        self.assertIn("q.vence_en > now()", db.execute.call_args.args[0])

    @patch.object(api, "connect")
    @patch.object(api, "bot_config", return_value=("123:mock", "MockBot"))
    def test_intent_creation_requires_current_owned_quote_and_returns_no_phone(self, bot_config, connect):
        session_id, quote_id = str(uuid4()), str(uuid4())
        db = connect.return_value.__enter__.return_value
        db.execute.side_effect = [Mock(fetchone=Mock(return_value={"vence_en": datetime.now(timezone.utc) + timedelta(minutes=2)})),
                                  Mock(fetchone=Mock(return_value=None)),
                                  Mock(fetchone=Mock(return_value={"intent_id": uuid4(), "expires_at": datetime.now(timezone.utc) + timedelta(minutes=1)}))]
        result = api.prepare_quote_delivery({"session_id": session_id, "cotizacion_id": quote_id})
        self.assertTrue(result["enlace"].startswith("https://t.me/MockBot?start="))
        self.assertNotIn("telefono", result)
        self.assertNotIn("chat_id", result)
        self.assertNotIn("token_hash", result)
        self.assertEqual(len(result["enlace"].split("start=", 1)[1]), 32)

    @patch.object(api, "connect")
    @patch.object(api, "bot_config", return_value=("123:mock", "MockBot"))
    def test_invalid_or_expired_quote_cannot_create_intent(self, bot_config, connect):
        connect.return_value.__enter__.return_value.execute.return_value.fetchone.return_value = None
        with self.assertRaises(api.CheckoutError):
            api.prepare_quote_delivery({"session_id": str(uuid4()), "cotizacion_id": str(uuid4())})

    @patch.object(api, "poll")
    @patch.object(api, "bot_config", return_value=("123:mock", "MockBot"))
    @patch.object(api, "connect")
    def test_valid_pending_status_polls_and_returns_post_poll_state(self, connect, bot_config, poll):
        session_id, quote_id = str(uuid4()), str(uuid4())
        db = connect.return_value.__enter__.return_value
        db.execute.side_effect = [
            Mock(fetchone=Mock(return_value={"status": "PENDING", "expired": False})),
            Mock(fetchone=Mock(return_value={"status": "SENT", "expired": False})),
        ]
        result = api.quote_delivery_status({"session_id": session_id, "cotizacion_id": quote_id})
        poll.assert_called_once_with("123:mock", quote_only=True)
        self.assertEqual(result, {"estado": "SENT"})
        self.assertEqual(db.execute.call_count, 2)
        self.assertEqual(db.execute.call_args.args[1], (UUID(session_id), UUID(quote_id)))

    @patch.object(api, "poll")
    @patch.object(api, "connect")
    def test_terminal_statuses_return_without_global_poll(self, connect, poll):
        db = connect.return_value.__enter__.return_value
        for status in ("SENT", "FAILED", "UNCERTAIN", "SENDING"):
            with self.subTest(status=status):
                db.execute.return_value.fetchone.return_value = {"status": status, "expired": False}
                result = api.quote_delivery_status({"session_id": str(uuid4()), "cotizacion_id": str(uuid4())})
                self.assertEqual(result, {"estado": status})
        poll.assert_not_called()

    @patch.object(api, "poll")
    @patch.object(api, "connect")
    def test_expired_pending_status_returns_expired_without_poll(self, connect, poll):
        connect.return_value.__enter__.return_value.execute.return_value.fetchone.return_value = {
            "status": "PENDING", "expired": True,
        }
        result = api.quote_delivery_status({"session_id": str(uuid4()), "cotizacion_id": str(uuid4())})
        self.assertEqual(result, {"estado": "EXPIRED"})
        poll.assert_not_called()

    @patch.object(api, "poll")
    def test_status_rejects_invalid_quote_ids_before_polling(self, poll):
        with self.assertRaises(api.CheckoutError):
            api.quote_delivery_status({"session_id": "bad", "cotizacion_id": "bad"})
        poll.assert_not_called()

    @patch.object(api, "poll")
    @patch.object(api, "connect")
    def test_status_does_not_poll_without_owned_delivery_intent(self, connect, poll):
        connect.return_value.__enter__.return_value.execute.return_value.fetchone.return_value = None
        with self.assertRaisesRegex(api.CheckoutError, "No hay una entrega iniciada"):
            api.quote_delivery_status({"session_id": str(uuid4()), "cotizacion_id": str(uuid4())})
        poll.assert_not_called()


if __name__ == "__main__":
    unittest.main(verbosity=2)
