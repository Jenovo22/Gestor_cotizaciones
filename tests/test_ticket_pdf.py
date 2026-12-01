import re
import unittest
from datetime import datetime, timezone
from unittest.mock import patch

from app import ticket_pdf


class TicketPdfTests(unittest.TestCase):
    def test_renders_one_page_per_ticket_with_ticket_data_and_unique_opaque_qrs(self):
        codes = ["BOL-20261128-A1B2", "BOL-20261128-C3D4"]
        with patch.object(ticket_pdf, "_qr_png", wraps=ticket_pdf._qr_png) as qr:
            document = ticket_pdf.render_ticket_pdf(
                tickets=codes, first_name="José María", last_name="Peña-López",
                national_id="00123456789", event_name="Concierto: Año Nuevo",
                event_date=datetime(2027, 1, 2, 1, 30, tzinfo=timezone.utc),
                venue="Teatro José Asunción", locality="Platea preferencial",
            )

        self.assertTrue(document.startswith(b"%PDF-"))
        self.assertEqual(len(re.findall(rb"/Type\s*/Page\b", document)), len(codes))
        self.assertEqual([call.args[0] for call in qr.call_args_list], codes)
        text = document.decode("latin-1")
        for value in ("José María", "Peña-López", "00123456789", "Concierto: Año Nuevo",
                      "Teatro José Asunción", "Platea preferencial", *codes,
                      "SIN COBRO", "NO ES UNA ENTRADA PAGADA"):
            self.assertIn(value, text)

    def test_long_names_remain_on_one_page_per_ticket(self):
        document = ticket_pdf.render_ticket_pdf(
            tickets=["ticket-one", "ticket-two"], first_name="Á" * 60, last_name="Ñ" * 60,
            national_id="123456789", event_name="Evento " + "É" * 90,
            event_date="2027-01-02 20:00", venue="Recinto " + "Ó" * 100,
            locality="Localidad " + "Ú" * 100,
        )
        self.assertEqual(len(re.findall(rb"/Type\s*/Page\b", document)), 2)
        self.assertLess(len(document), 50 * 1024 * 1024)

    def test_requires_at_least_one_ticket(self):
        with self.assertRaises(ValueError):
            ticket_pdf.render_ticket_pdf(tickets=[], first_name="A", last_name="B", national_id="12345",
                                         event_name="Event", event_date="date", venue="Venue", locality="Locality")

    def test_rejects_text_outside_the_builtin_font_encoding(self):
        for first_name in ("Ana🙂", "Ana€"):
            with self.subTest(first_name=first_name), self.assertRaisesRegex(ValueError, "First name contains characters"):
                ticket_pdf.render_ticket_pdf(tickets=["ticket"], first_name=first_name, last_name="Pérez",
                                             national_id="123456789", event_name="Event", event_date="date",
                                             venue="Venue", locality="Locality")

    def test_quote_pdf_contains_customer_quote_and_one_unique_qr_per_entry(self):
        codes = ["DEMO-A1B2C3D4", "DEMO-E5F6A7B8"]
        with patch.object(ticket_pdf, "_qr_png", wraps=ticket_pdf._qr_png) as qr:
            document = ticket_pdf.render_quote_pdf(
                ticket_codes=codes, customer_name="Cliente Ficticio Demo",
                event_name="Concierto de Prueba DEMO",
                event_date=datetime(2030, 5, 6, 23, 0, tzinfo=timezone.utc),
                locality="Platea", quantity=2, quoted_total=250272,
            )

        self.assertTrue(document.startswith(b"%PDF-"))
        self.assertEqual(len(re.findall(rb"/Type\s*/Page\b", document)), 2)
        self.assertEqual([call.args[0] for call in qr.call_args_list], codes)
        text = document.decode("latin-1")
        for value in ("Cliente Ficticio Demo", "Concierto de Prueba DEMO", "Platea",
                      "Cantidad de entradas", "250.272 COP", *codes,
                      "SIN COBRO", "NO ES UNA ENTRADA VÁLIDA"):
            self.assertIn(value, text)

    def test_quote_pdf_rejects_duplicate_codes_and_quantity_mismatch(self):
        with self.assertRaisesRegex(ValueError, "unique"):
            ticket_pdf.render_quote_pdf(
                ticket_codes=["DEMO-DUPLICATE", "DEMO-DUPLICATE"], customer_name="Cliente Ficticio",
                event_name="Evento DEMO", event_date="2030-01-01", locality="Platea",
                quantity=2, quoted_total=100000,
            )
        with self.assertRaisesRegex(ValueError, "match quote quantity"):
            ticket_pdf.render_quote_pdf(
                ticket_codes=["DEMO-ONE"], customer_name="Cliente Ficticio",
                event_name="Evento DEMO", event_date="2030-01-01", locality="Platea",
                quantity=2, quoted_total=100000,
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
