import re

import requests

MAX_DOCUMENT_BYTES = 50_000_000


class TelegramRejected(Exception):
    pass


class TelegramUncertain(Exception):
    pass


def phone_digits(value):
    if not isinstance(value, str) or not re.fullmatch(r"\+?[0-9 ()-]{8,30}", value):
        return None
    digits = re.sub(r"[^0-9]", "", value)
    return digits if re.fullmatch(r"[1-9][0-9]{7,14}", digits) else None


def telegram(token, method, *, data=None, files=None):
    try:
        response = requests.post(
            f"https://api.telegram.org/bot{token}/{method}", data=data, files=files,
            timeout=(4, 8), allow_redirects=False,
        )
        body = response.json()
    except (requests.RequestException, ValueError):
        raise TelegramUncertain from None
    if isinstance(body, dict) and body.get("ok") is True and response.ok:
        return body["result"]
    if 400 <= response.status_code < 500 and isinstance(body, dict) and body.get("ok") is False:
        raise TelegramRejected
    raise TelegramUncertain


def deliver(token, chat, pdf_bytes):
    if len(pdf_bytes) > MAX_DOCUMENT_BYTES:
        raise TelegramRejected
    return telegram(token, "sendDocument", data={"chat_id": chat},
                    files={"document": ("boletas-demo.pdf", pdf_bytes, "application/pdf")})


def deliver_quote_pdf(token, chat, pdf_bytes, caption):
    if len(pdf_bytes) > MAX_DOCUMENT_BYTES:
        raise TelegramRejected
    return telegram(
        token,
        "sendDocument",
        data={"chat_id": chat, "caption": caption},
        files={"document": ("boletoai-cotizacion-demo.pdf", pdf_bytes, "application/pdf")},
    )
