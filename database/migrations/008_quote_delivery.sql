BEGIN;
SET LOCAL ROLE boletoai_user;

CREATE TABLE public.quote_delivery_intents (
    intent_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    cotizacion_id UUID NOT NULL,
    session_id UUID NOT NULL,
    token_hash BYTEA NOT NULL UNIQUE CHECK (octet_length(token_hash) = 32),
    expires_at TIMESTAMPTZ NOT NULL,
    status TEXT NOT NULL DEFAULT 'PENDING'
        CHECK (status IN ('PENDING', 'SENDING', 'SENT', 'FAILED', 'UNCERTAIN', 'EXPIRED')),
    chat_id BIGINT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    consumed_at TIMESTAMPTZ,
    sent_at TIMESTAMPTZ,
    telegram_message_id BIGINT,
    FOREIGN KEY (cotizacion_id, session_id)
        REFERENCES public.cotizaciones (cotizacion_id, session_id) ON DELETE RESTRICT,
    CHECK (expires_at > created_at),
    CHECK (status NOT IN ('SENDING', 'SENT', 'FAILED', 'UNCERTAIN') OR consumed_at IS NOT NULL),
    CHECK (status NOT IN ('SENDING', 'SENT', 'FAILED', 'UNCERTAIN') OR chat_id IS NOT NULL)
);
CREATE INDEX quote_delivery_pending_token_idx
    ON public.quote_delivery_intents (token_hash, expires_at) WHERE status = 'PENDING';
CREATE INDEX quote_delivery_owner_idx
    ON public.quote_delivery_intents (session_id, cotizacion_id, created_at DESC);

CREATE FUNCTION public.enforce_quote_delivery_expiry()
RETURNS TRIGGER LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
DECLARE
    quote_expiry TIMESTAMPTZ;
BEGIN
    SELECT vence_en INTO quote_expiry FROM public.cotizaciones
    WHERE cotizacion_id = NEW.cotizacion_id AND session_id = NEW.session_id;
    IF quote_expiry IS NOT NULL AND NEW.expires_at > quote_expiry THEN
        RAISE EXCEPTION 'Quote delivery expiry exceeds quote expiry' USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$$;
CREATE TRIGGER quote_delivery_expiry_guard
    BEFORE INSERT OR UPDATE OF cotizacion_id, session_id, expires_at
    ON public.quote_delivery_intents FOR EACH ROW
    EXECUTE FUNCTION public.enforce_quote_delivery_expiry();

INSERT INTO public.schema_migrations (version, description)
VALUES ('008', 'One-use private Telegram delivery intents for persisted quotes');
COMMIT;
