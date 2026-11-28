import json
import os
import unittest
from contextlib import nullcontext
from unittest.mock import patch

from app import checkout_api as api
from app import telegram_checkout as tg


class DeliveryTests(unittest.TestCase):
    @patch.object(tg, "telegram")
    def test_album_has_one_distinct_png_per_ticket(self, send):
        tg.deliver("test", 42, "DEMO", ["code-1", "code-2", "code-3"])
        self.assertEqual(send.call_args.args[1], "sendMediaGroup")
        files = send.call_args.kwargs["files"]
        media = json.loads(send.call_args.kwargs["data"]["media"])
        self.assertEqual([item["media"] for item in media], ["attach://qr1", "attach://qr2", "attach://qr3"])
        self.assertEqual(len({value[1] for value in files.values()}), 3)
        self.assertTrue(all(value[1].startswith(b"\x89PNG\r\n\x1a\n") for value in files.values()))

    @patch.object(tg, "telegram")
    def test_single_ticket_uses_send_photo(self, send):
        tg.deliver("test", 42, "DEMO", ["single"])
        self.assertEqual(send.call_args.args[1], "sendPhoto")
        self.assertEqual(list(send.call_args.kwargs["files"]), ["photo"])


@unittest.skipUnless(os.getenv("TEST_CHECKOUT_DATABASE") == "1", "requires local migrated PostgreSQL")
class CheckoutIntegrationTests(unittest.TestCase):
    @patch.object(api, "bot_config", return_value=("123:mock", "MockCheckoutBot"))
    @patch.object(api, "telegram")
    @patch.object(api, "deliver")
    def test_verified_contact_and_retry_do_not_duplicate_tickets(self, deliver, telegram, bot_config):
        with api.connect() as db, patch.object(api, "connect", return_value=nullcontext(db)):
            try:
                item = api.dispatch({"accion": "catalogo"})["eventos"][0]
                before = item["aforo_disponible"]
                order = api.prepare({"telefono": "+12025550123", "evento_id": item["evento_id"],
                                     "localidad": item["localidad"], "cantidad": 2})
                body = {"compra": order["compra"], "acceso": order["acceso"], "confirmacion": True, "titular": "Test"}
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
            finally:
                db.rollback()


if __name__ == "__main__":
    unittest.main(verbosity=2)
