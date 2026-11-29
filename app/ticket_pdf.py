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
