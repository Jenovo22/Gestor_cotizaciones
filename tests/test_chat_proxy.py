import asyncio
import json
import os
import unittest
from unittest.mock import patch
from uuid import uuid4

from requests import Response
from starlette.requests import Request

from app import checkout_api
from app.chat_attestation import attest_turn


def chat_request(body):
    raw = json.dumps(body).encode()

    async def receive():
        return {"type": "http.request", "body": raw, "more_body": False}

    return Request({
        "type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1",
        "method": "POST", "scheme": "http", "path": "/chat", "raw_path": b"/chat",
        "query_string": b"", "root_path": "",
        "headers": [(b"x-boletoai-key", b"service-key")],
        "client": ("127.0.0.1", 32000), "server": ("checkout", 8000),
    }, receive)


class ChatProxyTests(unittest.TestCase):
    @patch.dict(os.environ, {"N8N_WEBHOOK_SECRET": "service-key", "N8N_CHAT_WEBHOOK_URL": "http://n8n:5678/webhook/boletoai-agente"})
    @patch("app.checkout_api.requests.post")
    @patch("app.checkout_api.claim_chat_turn")
    @patch("app.checkout_api.signing_key", return_value=bytes.fromhex("23" * 32))
    def test_consumes_proof_before_forwarding_clean_chat(self, key, claim, post):
        session = str(uuid4())
        claim.return_value = session
        result = Response()
        result.status_code = 200
        result._content = json.dumps({"status": "ok", "session_id": session, "respuesta": "Respuesta."}).encode()
        result.headers["content-type"] = "application/json"
        post.return_value = result
        body = attest_turn(bytes.fromhex("23" * 32), session, "¿Hay teatro?")

        response = asyncio.run(checkout_api.chat_proxy(chat_request(body)))

        self.assertEqual(response.status_code, 200)
        claim.assert_called_once()
        self.assertEqual(post.call_args.kwargs["json"], {
            "session_id": session, "mensaje": "¿Hay teatro?", "accion": "chat",
        })
        self.assertNotIn("headers", post.call_args.kwargs)
        self.assertNotRegex(json.dumps(post.call_args.kwargs["json"]), r"attestation|nonce|timestamp|signature")

    @patch.dict(os.environ, {"N8N_WEBHOOK_SECRET": "service-key"})
    @patch("app.checkout_api.requests.post")
    @patch("app.checkout_api.claim_chat_turn")
    @patch("app.checkout_api.signing_key", return_value=bytes.fromhex("23" * 32))
    def test_invalid_or_replayed_turn_stops_before_n8n(self, key, claim, post):
        session = str(uuid4())
        body = attest_turn(bytes.fromhex("23" * 32), session, "¿Hay teatro?")
        body["attestation"] = "00" * 32
        response = asyncio.run(checkout_api.chat_proxy(chat_request(body)))
        self.assertEqual(response.status_code, 403)
        claim.assert_not_called()
        post.assert_not_called()

        body = attest_turn(bytes.fromhex("23" * 32), session, "¿Hay teatro?")
        claim.return_value = None
        response = asyncio.run(checkout_api.chat_proxy(chat_request(body)))
        self.assertEqual(response.status_code, 403)
        post.assert_not_called()


if __name__ == "__main__":
    unittest.main(verbosity=2)
