import os

import requests
import streamlit as st

from app.personal_data import encrypt_personal_data


PERSONAL_WIDGET_KEYS = ("checkout_phone", "checkout_first_name", "checkout_last_name", "checkout_national_id")


def call_checkout(key, action, **fields):
    url = os.getenv("BOLETOAI_CHECKOUT_URL", "http://localhost:5678/webhook/boletoai-compra")
    try:
        response = requests.post(url, json={"accion": action, **fields}, headers={"X-BoletoAI-Key": key},
                                 timeout=(4, 45), allow_redirects=False)
        if not response.ok:
            raise ValueError
        result = response.json()
        if not isinstance(result, dict):
            raise ValueError
    except (requests.RequestException, ValueError):
        st.error("No se pudo contactar al flujo de compra de n8n.")
        return None
    if "error" in result:
        st.error(result["error"])
        return None
    return result


def render_quote_delivery(key, session_id, quote):
    quote_id = quote.get("cotizacion_id")
    if not isinstance(quote_id, str) or not key or not session_id:
        return
    state = st.session_state
    deliveries = state.setdefault("quote_delivery_by_quote", {})
    current = deliveries.get(quote_id)
    if not current or current.get("estado") in ("FAILED", "EXPIRED"):
        label = "Reintentar envío de cotización" if current else "Enviar cotización por Telegram"
        if st.button(label, key=f"quote_send_{quote_id}"):
            result = call_checkout(key, "preparar_entrega_cotizacion", session_id=session_id,
                                   cotizacion_id=quote_id)
            if result:
                deliveries[quote_id] = result
                st.rerun()
        return
    if current.get("estado") == "PENDING":
        st.link_button("Abrir el bot y pulsar Iniciar", current["enlace"])
        st.caption("La cotización se enviará al chat privado que inicia este enlace. No se solicita teléfono.")
        if st.button("Ya inicié el bot · consultar estado", key=f"quote_status_{quote_id}"):
            result = call_checkout(key, "estado_entrega_cotizacion", session_id=session_id,
                                   cotizacion_id=quote_id)
            if result:
                current["estado"] = result["estado"]
                st.rerun()
    elif current.get("estado") == "SENT":
        st.success("Cotización enviada al chat privado de Telegram.")
    elif current.get("estado") == "UNCERTAIN":
        st.warning("Telegram no confirmó el resultado. No se reenviará automáticamente; revisa el chat.")
    elif current.get("estado") == "SENDING":
        st.info("Telegram está procesando el envío.")


def _prepare_purchase(key):
    state = st.session_state
    event = state.checkout_events[state.checkout_event_selection]
    personal = {"telefono": state.checkout_phone.strip(), "nombre": state.checkout_first_name.strip(),
                "apellido": state.checkout_last_name.strip(), "cedula": state.checkout_national_id.strip()}
    try:
        encrypted = encrypt_personal_data(personal)
    except (OSError, ValueError):
        encrypted = None
        st.error("No está configurado el cifrado de datos personales.")
    finally:
        for widget_key in PERSONAL_WIDGET_KEYS:
            state[widget_key] = ""
    if encrypted is None:
        return
    result = call_checkout(key, "preparar", evento_id=event["evento_id"], localidad=event["localidad"],
                           cantidad=state.checkout_quantity, datos_personales_cifrados=encrypted)
    if result:
        result["datos_personales_cifrados"] = encrypted
        state.checkout_order = result


def _store_receipt(order, result):
    order["recibo"] = result
    if result.get("entrega") == "ENVIADO":
        order.pop("datos_personales_cifrados", None)


def retry_delivery(key, order):
    result = call_checkout(key, "confirmar", pago_demo_confirmado=True,
                           datos_personales_cifrados=order["datos_personales_cifrados"],
                           compra=order["compra"], acceso=order["acceso"])
    if result:
        _store_receipt(order, result)
    return result


def render_checkout(key, cop):
    with st.expander("Comprar boletas de demostración"):
        st.caption("Sin cobro. Recibirás un QR distinto por boleta en el chat de Telegram verificado.")
        state = st.session_state
        if not key:
            return
        if st.button("Cargar eventos disponibles"):
            result = call_checkout(key, "catalogo")
            if result is not None:
                state.checkout_events = result.get("eventos", [])
                if not state.checkout_events:
                    st.info("No hay localidades con cupo en el catálogo actual.")

        order = state.get("checkout_order")
        events = state.get("checkout_events", [])
        if not order and events:
            labels = [f"{row['nombre_evento']} · {row['ciudad']} · {row['localidad']}" for row in events]
            with st.form("prepare_checkout", clear_on_submit=True):
                st.selectbox("Evento y localidad", range(len(events)), format_func=labels.__getitem__,
                             key="checkout_event_selection")
                st.number_input("Cantidad de boletas", min_value=1, max_value=6, value=1, step=1,
                                key="checkout_quantity")
                st.text_input("Tu número de Telegram con código de país", placeholder="+57…", max_chars=30,
                              type="password", key="checkout_phone")
                st.text_input("Nombre", max_chars=60, key="checkout_first_name")
                st.text_input("Apellido", max_chars=60, key="checkout_last_name")
                st.text_input("Cédula", max_chars=30, type="password", key="checkout_national_id")
                st.form_submit_button("Preparar compra", on_click=_prepare_purchase, args=(key,))

        if not order:
            return
        auth = {"compra": order["compra"], "acceso": order["acceso"]}
        st.text(f"{order['cantidad']} boleta(s) · Total de demostración: {cop(order['total'])} · Sin cobro")
        receipt = order.get("recibo")
        if not receipt:
            st.link_button("Abrir el bot de Telegram", order["enlace"])
            st.caption("Pulsa Iniciar en Telegram. Si el bot aún no muestra el botón de contacto, vuelve aquí y pulsa Verificar Telegram. Comparte tu propio contacto y pulsa Verificar Telegram otra vez.")
            if st.button("Verificar Telegram"):
                result = call_checkout(key, "estado", **auth)
                if result:
                    order["verificado"] = result["verificado"] and not result["vencida"]
                    if result["vencida"]:
                        st.warning("La compra venció. Prepara otra.")
                    elif not result["verificado"]:
                        st.info("Todavía no se ha verificado el contacto.")
            if order.get("verificado"):
                with st.form("confirm_checkout", clear_on_submit=True):
                    approved = st.checkbox("Confirmo el registro de la compra demo. Es una simulación, no se realizará ningún cobro.")
                    if st.form_submit_button("Confirmar pago simulado (sin cobro)"):
                        if not approved:
                            st.warning("Marca la confirmación explícita del pago simulado.")
                        else:
                            result = call_checkout(key, "confirmar", pago_demo_confirmado=True,
                                                   datos_personales_cifrados=order["datos_personales_cifrados"], **auth)
                            if result:
                                _store_receipt(order, result)
                                st.rerun()
        else:
            st.success(f"Reserva demo {receipt['reserva']} · {receipt['cantidad']} QR generados")
            if receipt["entrega"] == "ENVIADO":
                st.success("Los QR se enviaron al chat de Telegram verificado.")
            elif receipt["entrega"] == "FALLIDO":
                st.warning("Telegram rechazó el envío. La reserva sigue confirmada.")
                if st.button("Reintentar envío"):
                    result = retry_delivery(key, order)
                    if result:
                        st.rerun()
            else:
                st.info("Telegram no ha confirmado el envío. Revisa el chat antes de solicitar ayuda.")

        if st.button("Preparar otra compra"):
            for widget_key in PERSONAL_WIDGET_KEYS:
                state.pop(widget_key, None)
            order.pop("datos_personales_cifrados", None)
            state.pop("checkout_order", None)
            st.rerun()
