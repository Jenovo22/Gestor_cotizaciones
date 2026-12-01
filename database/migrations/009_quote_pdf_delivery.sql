BEGIN;
SET LOCAL ROLE boletoai_user;

CREATE TABLE public.quote_pdf_deliveries (
    delivery_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    cotizacion_id UUID NOT NULL,
    session_id UUID NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('SENDING', 'SENT', 'FAILED', 'UNCERTAIN')),
    telegram_message_id BIGINT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    sent_at TIMESTAMPTZ,
    FOREIGN KEY (cotizacion_id, session_id)
        REFERENCES public.cotizaciones (cotizacion_id, session_id) ON DELETE RESTRICT,
    CHECK (status <> 'SENT' OR (telegram_message_id IS NOT NULL AND sent_at IS NOT NULL)),
    CHECK (status = 'SENT' OR (telegram_message_id IS NULL AND sent_at IS NULL))
);

CREATE UNIQUE INDEX quote_pdf_delivery_no_duplicate_idx
    ON public.quote_pdf_deliveries (session_id, cotizacion_id)
    WHERE status IN ('SENDING', 'SENT', 'UNCERTAIN');

CREATE TABLE public.quote_pdf_ticket_codes (
    ticket_code TEXT PRIMARY KEY CHECK (ticket_code ~ '^DEMO-[A-F0-9]{32}$'),
    delivery_id UUID NOT NULL REFERENCES public.quote_pdf_deliveries (delivery_id) ON DELETE RESTRICT,
    ticket_number SMALLINT NOT NULL CHECK (ticket_number > 0),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (delivery_id, ticket_number)
);

CREATE INDEX quote_pdf_ticket_delivery_idx
    ON public.quote_pdf_ticket_codes (delivery_id, ticket_number);

INSERT INTO public.schema_migrations (version, description)
VALUES ('009', 'Fixed-chat Telegram PDF delivery for synthetic quote demonstrations');
COMMIT;
