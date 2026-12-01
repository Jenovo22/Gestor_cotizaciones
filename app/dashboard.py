import os
from datetime import datetime
from uuid import uuid4
from zoneinfo import ZoneInfo

import streamlit as st

from app.webhook import ChatError, send_message
from app.chat_attestation import signing_key
from app.catalog_client import CatalogError, load_catalog


CATALOG_FIELDS = (
    "evento_id", "nombre_evento", "fecha_hora", "ciudad", "recinto",
    "localidad", "aforo_disponible", "precio_base",
)
TOOLS = {"consultar_catalogo_eventos", "calcular_cotizacion_exacta", "enviar_cotizacion_telegram"}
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
    delivery = data.get("resultado_envio_cotizacion")
    if isinstance(delivery, dict):
        status = delivery.get("estado")
        message_id = delivery.get("telegram_message_id")
        if status == "SENT" and type(message_id) is int and message_id > 0:
            st.success(f"Telegram confirmó el envío del PDF (mensaje {message_id}).")
        elif status == "FAILED":
            st.error(delivery.get("mensaje", "Telegram rechazó el envío del PDF."))
        elif status == "UNCERTAIN":
            st.warning(delivery.get("mensaje", "Telegram no confirmó el resultado; no se reintentará automáticamente."))
        elif status == "SENDING":
            st.info("El envío del PDF está en proceso.")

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
            st.info("La cotización es sintética, no reserva cupos y no constituye una compra. Si pedís el PDF por Telegram, el asistente te va a solicitar tu nombre completo y confirmación. Es un documento de demostración sin cobro.")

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


def render_database_view(state, url, service_key):
    st.subheader("Base de datos de demostración")
    st.caption("Catálogo sintético de solo lectura, consultado mediante el webhook autenticado de n8n.")
    refresh = st.button("Actualizar catálogo", key="refresh_database_catalog")
    if refresh or "database_catalog" not in state:
        with st.spinner("Consultando el catálogo…"):
            try:
                state.database_catalog = load_catalog(url, service_key)
                state.pop("database_catalog_error", None)
            except CatalogError as exc:
                state.database_catalog_error = str(exc)
                state.database_catalog = []

    if state.get("database_catalog_error"):
        st.error(state.database_catalog_error)
        return

    rows = state.get("database_catalog", [])
    if not rows:
        st.info("El catálogo no contiene registros sintéticos.")
        return

    cities = ["Todas", *sorted({row["ciudad"] for row in rows})]
    categories = ["Todas", *sorted({row["categoria"] for row in rows})]
    city_filter, category_filter = st.columns(2)
    city = city_filter.selectbox("Ciudad", cities, key="database_city_filter")
    category = category_filter.selectbox("Categoría", categories, key="database_category_filter")
    filtered = [row for row in rows
                if (city == "Todas" or row["ciudad"] == city)
                and (category == "Todas" or row["categoria"] == category)]
    event_count = len({row["evento_id"] for row in filtered})
    seats_available = sum(row["aforo_disponible"] for row in filtered)
    metric_event, metric_locality, metric_seats = st.columns(3)
    metric_event.metric("Eventos", event_count)
    metric_locality.metric("Localidades", len(filtered))
    metric_seats.metric("Cupos disponibles", seats_available)

    display_rows = [{
        "ID evento": row["evento_id"],
        "Evento": row["nombre_evento"],
        "Categoría": row["categoria"],
        "Ciudad": row["ciudad"],
        "Recinto": row["recinto"],
        "Fecha": local_date(row["fecha_hora"]),
        "Localidad": row["localidad"],
        "Precio base": cop(row["precio_base"]),
        "Aforo total": row["aforo_total"],
        "Aforo disponible": row["aforo_disponible"],
        "Edad mínima": row["edad_minima"],
        "Parqueadero": "Sí" if row["parqueadero"] else "No",
        "Accesibilidad": row["accesibilidad"] or "No informada",
        "Política de reembolso": row["politica_reembolso"],
        "Origen": row["origen_datos"],
    } for row in filtered]
    st.dataframe(display_rows, hide_index=True, width="stretch")


def start_chat(state):
    state.chat_session_id = str(uuid4())
    state.turns = []
    state.pop("chat_id", None)
    state.pop("chat_token", None)
    state.pop("quote_delivery_by_quote", None)


def main():
    st.set_page_config(page_title="BoletoAI", layout="centered")
    st.markdown(
        """
        <style>
        .block-container { padding-top: 2.5rem; padding-bottom: 3rem; }
        [data-testid="stSidebar"] { border-right: 1px solid rgba(128, 128, 128, 0.25); }
        [data-testid="stMetric"] {
            padding: 1rem;
            border: 1px solid rgba(128, 128, 128, 0.25);
            border-radius: 0.5rem;
        }
        [data-testid="stChatMessage"] { border-radius: 0.5rem; }
        </style>
        """,
        unsafe_allow_html=True,
    )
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

    st.title("BoletoAI")
    st.caption("Catálogo ficticio de demostración · Sin pagos ni entradas reales")
    page = st.radio("Vista", ["Chat", "Base de datos"], horizontal=True, label_visibility="collapsed")
    if page == "Base de datos":
        service_key = os.getenv("N8N_WEBHOOK_SECRET")
        catalog_url = os.getenv("BOLETOAI_CHECKOUT_URL", "http://n8n:5678/webhook/boletoai-compra")
        if not service_key:
            st.warning("Falta configurar la conexión interna con n8n.")
        else:
            render_database_view(state, catalog_url, service_key)
        return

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
