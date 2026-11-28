import os

import requests
import streamlit as st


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
                selected = st.selectbox("Evento y localidad", range(len(events)), format_func=labels.__getitem__)
                quantity = st.number_input("Cantidad de boletas", min_value=1, max_value=6, value=1, step=1)
                phone = st.text_input("Tu número de Telegram con código de país", placeholder="+57…", max_chars=30, type="password")
                if st.form_submit_button("Preparar compra"):
                    event = events[selected]
                    result = call_checkout(key, "preparar", evento_id=event["evento_id"], localidad=event["localidad"],
                                           cantidad=quantity, telefono=phone.strip())
                    if result:
                        state.checkout_order = result
                        st.rerun()

        if not order:
            return
        auth = {"compra": order["compra"], "acceso": order["acceso"]}
        st.text(f"{order['cantidad']} boleta(s) · Total de demostración: {cop(order['total'])}")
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
                    name = st.text_input("Titular", max_chars=120)
                    approved = st.checkbox("Confirmo el descuento de cupos y el envío de los QR. No se realizará un cobro.")
                    if st.form_submit_button("Confirmar compra demo"):
                        if not approved or not name.strip():
                            st.warning("Completa el titular y marca la confirmación.")
                        else:
                            result = call_checkout(key, "confirmar", titular=name.strip(), confirmacion=True, **auth)
                            if result:
                                order["recibo"] = result
                                st.rerun()
        else:
            st.success(f"Reserva demo {receipt['reserva']} · {receipt['cantidad']} QR generados")
            if receipt["entrega"] == "ENVIADO":
                st.success("Los QR se enviaron al chat de Telegram verificado.")
            elif receipt["entrega"] == "FALLIDO":
                st.warning("Telegram rechazó el envío. La reserva sigue confirmada.")
                if st.button("Reintentar envío"):
                    result = call_checkout(key, "confirmar", **auth)
                    if result:
                        order["recibo"] = result
                        st.rerun()
            else:
                st.info("Telegram no ha confirmado el envío. Revisa el chat antes de solicitar ayuda.")

        if st.button("Preparar otra compra"):
            state.pop("checkout_order", None)
            st.rerun()
