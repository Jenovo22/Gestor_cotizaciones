import os
import tempfile
import unittest
from contextlib import nullcontext
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from app import checkout_api as api
from app import checkout_ui
from app import telegram_checkout as tg
from app.personal_data import encrypt_personal_data


class DeliveryTests(unittest.TestCase):
    @patch.object(tg, "telegram")
    def test_send_document_uses_multipart_contract(self, send):
        tg.deliver("test", 42, b"%PDF-fake")
        self.assertEqual(send.call_args.args[:2], ("test", "sendDocument"))
        self.assertEqual(send.call_args.kwargs["data"], {"chat_id": 42})
        self.assertEqual(send.call_args.kwargs["files"], {
            "document": ("boletas-demo.pdf", b"%PDF-fake", "application/pdf")
        })

    @patch.object(tg, "telegram")
    def test_document_over_limit_is_rejected_without_network_call(self, send):
        with self.assertRaises(tg.TelegramRejected):
            tg.deliver("test", 42, b"x" * (tg.MAX_DOCUMENT_BYTES + 1))
        send.assert_not_called()

    @patch.object(tg, "telegram")
    def test_document_at_decimal_limit_is_sent(self, send):
        document = b"x" * tg.MAX_DOCUMENT_BYTES
        tg.deliver("test", 42, document)
        self.assertEqual(send.call_args.kwargs["files"]["document"][1], document)

    @patch.object(tg, "telegram", side_effect=tg.TelegramUncertain)
    def test_uncertain_delivery_propagates_without_retry(self, send):
        with self.assertRaises(tg.TelegramUncertain):
            tg.deliver("test", 42, b"%PDF-fake")
        send.assert_called_once()

    @patch.object(tg, "telegram", side_effect=tg.TelegramRejected)
    def test_definite_rejection_propagates_for_safe_retry(self, send):
        with self.assertRaises(tg.TelegramRejected):
            tg.deliver("test", 42, b"%PDF-fake")
        send.assert_called_once()


@unittest.skipUnless(os.getenv("TEST_CHECKOUT_DATABASE") == "1", "requires local migrated PostgreSQL")
class CheckoutIntegrationTests(unittest.TestCase):
    @patch.object(api, "bot_config", return_value=("123:mock", "MockCheckoutBot"))
    @patch.object(api, "telegram")
    @patch.object(api, "deliver")
    def test_verified_contact_and_retry_do_not_duplicate_tickets(self, deliver, telegram, bot_config):
        temp = tempfile.TemporaryDirectory()
        try:
            root = Path(temp.name)
            key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
            public_path, private_path = root / "public.pem", root / "private.pem"
            public_path.write_bytes(key.public_key().public_bytes(serialization.Encoding.PEM,
                                                                  serialization.PublicFormat.SubjectPublicKeyInfo))
            private_path.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                                       serialization.NoEncryption()))
            fields = {"telefono": "+12025550123", "nombre": "Test", "apellido": "Buyer", "cedula": "123456789"}
            envelope = encrypt_personal_data(fields, public_path)
            with patch.dict(os.environ, {"BOLETOAI_PERSONAL_PRIVATE_KEY": str(private_path),
                                         "BOLETOAI_CEDULA_HMAC_KEY": "x" * 64}), api.connect() as db, \
                    patch.object(api, "connect", return_value=nullcontext(db)):
                item = api.dispatch({"accion": "catalogo"})["eventos"][0]
                before = item["aforo_disponible"]
                order = api.prepare({"datos_personales_cifrados": envelope, "evento_id": item["evento_id"],
                                     "localidad": item["localidad"], "cantidad": 2})
                body = {"compra": order["compra"], "acceso": order["acceso"], "pago_demo_confirmado": True,
                        "datos_personales_cifrados": envelope}
                with self.assertRaises(api.CheckoutError):
                    api.confirm(body)
                message = {"from": {"id": 42}, "chat": {"id": 42, "type": "private"}}
                start = order["enlace"].split("=", 1)[1]
                api.process_update(db, "test", {"message": {**message, "text": f"/start {start}"}})
                api.process_update(db, "test", {"message": {**message, "contact": {"user_id": 43, "phone_number": "12025550123"}}})
                with self.assertRaises(api.CheckoutError):
                    api.confirm(body)
                api.process_update(db, "test", {"message": {**message, "contact": {"user_id": 42, "phone_number": "12025550123"}}})
                deliver.side_effect = [tg.TelegramRejected(), None]
                self.assertEqual(api.confirm(body)["entrega"], "FALLIDO")
                receipt = api.confirm(body)
                self.assertEqual(receipt["entrega"], "ENVIADO")
                self.assertEqual(api.confirm(body), receipt)
                self.assertEqual(deliver.call_count, 2)
                self.assertEqual(deliver.call_args.args[1], 42)
                self.assertEqual(deliver.call_args_list[0].args[3], deliver.call_args_list[1].args[3])
                self.assertEqual(len(set(deliver.call_args.args[3])), 2)
                remaining = db.execute("SELECT aforo_disponible FROM localidades WHERE evento_id=%s AND localidad=%s",
                                       (item["evento_id"], item["localidad"])).fetchone()["aforo_disponible"]
                self.assertEqual(remaining, before - 2)
                reservation_count = db.execute("SELECT count(*) AS count FROM reservas WHERE codigo_reserva=%s",
                                               (receipt["reserva"],)).fetchone()["count"]
                self.assertEqual(reservation_count, 1)
                db.rollback()
        finally:
            temp.cleanup()


class CheckoutUiRetryTests(unittest.TestCase):
    def test_retry_button_helper_uses_same_envelope_and_confirmation(self):
        envelope = {"v": 1, "key": "wrapped", "nonce": "nonce", "data": "ciphertext"}
        order = {"compra": "purchase-id", "acceso": "purchase-access", "datos_personales_cifrados": envelope}
        with patch.object(checkout_ui, "call_checkout", return_value={"reserva": "BOL-20261128-ABCD",
                                                                          "entrega": "FALLIDO"}) as call:
            result = checkout_ui.retry_delivery("service-key", order)

        self.assertEqual(result["entrega"], "FALLIDO")
        self.assertEqual(call.call_args.kwargs["pago_demo_confirmado"], True)
        self.assertIs(call.call_args.kwargs["datos_personales_cifrados"], envelope)
        self.assertEqual(order["datos_personales_cifrados"], envelope)


class PurchaseScopeDisabledTests(unittest.TestCase):
    def test_purchase_actions_fail_closed_before_database_or_telegram(self):
        with patch.object(api, "connect") as connect, patch.object(api, "telegram") as telegram:
            for action in ("preparar", "estado", "confirmar"):
                with self.subTest(action=action), self.assertRaisesRegex(api.CheckoutError, "no están habilitadas"):
                    api.dispatch({"accion": action})
        connect.assert_not_called()
        telegram.assert_not_called()


class CatalogDashboardTests(unittest.TestCase):
    def test_dashboard_catalog_is_fixed_synthetic_read_only_query(self):
        rows = [{"evento_id": "DEMO-001", "nombre_evento": "Evento sintético",
                 "fecha_hora": datetime(2030, 1, 1, tzinfo=timezone.utc)}]
        db = unittest.mock.Mock()
        db.execute.return_value.fetchall.return_value = rows
        with patch.object(api, "connect", return_value=nullcontext(db)):
            result = api.dispatch({"accion": "consultar_catalogo_dashboard"})

        self.assertEqual(result["eventos"][0]["evento_id"], "DEMO-001")
        self.assertEqual(result["eventos"][0]["fecha_hora"], "2030-01-01T00:00:00+00:00")
        query = db.execute.call_args.args[0]
        self.assertIn("public.eventos_localidades", query)
        self.assertIn("origen_datos='sintetico'", query)
        self.assertIn("LIMIT 200", query)
        self.assertEqual(db.execute.call_args.args[1:], ())
        self.assertNotRegex(query, r"(?i)\b(insert|update|delete|drop)\b")

    @patch.object(api, "connect")
    def test_dashboard_catalog_rejects_client_supplied_filters(self, connect):
        with self.assertRaisesRegex(api.CheckoutError, "no admite filtros"):
            api.dispatch({"accion": "consultar_catalogo_dashboard", "ciudad": "Bogotá"})
        connect.assert_not_called()


class CheckoutPdfTextValidationTests(unittest.TestCase):
    def test_accented_spanish_names_are_accepted(self):
        fields = {"telefono": "+12025550123", "nombre": "José María", "apellido": "Peña-López",
                  "cedula": "123456789"}
        with patch.object(api, "decrypt_personal_data", return_value=fields):
            parsed, _, identity = api.personal_fields({"datos_personales_cifrados": {}})
        self.assertEqual(parsed["nombre"], "José María")
        self.assertEqual(identity, "123456789")

    def test_unsupported_name_is_rejected_before_reservation(self):
        fields = {"telefono": "+12025550123", "nombre": "Ana🙂", "apellido": "Pérez",
                  "cedula": "123456789"}
        body = {"pago_demo_confirmado": True, "datos_personales_cifrados": {}}
        with patch.object(api, "bot_config", return_value=("123:mock", "MockCheckoutBot")), \
                patch.object(api, "connect", return_value=nullcontext(object())), \
                patch.object(api, "authorized", return_value={"codigo_reserva": None, "vencida": False,
                                                                "chat_verificado": 42}), \
                patch.object(api, "decrypt_personal_data", return_value=fields), \
                patch.object(api, "reserve") as reserve:
            with self.assertRaisesRegex(api.CheckoutError, "no compatibles con el PDF"):
                api.confirm(body)
        reserve.assert_not_called()

    def test_unsupported_catalog_text_is_rejected_before_stock_mutation(self):
        quote = {"cantidad": 1, "evento_id": "DEMO-001", "localidad": "General", "subtotal": 100}
        item = {"nombre_evento": "Festival🙂", "fecha_hora": None, "recinto": "Teatro",
                "precio_base": 100, "aforo_disponible": 10}
        db = unittest.mock.Mock()
        db.execute.side_effect = [unittest.mock.Mock(fetchone=unittest.mock.Mock(return_value=quote)),
                                  unittest.mock.Mock(fetchone=unittest.mock.Mock(return_value=item))]
        with self.assertRaisesRegex(api.CheckoutError, "selección contiene caracteres"):
            api.reserve(db, {"cotizacion_id": "quote", "id": "purchase", "chat_verificado": 42},
                        "Ana Pérez", "hmac")
        self.assertEqual(db.execute.call_count, 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
