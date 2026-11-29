BEGIN;
SET LOCAL ROLE boletoai_user;

ALTER TABLE public.reservas
    ADD COLUMN pago_demo_confirmado_en TIMESTAMPTZ,
    ADD COLUMN cedula_hmac TEXT CHECK (cedula_hmac IS NULL OR cedula_hmac ~ '^[0-9a-f]{64}$');

INSERT INTO public.schema_migrations (version, description)
VALUES ('007', 'Record explicit simulated payment authorization and temporary identity fingerprint');
COMMIT;
