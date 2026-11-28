BEGIN;
SET LOCAL ROLE boletoai_user;

CREATE TABLE public.compras_demo (
    id UUID PRIMARY KEY,
    acceso_hash TEXT NOT NULL,
    enlace_hash TEXT NOT NULL UNIQUE,
    telefono_hash TEXT NOT NULL,
    cotizacion_id UUID NOT NULL UNIQUE REFERENCES public.cotizaciones,
    chat_pendiente BIGINT,
    chat_verificado BIGINT,
    codigo_reserva TEXT UNIQUE REFERENCES public.reservas,
    expira_en TIMESTAMPTZ NOT NULL
);

CREATE TABLE public.boletas_demo (
    codigo UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    reserva TEXT NOT NULL REFERENCES public.reservas,
    numero SMALLINT NOT NULL CHECK (numero BETWEEN 1 AND 6),
    UNIQUE (reserva, numero)
);

CREATE TABLE public.telegram_cursor_demo (
    bot_id BIGINT PRIMARY KEY,
    siguiente BIGINT NOT NULL DEFAULT 0
);

INSERT INTO public.schema_migrations (version, description)
VALUES ('005', 'Verified Telegram checkout and individual demo tickets');
COMMIT;
