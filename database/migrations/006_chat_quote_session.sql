BEGIN;
SET LOCAL ROLE boletoai_user;

ALTER TABLE public.sesiones ADD COLUMN es_chat BOOLEAN NOT NULL DEFAULT false;

CREATE TABLE public.chat_turn_nonces (
    nonce UUID PRIMARY KEY,
    signed_at BIGINT NOT NULL
);
CREATE INDEX ON public.chat_turn_nonces (signed_at);

-- Called only by the trusted verifier after checking the turn's HMAC.
CREATE FUNCTION public.registrar_turno_chat(p_session_id UUID, p_nonce UUID, p_signed_at BIGINT)
RETURNS UUID
LANGUAGE plpgsql
SET search_path = pg_catalog, pg_temp
AS $$
DECLARE
    v_session UUID;
    v_second BIGINT := floor(extract(epoch FROM clock_timestamp()));
BEGIN
    IF p_session_id IS NULL OR p_nonce IS NULL OR p_signed_at IS NULL
       OR p_signed_at NOT BETWEEN v_second - 60 AND v_second + 5 THEN
        RETURN NULL;
    END IF;

    INSERT INTO public.chat_turn_nonces (nonce, signed_at) VALUES (p_nonce, p_signed_at)
    ON CONFLICT (nonce) DO NOTHING;
    IF NOT FOUND THEN
        RETURN NULL;
    END IF;
    -- Recheck after any lock wait. Retain claims well past their validity window.
    v_second := floor(extract(epoch FROM clock_timestamp()));
    IF p_signed_at NOT BETWEEN v_second - 60 AND v_second + 5 THEN
        RETURN NULL;
    END IF;
    DELETE FROM public.chat_turn_nonces WHERE signed_at < v_second - 300;

    -- token_hash is required by the shared schema; the random placeholder never authenticates chat.
    INSERT INTO public.sesiones AS s (session_id, token_hash, es_chat, vence_en)
    VALUES (p_session_id, sha256(uuid_send(gen_random_uuid()) || uuid_send(gen_random_uuid())),
            true, now() + INTERVAL '15 minutes')
    ON CONFLICT (session_id) DO UPDATE
    SET ultimo_uso = GREATEST(s.ultimo_uso, EXCLUDED.ultimo_uso),
        vence_en = GREATEST(s.vence_en, EXCLUDED.vence_en)
    WHERE s.es_chat
    RETURNING s.session_id INTO v_session;
    RETURN v_session;
END;
$$;

REVOKE ALL ON FUNCTION public.registrar_turno_chat(UUID, UUID, BIGINT) FROM PUBLIC;

INSERT INTO public.schema_migrations (version, description)
VALUES ('006', 'Register chat quotation sessions and consume verified turns');
COMMIT;
