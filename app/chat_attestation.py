"""One-use chat attestations; only Streamlit and the internal verifier have the key."""

import hashlib
import hmac
import os
import re
import time
from uuid import UUID, uuid4


HEX_32 = re.compile(r"[0-9a-f]{64}")


def signing_key():
    value = os.getenv("BOLETOAI_CHAT_SIGNING_KEY", "")
    return bytes.fromhex(value) if HEX_32.fullmatch(value) else None


def _mac(key, session, timestamp, nonce, message):
    message_digest = hashlib.sha256(message.encode("utf-8")).hexdigest()
    payload = f"boletoai-chat-v1\n{session}\n{timestamp}\n{nonce}\n{message_digest}"
    return hmac.digest(key, payload.encode("ascii"), "sha256").hex()


def attest_turn(key, session, message):
    timestamp, nonce = int(time.time()), str(uuid4())
    return {"session_id": session, "mensaje": message, "accion": "chat",
            "timestamp": timestamp, "nonce": nonce,
            "attestation": _mac(key, session, timestamp, nonce, message)}


def _canonical_uuid4(value):
    if not isinstance(value, str) or len(value) != 36:
        raise ValueError("Invalid UUID")
    parsed = UUID(value)
    if parsed.version != 4 or str(parsed) != value:
        raise ValueError("Invalid UUID")
    return parsed


def verify_turn(key, body):
    """Verify integrity; PostgreSQL separately enforces freshness and nonce consumption."""
    if not isinstance(body, dict) or body.get("accion") != "chat":
        return None
    message, timestamp, signature = (body.get(field) for field in ("mensaje", "timestamp", "attestation"))
    if (type(timestamp) is not int or not 0 <= timestamp < 10**12
            or not isinstance(message, str) or not message.strip() or len(message) > 4000
            or not isinstance(signature, str) or not HEX_32.fullmatch(signature)):
        return None
    try:
        session = _canonical_uuid4(body.get("session_id"))
        nonce = _canonical_uuid4(body.get("nonce"))
        expected = _mac(key, session, timestamp, nonce, message)
    except ValueError:
        return None
    return (session, nonce, timestamp) if hmac.compare_digest(expected, signature) else None
