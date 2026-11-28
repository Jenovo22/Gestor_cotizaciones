import io
import json
import re

import qrcode
import requests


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


def qr_png(code):
    image = qrcode.make(f"BOLETOAI-DEMO:{code}")
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def deliver(token, chat, reservation, codes):
    def photo(index, code):
        return (f"boleta-{index}.png", qr_png(code), "image/png")

    caption = f"BoletoAI DEMO · {reservation} · Sin pago real"
    if len(codes) == 1:
        telegram(token, "sendPhoto", data={"chat_id": chat, "caption": caption}, files={"photo": photo(1, codes[0])})
        return
    files = {f"qr{i}": photo(i, code) for i, code in enumerate(codes, 1)}
    media = [{"type": "photo", "media": f"attach://{key}", "caption": f"{caption} · {i}/{len(codes)}"}
             for i, key in enumerate(files, 1)]
    telegram(token, "sendMediaGroup", data={"chat_id": chat, "media": json.dumps(media)}, files=files)
