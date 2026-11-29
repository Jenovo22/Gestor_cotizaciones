"""Hybrid encryption for personal fields crossing the n8n webhook boundary."""

import base64
import json
import os
from pathlib import Path

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives.ciphers.aead import AESGCM


def encrypt_personal_data(fields, public_key_path=None):
    path = public_key_path or os.getenv("BOLETOAI_PERSONAL_PUBLIC_KEY", "/run/secrets/personal-data-public.pem")
    public_key = serialization.load_pem_public_key(Path(path).read_bytes())
    key, nonce = AESGCM.generate_key(bit_length=256), os.urandom(12)
    plaintext = json.dumps(fields, ensure_ascii=False, separators=(",", ":")).encode()
    ciphertext = AESGCM(key).encrypt(nonce, plaintext, None)
    wrapped = public_key.encrypt(key, padding.OAEP(mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=None))
    encode = lambda value: base64.urlsafe_b64encode(value).decode("ascii")
    return {"v": 1, "key": encode(wrapped), "nonce": encode(nonce), "data": encode(ciphertext)}


def decrypt_personal_data(envelope, private_key_path=None):
    path = private_key_path or os.getenv("BOLETOAI_PERSONAL_PRIVATE_KEY", "/run/secrets/personal-data-private.pem")
    if not isinstance(envelope, dict) or set(envelope) != {"v", "key", "nonce", "data"} or envelope["v"] != 1:
        raise ValueError("Invalid personal data envelope")
    decode = lambda value: base64.b64decode(value, altchars=b"-_", validate=True)
    private_key = serialization.load_pem_private_key(Path(path).read_bytes(), password=None)
    key = private_key.decrypt(decode(envelope["key"]), padding.OAEP(mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=None))
    raw = AESGCM(key).decrypt(decode(envelope["nonce"]), decode(envelope["data"]), None)
    result = json.loads(raw)
    if not isinstance(result, dict):
        raise ValueError("Invalid personal data payload")
    return result
