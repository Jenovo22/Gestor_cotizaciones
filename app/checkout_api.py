"""Internal deterministic checkout service, called through n8n."""

import hashlib
import hmac
import json
import os
import re
import secrets
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

import psycopg
import requests
from psycopg.rows import dict_row
from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse
from starlette.routing import Route

from app.chat_attestation import signing_key, verify_turn
from app.personal_data import decrypt_personal_data
from app.ticket_pdf import render_ticket_pdf, supports_pdf_text
from app.telegram_checkout import TelegramRejected, TelegramUncertain, deliver, deliver_quote, phone_digits, telegram


class CheckoutError(Exception):
    pass


def connect():
    return psycopg.connect(host="postgres", dbname="boletoai", user="boletoai_user",
                           password=os.environ["BOLETOAI_DB_PASSWORD"], connect_timeout=5, row_factory=dict_row)


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def phone_hash(digits):
    return hmac.digest(os.environ["N8N_WEBHOOK_SECRET"].encode(), digits.encode(), "sha256").hex()


def personal_fields(body):
    try:
        fields = decrypt_personal_data(body.get("datos_personales_cifrados"))
    except Exception:
        raise CheckoutError("No se pudieron validar los datos personales cifrados.") from None
    if set(fields) != {"telefono", "nombre", "apellido", "cedula"}:
        raise CheckoutError("Completa teléfono, nombre, apellido y cédula.")
    phone = fields["telefono"]
    digits = phone_digits(phone) if isinstance(phone, str) else None
    if not digits or not phone.startswith("+"):
        raise CheckoutError("Ingresa tu número con código de país, por ejemplo +57…")
    for key in ("nombre", "apellido"):
        value = fields[key]
        if not isinstance(value, str) or not 1 <= len(value.strip()) <= 60 or not any(char.isalpha() for char in value):
            raise CheckoutError("El nombre y apellido deben ser válidos.")
        if not supports_pdf_text(value.strip()):
            raise CheckoutError("El nombre y apellido contienen caracteres no compatibles con el PDF.")
    identity = fields["cedula"]
    if not isinstance(identity, str) or not re.fullmatch(r"[0-9]{5,20}", identity.strip()):
        raise CheckoutError("La cédula debe contener entre 5 y 20 dígitos.")
    return fields, digits, identity.strip()


def cedula_hash(identity):
    key = os.environ.get("BOLETOAI_CEDULA_HMAC_KEY", "").encode()
    if len(key) < 32:
        raise CheckoutError("El servicio de compra no está configurado.")
    return hmac.digest(key, identity.encode(), "sha256").hex()


def bot_config():
    token = os.getenv("TELEGRAM_BOT_TOKEN", "")
    username = os.getenv("TELEGRAM_BOT_USERNAME", "").removeprefix("@")
    if not re.fullmatch(r"[0-9]+:[A-Za-z0-9_-]+", token) or not re.fullmatch(r"[A-Za-z0-9_]{5,32}", username):
        raise CheckoutError("El bot de Telegram aún no está configurado.")
    return token, username


def prepare(body):
    _, username = bot_config()
    _, digits, _ = personal_fields(body)
    quantity, event, locality = (body.get(key) for key in ("cantidad", "evento_id", "localidad"))
    if type(quantity) is not int or not 1 <= quantity <= 6:
        raise CheckoutError("Elige entre 1 y 6 boletas.")
    if not all(isinstance(value, str) and 1 <= len(value) <= 120 for value in (event, locality)):
        raise CheckoutError("Elige un evento y una localidad del catálogo.")
    order, access, link = uuid4(), secrets.token_urlsafe(32), secrets.token_urlsafe(24)
    with connect() as db:
        db.execute("INSERT INTO sesiones (session_id, token_hash, vence_en) VALUES (%s, %s, now() + interval '15 minutes')",
                   (order, bytes.fromhex(digest(access))))
        quote = db.execute("SELECT * FROM calcular_cotizacion_exacta(%s,%s,%s,%s)", (order, event, locality, quantity)).fetchone()
        db.execute("""INSERT INTO compras_demo (id, acceso_hash, enlace_hash, telefono_hash, cotizacion_id, expira_en)
                      VALUES (%s,%s,%s,%s,%s,%s)""",
                   (order, digest(access), digest(link), phone_hash(digits), quote["cotizacion_id"], quote["vence_en"]))
    return {"compra": str(order), "acceso": access, "enlace": f"https://t.me/{username}?start={link}",
            "total": quote["total_pagar"], "cantidad": quantity}


def process_update(db, token, update, *, quote_only=False):
    message = update.get("message") or {}
    sender, chat = message.get("from", {}), message.get("chat", {})
    chat_id = chat.get("id")
    if chat.get("type") != "private" or type(chat_id) is not int or chat_id != sender.get("id"):
        return
    text = message.get("text", "")
    start = re.fullmatch(r"/start ([A-Za-z0-9_-]{32})", text)
    if start:
        quote_delivery = db.execute("""SELECT i.intent_id, i.cotizacion_id, i.session_id
            FROM public.quote_delivery_intents i JOIN public.cotizaciones q USING (cotizacion_id, session_id)
            WHERE i.token_hash = %s AND i.status = 'PENDING' AND i.expires_at > now()
              AND q.vence_en > now() AND q.consumida_en IS NULL FOR UPDATE OF i, q""",
            (bytes.fromhex(digest(start[1])),)).fetchone()
        if quote_delivery:
            claim_quote_delivery(db, token, quote_delivery, chat_id)
            return
        if quote_only:
            return
        order = db.execute("""SELECT id FROM compras_demo WHERE enlace_hash = %s AND expira_en > now()
                              AND chat_verificado IS NULL AND (chat_pendiente IS NULL OR chat_pendiente = %s) FOR UPDATE""",
                           (digest(start[1]), chat_id)).fetchone()
        if order:
            db.execute("UPDATE compras_demo SET chat_pendiente = NULL WHERE chat_pendiente = %s AND chat_verificado IS NULL AND id <> %s",
                       (chat_id, order["id"]))
            db.execute("UPDATE compras_demo SET chat_pendiente = %s WHERE id = %s", (chat_id, order["id"]))
            telegram(token, "sendMessage", data={"chat_id": chat_id, "text": "Comparte tu propio contacto para verificar la compra demo.",
                     "reply_markup": json.dumps({"keyboard": [[{"text": "Compartir mi número", "request_contact": True}]],
                                                   "resize_keyboard": True, "one_time_keyboard": True})})
        return
    if quote_only:
        return
    contact = message.get("contact") or {}
    digits = phone_digits(contact.get("phone_number"))
    if digits and contact.get("user_id") == chat_id and not message.get("forward_origin"):
        db.execute("""UPDATE compras_demo SET chat_verificado = %s, chat_pendiente = NULL
                      WHERE chat_pendiente = %s AND telefono_hash = %s AND expira_en > now()
                        AND chat_verificado IS NULL""", (chat_id, chat_id, phone_hash(digits)))


def quote_message(db, quote_id, session_id):
    row = db.execute("""SELECT q.cantidad, q.codigo_cupon, q.subtotal, q.tarifa_servicio,
            q.iva_servicio, q.descuento, q.total_pagar, q.vence_en, q.moneda,
            e.nombre_evento, e.fecha_hora, e.ciudad, e.recinto, q.localidad
        FROM public.cotizaciones q JOIN public.eventos e USING (evento_id)
        WHERE q.cotizacion_id=%s AND q.session_id=%s AND q.vence_en > now()
          AND q.consumida_en IS NULL""", (quote_id, session_id)).fetchone()
    if not row:
        return None
    date = row["fecha_hora"].astimezone(ZoneInfo("America/Bogota")).strftime("%d/%m/%Y %H:%M")
    expiry = row["vence_en"].astimezone(ZoneInfo("America/Bogota")).strftime("%d/%m/%Y %H:%M")
    cop = lambda value: f"{value:,}".replace(",", ".")
    coupon = row["codigo_cupon"] or "Ninguno"
    return (f"Cotización BoletoAI (DEMO)\nEvento: {row['nombre_evento']}\nFecha: {date} (Colombia)\n"
            f"Ciudad: {row['ciudad']} · Recinto: {row['recinto']}\nLocalidad: {row['localidad']}\n"
            f"Cantidad: {row['cantidad']}\nCupón: {coupon}\nSubtotal: {cop(row['subtotal'])} COP\n"
            f"Servicio: {cop(row['tarifa_servicio'])} COP\nIVA del servicio: {cop(row['iva_servicio'])} COP\n"
            f"Descuento: {cop(row['descuento'])} COP\nTotal: {cop(row['total_pagar'])} {row['moneda']}\n"
            f"Válida hasta: {expiry} (Colombia)\nNo reserva asientos ni garantiza disponibilidad. "
            "Catálogo y cotización sintéticos de demostración; no son una oferta real.")


def claim_quote_delivery(db, token, intent, chat_id):
    claimed = db.execute("""UPDATE public.quote_delivery_intents
        SET status='SENDING', chat_id=%s, consumed_at=now()
        WHERE intent_id=%s AND status='PENDING' AND expires_at > now()
        RETURNING cotizacion_id, session_id""", (chat_id, intent["intent_id"])).fetchone()
    if not claimed:
        return
    text = quote_message(db, claimed["cotizacion_id"], claimed["session_id"])
    if not text:
        db.execute("UPDATE public.quote_delivery_intents SET status='EXPIRED' WHERE intent_id=%s",
                   (intent["intent_id"],))
        return
    # Commit the one-use claim before network I/O; never resend after an ambiguous result.
    db.commit()
    try:
        result = deliver_quote(token, chat_id, text)
        status = "SENT"
        message_id = result.get("message_id") if isinstance(result, dict) else None
    except TelegramRejected:
        status, message_id = "FAILED", None
    except TelegramUncertain:
        status, message_id = "UNCERTAIN", None
    except Exception:
        status, message_id = "UNCERTAIN", None
    with connect() as result_db:
        result_db.execute("""UPDATE public.quote_delivery_intents SET status=%s,
            sent_at=CASE WHEN %s='SENT' THEN now() ELSE sent_at END,
            telegram_message_id=%s WHERE intent_id=%s AND status='SENDING'""",
            (status, status, message_id, intent["intent_id"]))


def prepare_quote_delivery(body):
    _, username = bot_config()
    try:
        session_id, quote_id = UUID(str(body.get("session_id"))), UUID(str(body.get("cotizacion_id")))
    except ValueError:
        raise CheckoutError("Cotización no disponible.") from None
    raw_token = secrets.token_urlsafe(24)
    with connect() as db:
        quote = db.execute("""SELECT vence_en FROM public.cotizaciones
            WHERE cotizacion_id=%s AND session_id=%s AND vence_en > now()
              AND consumida_en IS NULL FOR UPDATE""", (quote_id, session_id)).fetchone()
        if not quote:
            raise CheckoutError("Cotización no disponible o vencida.")
        prior = db.execute("""SELECT status, expires_at <= now() AS expired FROM public.quote_delivery_intents
            WHERE cotizacion_id=%s AND session_id=%s ORDER BY created_at DESC LIMIT 1 FOR UPDATE""",
            (quote_id, session_id)).fetchone()
        if prior and prior["status"] not in ("FAILED", "EXPIRED") and not (
            prior["status"] == "PENDING" and prior["expired"]
        ):
            raise CheckoutError("La entrega anterior sigue pendiente o no es reintentable.")
        row = db.execute("""INSERT INTO public.quote_delivery_intents
            (cotizacion_id, session_id, token_hash, expires_at)
            VALUES (%s,%s,%s,LEAST(now()+interval '5 minutes',%s)) RETURNING intent_id, expires_at""",
            (quote_id, session_id, bytes.fromhex(digest(raw_token)), quote["vence_en"])).fetchone()
    return {"intent_id": str(row["intent_id"]), "enlace": f"https://t.me/{username}?start={raw_token}",
            "vence_en": row["expires_at"].isoformat(), "estado": "PENDING"}


def quote_delivery_status(body):
    try:
        session_id, quote_id = UUID(str(body.get("session_id"))), UUID(str(body.get("cotizacion_id")))
    except ValueError:
        raise CheckoutError("Cotización no disponible.") from None
    with connect() as db:
        row = db.execute("""SELECT status, expires_at <= now() AS expired FROM public.quote_delivery_intents
            WHERE session_id=%s AND cotizacion_id=%s ORDER BY created_at DESC LIMIT 1""",
            (session_id, quote_id)).fetchone()
    if not row:
        raise CheckoutError("No hay una entrega iniciada para esta cotización.")
    if row["status"] != "PENDING" or row["expired"]:
        state = "EXPIRED" if row["status"] == "PENDING" and row["expired"] else row["status"]
        return {"estado": state}
    poll(bot_config()[0], quote_only=True)
    with connect() as db:
        row = db.execute("""SELECT status, expires_at <= now() AS expired FROM public.quote_delivery_intents
            WHERE session_id=%s AND cotizacion_id=%s ORDER BY created_at DESC LIMIT 1""",
            (session_id, quote_id)).fetchone()
    if not row:
        raise CheckoutError("No hay una entrega iniciada para esta cotización.")
    state = "EXPIRED" if row["status"] == "PENDING" and row["expired"] else row["status"]
    return {"estado": state}


def poll(token, *, quote_only=False):
    bot_id = int(token.split(":", 1)[0])
    with connect() as db:
        if not db.execute("SELECT pg_try_advisory_xact_lock(%s) AS locked", (bot_id,)).fetchone()["locked"]:
            return
        db.execute("INSERT INTO telegram_cursor_demo (bot_id) VALUES (%s) ON CONFLICT DO NOTHING", (bot_id,))
        offset = db.execute("SELECT siguiente FROM telegram_cursor_demo WHERE bot_id=%s", (bot_id,)).fetchone()["siguiente"]
        updates = telegram(token, "getUpdates", data={"offset": offset, "limit": 20, "timeout": 0,
                                                       "allowed_updates": '["message"]'})
        for update in updates:
            process_update(db, token, update, quote_only=quote_only)
            offset = max(offset, update["update_id"] + 1)
        db.execute("UPDATE telegram_cursor_demo SET siguiente=%s WHERE bot_id=%s", (offset, bot_id))


def authorized(db, body):
    try:
        order_id = UUID(str(body.get("compra")))
    except ValueError:
        raise CheckoutError("Compra no disponible.") from None
    access = body.get("acceso")
    if not isinstance(access, str) or not re.fullmatch(r"[A-Za-z0-9_-]{43}", access):
        raise CheckoutError("Compra no disponible.")
    order = db.execute("""SELECT *, expira_en <= now() AS vencida FROM compras_demo
                          WHERE id=%s AND acceso_hash=%s FOR UPDATE""", (order_id, digest(access))).fetchone()
    if not order:
        raise CheckoutError("Compra no disponible.")
    return order


def reserve(db, order, name, identity_hash):
    quote = db.execute("SELECT * FROM cotizaciones WHERE cotizacion_id=%s FOR UPDATE", (order["cotizacion_id"],)).fetchone()
    qty = quote["cantidad"]
    item = db.execute("""SELECT e.nombre_evento,e.fecha_hora,e.recinto,l.precio_base,l.aforo_disponible
                        FROM eventos e JOIN localidades l USING(evento_id)
                        WHERE e.evento_id=%s AND l.localidad=%s AND e.fecha_hora > now()
                        FOR SHARE OF e FOR UPDATE OF l""", (quote["evento_id"], quote["localidad"])).fetchone()
    if not item or item["aforo_disponible"] < qty or item["precio_base"] * qty != quote["subtotal"]:
        raise CheckoutError("Cambió el precio o la disponibilidad. Prepara una nueva compra.")
    if not all(supports_pdf_text(value) for value in
               (item["nombre_evento"], item["recinto"], quote["localidad"])):
        raise CheckoutError("La selección contiene caracteres no compatibles con el PDF.")
    # The legacy reservation code has a four-character suffix; retry collisions without rolling back the checkout.
    while True:
        code = db.execute("SELECT 'BOL-' || to_char(now() AT TIME ZONE 'America/Bogota', 'YYYYMMDD') || '-' || %s AS code",
                          ("".join(secrets.choice("0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ") for _ in range(4)),)).fetchone()["code"]
        saved = db.execute("""INSERT INTO reservas (codigo_reserva,session_id,cotizacion_id,idempotency_key,evento_id,localidad,
                         cantidad,evento_nombre_snapshot,fecha_evento_snapshot,recinto_snapshot,localidad_snapshot,nombre_comprador,
                          subtotal,tarifa_servicio,iva_servicio,descuento,total_pagar,pago_demo_confirmado_en,cedula_hmac)
                          VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,now(),%s)
                         ON CONFLICT (codigo_reserva) DO NOTHING RETURNING codigo_reserva""",
                           (code, quote["session_id"], quote["cotizacion_id"], str(order["id"]), quote["evento_id"], quote["localidad"],
                            qty, item["nombre_evento"], item["fecha_hora"], item["recinto"], quote["localidad"], name,
                             quote["subtotal"], quote["tarifa_servicio"], quote["iva_servicio"], quote["descuento"], quote["total_pagar"], identity_hash)).fetchone()
        if saved:
            break
    db.execute("UPDATE localidades SET aforo_disponible=aforo_disponible-%s WHERE evento_id=%s AND localidad=%s",
               (qty, quote["evento_id"], quote["localidad"]))
    db.execute("UPDATE cotizaciones SET consumida_en=now() WHERE cotizacion_id=%s", (quote["cotizacion_id"],))
    db.execute("INSERT INTO boletas_demo (reserva,numero) SELECT %s, generate_series(1,%s)", (code, qty))
    db.execute("INSERT INTO notificaciones (codigo_reserva,destinatario_chat_id) VALUES (%s,%s)", (code, order["chat_verificado"]))
    db.execute("UPDATE compras_demo SET codigo_reserva=%s WHERE id=%s", (code, order["id"]))
    return code, item, quote["localidad"]


def confirm(body):
    token, _ = bot_config()
    with connect() as db:
        order = authorized(db, body)
        code = order["codigo_reserva"]
        if body.get("pago_demo_confirmado") is not True:
            raise CheckoutError("Confirma explícitamente que autorizas el pago simulado sin cobro.")
        fields, _, identity = personal_fields(body)
        full_name = f"{fields['nombre'].strip()} {fields['apellido'].strip()}"
        identity_hash = cedula_hash(identity)
        if not code:
            if order["vencida"] or not order["chat_verificado"]:
                raise CheckoutError("Verifica Telegram antes de confirmar y comprueba que la compra no haya vencido.")
            code, event, locality = reserve(db, order, full_name, identity_hash)
        else:
            snapshot = db.execute("""SELECT evento_nombre_snapshot AS nombre_evento,
                                           fecha_evento_snapshot AS fecha_hora,
                                           recinto_snapshot AS recinto, localidad_snapshot AS localidad
                                    FROM reservas WHERE codigo_reserva=%s""", (code,)).fetchone()
            if not snapshot:
                raise CheckoutError("Los datos no coinciden con la compra ya registrada.")
            event = snapshot
            locality = snapshot["localidad"]
            saved = db.execute("SELECT cedula_hmac FROM reservas WHERE codigo_reserva=%s", (code,)).fetchone()
            if not saved:
                raise CheckoutError("Los datos no coinciden con la compra ya registrada.")
            if saved["cedula_hmac"] is None:
                delivered = db.execute("SELECT estado='ENVIADO' AS delivered FROM notificaciones WHERE codigo_reserva=%s",
                                       (code,)).fetchone()
                if not delivered or not delivered["delivered"]:
                    raise CheckoutError("Los datos no coinciden con la compra ya registrada.")
            elif not hmac.compare_digest(saved["cedula_hmac"], identity_hash):
                raise CheckoutError("Los datos no coinciden con la compra ya registrada.")
        claimed = db.execute("""UPDATE notificaciones SET estado='ENVIANDO', intentos=intentos+1
                                WHERE codigo_reserva=%s AND estado IN ('PENDIENTE','FALLIDO') RETURNING destinatario_chat_id""",
                             (code,)).fetchone()
        codes = [str(row["codigo"]) for row in db.execute("SELECT codigo FROM boletas_demo WHERE reserva=%s ORDER BY numero", (code,))]
        ticket_data = {"tickets": codes, "first_name": fields["nombre"].strip(),
                       "last_name": fields["apellido"].strip(), "national_id": identity,
                       "event_name": event["nombre_evento"], "event_date": event["fecha_hora"],
                       "venue": event["recinto"], "locality": locality}
        state = db.execute("SELECT estado FROM notificaciones WHERE codigo_reserva=%s", (code,)).fetchone()["estado"]

    if claimed:
        try:
            pdf = render_ticket_pdf(**ticket_data)
        except Exception:
            # A local rendering failure is definite: no document was submitted to Telegram.
            state = "FALLIDO"
        else:
            try:
                deliver(token, claimed["destinatario_chat_id"], pdf)
                state = "ENVIADO"
            except TelegramRejected:
                state = "FALLIDO"
            except TelegramUncertain:
                # The provider may have accepted the media. Do not automatically duplicate it.
                state = "ENVIANDO"
        with connect() as db:
            db.execute("UPDATE notificaciones SET estado=%s, fecha_envio=CASE WHEN %s='ENVIADO' THEN now() END WHERE codigo_reserva=%s",
                       (state, state, code))
            if state == "ENVIADO":
                db.execute("UPDATE reservas SET cedula_hmac=NULL WHERE codigo_reserva=%s", (code,))
    return {"reserva": code, "cantidad": len(codes), "entrega": state}


def dispatch(body):
    action = body.get("accion")
    if action in ("preparar", "estado", "confirmar"):
        raise CheckoutError("Las compras no están habilitadas; BoletoAI solo prepara y comparte cotizaciones.")
    if action == "catalogo":
        with connect() as db:
            rows = db.execute("""SELECT evento_id,nombre_evento,ciudad,localidad,aforo_disponible
                                  FROM eventos_localidades WHERE fecha_hora > now() AND aforo_disponible > 0
                                  ORDER BY fecha_hora, evento_id, localidad LIMIT 50""").fetchall()
        return {"eventos": rows}
    if action == "preparar_entrega_cotizacion":
        return prepare_quote_delivery(body)
    if action == "estado_entrega_cotizacion":
        return quote_delivery_status(body)
    raise CheckoutError("Acción de compra no válida.")


async def checkout(request):
    key = os.getenv("N8N_WEBHOOK_SECRET", "")
    supplied = request.headers.get("X-BoletoAI-Key", "")
    if not key or not hmac.compare_digest(key.encode(), supplied.encode()):
        return JSONResponse({"error": "Solicitud no autorizada."}, status_code=403)
    raw = await request.body()
    try:
        body = json.loads(raw) if len(raw) <= 8192 else None
        if not isinstance(body, dict):
            raise CheckoutError("Solicitud de compra no válida.")
        forbidden = {"telefono", "celular", "phone", "phone_number", "numero_telefono", "titular", "nombre", "apellido", "cedula", "first_name", "last_name", "national_id"}

        def contains_plaintext_personal_key(value):
            if isinstance(value, dict):
                return any(key.lower() in forbidden or contains_plaintext_personal_key(child)
                           for key, child in value.items())
            if isinstance(value, list):
                return any(contains_plaintext_personal_key(child) for child in value)
            return False

        if contains_plaintext_personal_key(body):
            raise CheckoutError("Los datos personales deben enviarse cifrados.")
        if body.get("accion") in ("preparar_entrega_cotizacion", "estado_entrega_cotizacion") and set(body) != {
            "accion", "session_id", "cotizacion_id"
        }:
            raise CheckoutError("Solicitud de entrega de cotización no válida.")
        result = await run_in_threadpool(dispatch, body)
        return JSONResponse(result)
    except CheckoutError as exc:
        return JSONResponse({"error": str(exc)})
    except (ValueError, psycopg.DataError, psycopg.IntegrityError, psycopg.ProgrammingError):
        return JSONResponse({"error": "No se pudo procesar la compra. Revisa la selección y la disponibilidad."})
    except (TelegramRejected, TelegramUncertain, psycopg.OperationalError):
        return JSONResponse({"error": "El servicio no está disponible. Intenta de nuevo."})


def claim_chat_turn(turn):
    with connect() as db:
        row = db.execute("SELECT public.registrar_turno_chat(%s, %s, %s) AS session_id", turn).fetchone()
        return str(row["session_id"]) if row["session_id"] else None


async def chat_proxy(request):
    service_key = os.getenv("N8N_WEBHOOK_SECRET", "")
    supplied_key = request.headers.get("X-BoletoAI-Key", "")
    if not service_key or not hmac.compare_digest(service_key.encode(), supplied_key.encode()):
        return JSONResponse({"error": {"codigo": "UNAUTHORIZED"}}, status_code=403)
    key = signing_key()
    if not key:
        return JSONResponse({"error": {"codigo": "CHAT_SIGNING_NOT_CONFIGURED"}}, status_code=503)

    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > 32768:
            return JSONResponse({"error": {"codigo": "REQUEST_TOO_LARGE"}}, status_code=413)
        raw.extend(chunk)
    try:
        incoming = json.loads(raw)
        turn = verify_turn(key, incoming)
    except (ValueError, RecursionError):
        incoming, turn = None, None
    if not turn:
        return JSONResponse({"error": {"codigo": "FORBIDDEN"}}, status_code=403)
    try:
        session_id = await run_in_threadpool(claim_chat_turn, turn)
    except psycopg.Error:
        return JSONResponse({"error": {"codigo": "SESSION_AUTH_UNAVAILABLE"}}, status_code=503)
    if not session_id:
        return JSONResponse({"error": {"codigo": "FORBIDDEN"}}, status_code=403)

    webhook_url = os.getenv("N8N_CHAT_WEBHOOK_URL", "")
    if not webhook_url:
        return JSONResponse({"error": {"codigo": "CHAT_WEBHOOK_NOT_CONFIGURED"}}, status_code=503)
    # Never forward the attestation, nonce, timestamp, or signing key to n8n.
    clean_body = {"session_id": session_id, "mensaje": incoming["mensaje"], "accion": "chat"}
    try:
        upstream = await run_in_threadpool(
            requests.post, webhook_url, json=clean_body, timeout=(5, 90), allow_redirects=False
        )
        payload = upstream.json()
    except (requests.RequestException, ValueError):
        return JSONResponse({"error": {"codigo": "CHAT_SERVICE_UNAVAILABLE"}}, status_code=503)
    if not upstream.ok or not isinstance(payload, dict) or payload.get("session_id") != session_id:
        return JSONResponse({"error": {"codigo": "CHAT_SERVICE_UNAVAILABLE"}}, status_code=503)
    return JSONResponse(payload, status_code=upstream.status_code)


app = Starlette(routes=[
    Route("/checkout", checkout, methods=["POST"]),
    Route("/chat", chat_proxy, methods=["POST"]),
])
