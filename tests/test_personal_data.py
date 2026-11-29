import json
import os
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from contextlib import nullcontext
from unittest.mock import patch

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from app import checkout_api, checkout_ui
from app.personal_data import decrypt_personal_data, encrypt_personal_data
from scripts import generate_personal_data_keys


class PersonalDataTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self.private = root / "private.pem"
        self.public = root / "public.pem"
        self.private.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                                  serialization.NoEncryption()))
        self.public.write_bytes(key.public_key().public_bytes(serialization.Encoding.PEM,
                                                               serialization.PublicFormat.SubjectPublicKeyInfo))
        self.fields = {"telefono": "+573001234567", "nombre": "Ana María", "apellido": "Pérez", "cedula": "1234567890"}

    def tearDown(self):
        self.temp.cleanup()

    def test_hybrid_envelope_round_trips_and_hides_personal_values(self):
        envelope = encrypt_personal_data(self.fields, self.public)
        self.assertEqual(decrypt_personal_data(envelope, self.private), self.fields)
        serialized = json.dumps(envelope)
        for value in self.fields.values():
            self.assertNotIn(value, serialized)
        self.assertNotEqual(envelope, encrypt_personal_data(self.fields, self.public))

    def test_confirm_requires_true_demo_payment_and_encrypted_fields(self):
        with patch.dict(os.environ, {"BOLETOAI_PERSONAL_PRIVATE_KEY": str(self.private)}):
            envelope = encrypt_personal_data(self.fields, self.public)
            db = object()
            for value in (False, 1, "true", None):
                with patch.object(checkout_api, "bot_config", return_value=("mock", "mock")), \
                     patch.object(checkout_api, "connect", return_value=nullcontext(db)), \
                     patch.object(checkout_api, "authorized", return_value={"codigo_reserva": "", "id": "x"}):
                    with self.assertRaises(checkout_api.CheckoutError):
                        checkout_api.confirm({"datos_personales_cifrados": envelope, "pago_demo_confirmado": value})
            self.assertEqual(checkout_api.personal_fields({"datos_personales_cifrados": envelope})[1], "573001234567")


class KeyGenerationTests(unittest.TestCase):
    def test_repeat_refuses_to_overwrite_existing_files_and_keeps_restrictive_modes(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary) / "secrets"
            generate_personal_data_keys.generate(directory)
            files = {path.name: path.read_bytes() for path in directory.iterdir()}

            with self.assertRaises(FileExistsError):
                generate_personal_data_keys.generate(directory)

            self.assertEqual({path.name: path.read_bytes() for path in directory.iterdir()}, files)
            self.assertEqual(directory.stat().st_mode & 0o777, 0o700)
            self.assertEqual((directory / "personal-data-private.pem").stat().st_mode & 0o777, 0o600)
            self.assertEqual((directory / "checkout.env").stat().st_mode & 0o777, 0o600)
            self.assertEqual((directory / ".personal-data-keys.lock").stat().st_mode & 0o777, 0o600)

    def test_concurrent_generators_publish_only_one_complete_key_set(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary) / "secrets"
            start = threading.Barrier(2)

            def generate_once():
                start.wait()
                try:
                    generate_personal_data_keys.generate(directory)
                    return "generated"
                except FileExistsError:
                    return "already-generated"

            with ThreadPoolExecutor(max_workers=2) as executor:
                results = list(executor.map(lambda _: generate_once(), range(2)))

            self.assertCountEqual(results, ["generated", "already-generated"])
            private_key = serialization.load_pem_private_key(
                (directory / "personal-data-private.pem").read_bytes(), password=None
            )
            public_key = serialization.load_pem_public_key((directory / "personal-data-public.pem").read_bytes())
            self.assertEqual(private_key.public_key().public_numbers(), public_key.public_numbers())
            self.assertTrue((directory / "checkout.env").is_file())
            self.assertEqual(len(list(directory.glob("*.tmp"))), 0)

    def test_publish_failure_removes_only_files_created_by_that_attempt(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary) / "secrets"
            directory.mkdir(mode=0o700)
            existing = directory / "keep.txt"
            existing.write_text("existing", encoding="utf-8")
            real_link = os.link
            links = 0

            def fail_second_link(source, destination):
                nonlocal links
                links += 1
                if links == 2:
                    raise OSError("simulated publish failure")
                real_link(source, destination)

            with patch.object(generate_personal_data_keys.os, "link", side_effect=fail_second_link):
                with self.assertRaisesRegex(OSError, "simulated publish failure"):
                    generate_personal_data_keys.generate(directory)

            self.assertEqual(existing.read_text(encoding="utf-8"), "existing")
            self.assertEqual(set(directory.iterdir()), {existing, directory / ".personal-data-keys.lock"})


class CheckoutRetryTests(unittest.TestCase):
    def test_retry_replays_confirmation_and_ciphertext_then_clears_after_success(self):
        envelope = {"v": 1, "key": "wrapped", "nonce": "nonce", "data": "ciphertext"}
        order = {"compra": "purchase-id", "acceso": "purchase-access", "datos_personales_cifrados": envelope}
        with patch.object(checkout_ui, "call_checkout", return_value={"reserva": "BOL-20261128-ABCD",
                                                                          "entrega": "FALLIDO"}) as call:
            result = checkout_ui.retry_delivery("service-key", order)
        self.assertEqual(result["entrega"], "FALLIDO")
        self.assertEqual(call.call_args.args, ("service-key", "confirmar"))
        self.assertEqual(call.call_args.kwargs, {"pago_demo_confirmado": True,
                                                 "datos_personales_cifrados": envelope,
                                                 "compra": "purchase-id", "acceso": "purchase-access"})
        self.assertIs(order["datos_personales_cifrados"], envelope)

        with patch.object(checkout_ui, "call_checkout", return_value={"reserva": "BOL-20261128-ABCD",
                                                                          "entrega": "ENVIADO"}):
            checkout_ui.retry_delivery("service-key", order)
        self.assertNotIn("datos_personales_cifrados", order)

    def test_personal_widget_values_are_cleared_immediately_after_encryption(self):
        class Session(dict):
            __getattr__ = dict.__getitem__
            __setattr__ = dict.__setitem__

        envelope = {"v": 1, "key": "wrapped", "nonce": "nonce", "data": "ciphertext"}
        session = Session({"checkout_events": [{"evento_id": "EVT", "localidad": "Sección"}],
                           "checkout_event_selection": 0, "checkout_quantity": 2,
                           "checkout_phone": "+573001234567", "checkout_first_name": "Ana",
                           "checkout_last_name": "Test", "checkout_national_id": "123456789"})

        def submit(*args, **kwargs):
            self.assertEqual([session[key] for key in checkout_ui.PERSONAL_WIDGET_KEYS], ["", "", "", ""])
            self.assertNotIn("123456789", repr(kwargs))
            return {"compra": "purchase-id"}

        with patch.object(checkout_ui.st, "session_state", session), \
             patch.object(checkout_ui, "encrypt_personal_data", return_value=envelope) as encrypt, \
             patch.object(checkout_ui, "call_checkout", side_effect=submit) as call:
            checkout_ui._prepare_purchase("service-key")

        self.assertEqual(session["checkout_national_id"], "")
        self.assertEqual([session[key] for key in checkout_ui.PERSONAL_WIDGET_KEYS], ["", "", "", ""])
        self.assertEqual(session["checkout_order"]["datos_personales_cifrados"], envelope)
        self.assertNotIn("123456789", repr(session["checkout_order"]))
        encrypt.assert_called_once()
        self.assertEqual(call.call_args.kwargs["datos_personales_cifrados"], envelope)


if __name__ == "__main__":
    unittest.main()
