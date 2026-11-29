import os
import re
from datetime import datetime
from uuid import uuid4
from zoneinfo import ZoneInfo

import streamlit as st

from app.webhook import ChatError, send_message
from app.chat_attestation import signing_key


CATALOG_FIELDS = (
    "evento_id", "nombre_evento", "fecha_hora", "ciudad", "recinto",
    "localidad", "aforo_disponible", "precio_base",
)
TOOLS = {"consultar_catalogo_eventos", "calcular_cotizacion_exacta"}
EXAMPLES = (
    "¿Qué conciertos hay en Bogotá para dos personas por menos de 200.000 COP en total?",
    "¿Qué política de reembolso tiene el teatro en Cali?",
    "Compara las localidades disponibles para conciertos en Manizales.",
)


def cop(value):
    if type(value) is int and value >= 0:
        return f"{value:,}".replace(",", ".") + " COP"
    return "No informado"


def local_date(value):
    if isinstance(value, str):
        try:
            date = datetime.fromisoformat(value)
            if date.tzinfo is not None:
                return date.astimezone(ZoneInfo("America/Bogota")).strftime("%d/%m/%Y %H:%M (Colombia)")
        except ValueError:
            pass
    return "No informada"


def render_details(data):
    delivery = data.get("resultado_entrega_cotizacion")
    if isinstance(delivery, dict) and delivery.get("estado") in {
        "PENDING", "SENDING", "SENT", "FAILED", "UNCERTAIN", "EXPIRED",
    }:
        st.caption(f"Estado de entrega por Telegram: {delivery['estado']}")
        link = delivery.get("enlace")
        if isinstance(link, str) and re.fullmatch(
            r"https://t\.me/[A-Za-z0-9_]{5,32}\?start=[A-Za-z0-9_-]{32}", link,
        ):
            st.link_button("Abrir Telegram y pulsar Start", link)

    evidence = data.get("evidencia_grounding")
    evidence = evidence if isinstance(evidence, dict) else {}
    rows = evidence.get("registros_consultados")
    rows = [
        {key: row[key] for key in CATALOG_FIELDS if type(row.get(key)) in (str, int)}
        for row in rows if isinstance(row, dict) and isinstance(row.get("evento_id"), str)
    ] if isinstance(rows, list) else []

    if rows:
        st.markdown("**Resultados del catálogo**")
        for row in rows:
            with st.container(border=True):
                st.text(row.get("nombre_evento") or row["evento_id"])
                st.text(f"Localidad: {row.get('localidad', 'No informada')} · Cupos: {row.get('aforo_disponible', 'No informado')}")
                st.text(f"Precio base: {cop(row.get('precio_base'))}")
                if "fecha_hora" in row:
                    st.text(local_date(row["fecha_hora"]))
                for key, label in (("ciudad", "Ciudad"), ("recinto", "Recinto")):
                    if key in row:
                        st.text(f"{label}: {row[key]}")

    quote = data.get("propuesta_reserva")
    if isinstance(quote, dict) and type(quote.get("total_pagar")) is int:
        with st.container(border=True):
            st.markdown("**Cotización**")
            st.text(f"{quote.get('evento_nombre', '')} · {quote.get('localidad', '')}")
            st.text(f"Cantidad: {quote.get('cantidad', 'No informada')} · Cupón: {quote.get('cupon_aplicado') or 'Ninguno'}")
            st.text(f"Fecha: {local_date(quote.get('fecha_evento'))}")
            st.text(f"Válida hasta: {local_date(quote.get('vence_en'))}")
            for key, label in (
                ("subtotal", "Subtotal"), ("tarifa_servicio", "Servicio"),
                ("iva_servicio", "IVA del servicio"), ("descuento", "Descuento"),
                ("total_pagar", "Total"),
            ):
                st.text(f"{label}: {cop(quote.get(key))}")
            st.info("La cotización es sintética, no reserva cupos y no constituye una compra. Si pedís enviarla por Telegram, el asistente te dará un enlace para iniciar el bot; después volvé al chat y escribí ‘ya inicié’.")

    reported_tools = data.get("herramientas_usadas")
    tools = [tool for tool in reported_tools if isinstance(tool, str) and tool in TOOLS] if isinstance(reported_tools, list) else []
    if tools or evidence:
        with st.expander("Evidencia de la consulta"):
            details = {"herramientas": tools, "registros": rows}
            if evidence.get("fuente") == "eventos_localidades":
                details["fuente"] = "eventos_localidades"
            if isinstance(evidence.get("timestamp_utc"), str):
                details["fecha_consulta"] = local_date(evidence["timestamp_utc"])
            st.json(details)


def start_chat(state):
    state.chat_session_id = str(uuid4())
    state.turns = []
    state.pop("chat_id", None)
    state.pop("chat_token", None)
    state.pop("quote_delivery_by_quote", None)


def main():
    st.set_page_config(page_title="BoletoAI", page_icon="🎟️", layout="centered")
    state = st.session_state
    if "chat_session_id" not in state:
        start_chat(state)

    with st.sidebar:
        st.header("BoletoAI")
        st.caption("Sesión de navegación")
        if st.button("Nueva conversación"):
            start_chat(state)
            state.pop("checkout_order", None)
            st.rerun()

    st.title("🎟️ BoletoAI")
    st.caption("Catálogo ficticio de demostración · Sin pagos ni entradas reales")
    st.write("Explora eventos, compara localidades y consulta precios en pesos colombianos.")
    with st.expander("Ideas para empezar", expanded=not state.turns):
        for example in EXAMPLES:
            st.text(example)

    url = os.getenv("BOLETOAI_WEBHOOK_URL", "http://checkout:8000/chat")
    key = os.getenv("N8N_WEBHOOK_SECRET")
    chat_key = signing_key()
    if not key:
        st.warning("Falta configurar la conexión con n8n. Inicia el dashboard con Docker Compose.")
    elif not chat_key:
        st.warning("El chat no está disponible: falta configurar su firma interna.")
    for index, turn in enumerate(state.turns):
        with st.chat_message("user"):
            st.text(turn["message"])
        with st.chat_message("assistant"):
            if "response" in turn:
                st.text(turn["response"]["respuesta"])
                render_details(turn["response"])
            else:
                st.error(turn["error"])
                if index == len(state.turns) - 1 and st.button("Reintentar consulta", disabled=not (key and chat_key)):
                    query(turn, url, key, state.chat_session_id, chat_key)
                    st.rerun()

    message = st.chat_input("Pregunta por eventos, localidades o precios", max_chars=4000, disabled=not (key and chat_key))
    if key and chat_key and message and message.strip():
        turn = {"message": message.strip()}
        query(turn, url, key, state.chat_session_id, chat_key)
        state.turns.append(turn)
        st.rerun()


def query(turn, url, key, chat_id, chat_key):
    with st.spinner("Consultando el catálogo…"):
        try:
            turn["response"] = send_message(url, key, chat_id, chat_key, turn["message"])
            turn.pop("error", None)
        except ChatError as exc:
            turn["error"] = str(exc)


main()
