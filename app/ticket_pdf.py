"""In-memory renderer for demo tickets."""

from datetime import datetime
from io import BytesIO
from zoneinfo import ZoneInfo

import qrcode
from fpdf import FPDF


def supports_pdf_text(value):
    """Built-in Helvetica uses latin-1; reject text it cannot represent."""
    if not isinstance(value, str) or any(ord(char) < 32 or ord(char) == 127 for char in value):
        return False
    try:
        value.encode("latin-1")
    except UnicodeEncodeError:
        return False
    return True


def validate_pdf_text(value, field):
    if not supports_pdf_text(value):
        raise ValueError(f"{field} contains characters unsupported by the ticket PDF font")


def _display_date(value):
    if isinstance(value, datetime):
        if value.tzinfo is not None:
            value = value.astimezone(ZoneInfo("America/Bogota"))
        return value.strftime("%d/%m/%Y %H:%M")
    return str(value)


def _qr_png(code):
    image = qrcode.make(code)
    output = BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


def render_ticket_pdf(*, tickets, first_name, last_name, national_id, event_name,
                      event_date, venue, locality):
    """Return one-page-per-ticket PDF bytes; QR content is only each opaque code."""
    if not tickets:
        raise ValueError("At least one ticket is required")
    text_fields = ((first_name, "First name"), (last_name, "Last name"), (national_id, "National ID"),
                   (event_name, "Event name"), (_display_date(event_date), "Event date"),
                   (venue, "Venue"), (locality, "Locality"), *((str(code), "Ticket code") for code in tickets))
    for value, label in text_fields:
        validate_pdf_text(value, label)

    pdf = FPDF(format="A4")
    pdf.set_compression(False)
    pdf.set_auto_page_break(auto=True, margin=16)
    for code in tickets:
        pdf.add_page()
        pdf.set_font("Helvetica", "B", 20)
        pdf.cell(0, 13, "BoletoAI - BOLETA DE DEMOSTRACIÓN", new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("Helvetica", "", 12)
        pdf.multi_cell(0, 7, "SIMULACIÓN · SIN COBRO · NO ES UNA ENTRADA PAGADA")
        pdf.ln(5)
        pdf.set_font("Helvetica", "B", 15)
        pdf.multi_cell(0, 8, f"{event_name}")
        pdf.set_font("Helvetica", "", 12)
        for label, value in (("Fecha", _display_date(event_date)), ("Recinto", venue),
                             ("Localidad", locality), ("Titular", f"{first_name} {last_name}"),
                             ("Cédula", national_id), ("Código de boleta", code)):
            pdf.set_font("Helvetica", "B", 11)
            pdf.write(7, f"{label}: ")
            pdf.set_font("Helvetica", "", 11)
            pdf.multi_cell(0, 7, str(value))
        qr = BytesIO(_qr_png(str(code)))
        pdf.image(qr, x=75, y=pdf.get_y() + 8, w=60, h=60)

    result = pdf.output()
    return bytes(result)


def render_quote_pdf(*, ticket_codes, customer_name, event_name, event_date,
                     locality, quantity, quoted_total):
    """Render a demonstration quote with one unique QR code per quoted entry."""
    if type(quantity) is not int or quantity < 1 or len(ticket_codes) != quantity:
        raise ValueError("Ticket code count must match quote quantity")
    if len(set(ticket_codes)) != quantity:
        raise ValueError("Ticket codes must be unique")
    if type(quoted_total) is not int or quoted_total < 0:
        raise ValueError("Quoted total must be a non-negative COP integer")

    date = _display_date(event_date)
    for value, label in (
        (customer_name, "Customer name"), (event_name, "Event name"),
        (date, "Event date"), (locality, "Locality"),
        *((str(code), "Ticket code") for code in ticket_codes),
    ):
        validate_pdf_text(value, label)

    total = f"{quoted_total:,}".replace(",", ".")
    pdf = FPDF(format="A4")
    pdf.set_compression(False)
    pdf.set_auto_page_break(auto=True, margin=16)
    for code in ticket_codes:
        pdf.add_page()
        pdf.set_font("Helvetica", "B", 20)
        pdf.cell(0, 13, "BoletoAI - COTIZACIÓN DE DEMOSTRACIÓN", new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("Helvetica", "", 12)
        pdf.multi_cell(0, 7, "SIMULACIÓN · SIN COBRO · NO ES UNA ENTRADA VÁLIDA")
        pdf.ln(5)
        pdf.set_font("Helvetica", "B", 15)
        pdf.multi_cell(0, 8, event_name)
        pdf.set_font("Helvetica", "", 12)
        for label, value in (
            ("Cliente", customer_name), ("Fecha", date), ("Localidad", locality),
            ("Cantidad de entradas", str(quantity)),
            ("Valor cotizado total", f"{total} COP"), ("Código único", code),
        ):
            pdf.set_font("Helvetica", "B", 11)
            pdf.write(7, f"{label}: ")
            pdf.set_font("Helvetica", "", 11)
            pdf.multi_cell(0, 7, value)
        qr = BytesIO(_qr_png(str(code)))
        pdf.image(qr, x=75, y=pdf.get_y() + 8, w=60, h=60)

    return bytes(pdf.output())
