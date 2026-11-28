"""Server-side client for the authenticated chat gateway."""

import requests

from app.chat_attestation import attest_turn


class ChatError(Exception):
    """An error that can be displayed without exposing upstream details."""


def send_message(url: str, key: str, session_id: str, chat_key: bytes, message: str) -> dict:
    try:
        response = requests.post(
            url,
            headers={"X-BoletoAI-Key": key},
            json=attest_turn(chat_key, session_id, message),
            timeout=(5, 90),
            allow_redirects=False,
        )
    except requests.Timeout:
        raise ChatError("La consulta tardó demasiado. Puedes volver a intentarlo.") from None
    except requests.RequestException:
        raise ChatError("No se pudo conectar con n8n. Comprueba que esté iniciado.") from None

    if response.status_code == 404:
        raise ChatError("El chat no está disponible. Comprueba que n8n esté iniciado.")
    if response.status_code == 403:
        try:
            denied = response.json()
        except ValueError:
            denied = None
        error = denied.get("error") if isinstance(denied, dict) else None
        if isinstance(error, dict) and error.get("codigo") == "FORBIDDEN":
            raise ChatError("No se autorizó la sesión de chat. Inicia una conversación nueva.")
    if response.status_code in (401, 403):
        raise ChatError("n8n no autorizó la consulta. Revisa la configuración del webhook.")
    if not 200 <= response.status_code < 300:
        raise ChatError("n8n no pudo procesar la consulta. Puedes volver a intentarlo.")

    try:
        data = response.json()
    except ValueError:
        raise ChatError("n8n devolvió una respuesta no válida.") from None
    if (
        not isinstance(data, dict)
        or data.get("status") != "ok"
        or data.get("session_id") != session_id
        or not isinstance(data.get("respuesta"), str)
        or not data["respuesta"].strip()
    ):
        raise ChatError("La respuesta de n8n no coincide con el contrato de chat.")
    return data
