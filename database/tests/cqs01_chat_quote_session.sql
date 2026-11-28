\set ON_ERROR_STOP on
BEGIN;

DO $$
DECLARE
    chat UUID := gen_random_uuid();
    checkout UUID := gen_random_uuid();
    nonce UUID := gen_random_uuid();
    signed_at BIGINT := floor(extract(epoch FROM clock_timestamp()));
    checkout_expiry TIMESTAMPTZ := now() + INTERVAL '8 minutes';
    old_chat_expiry TIMESTAMPTZ := now() - INTERVAL '1 minute';
    old_quote UUID;
    checkout_quote UUID;
    new_quote UUID;
    total BIGINT;
    stock INTEGER;
    reservation_count BIGINT;
BEGIN
    IF has_function_privilege('boletoai_tools_login', 'public.registrar_turno_chat(uuid,uuid,bigint)', 'EXECUTE')
       OR has_table_privilege('boletoai_tools_login', 'public.chat_turn_nonces', 'SELECT,INSERT,UPDATE,DELETE')
       OR has_table_privilege('boletoai_tools_login', 'public.sesiones', 'SELECT,INSERT,UPDATE,DELETE') THEN
        RAISE EXCEPTION 'Unexpected authorization function or session table access';
    END IF;

    SET LOCAL ROLE boletoai_user;
    INSERT INTO public.sesiones (session_id, token_hash, vence_en)
    VALUES (checkout, sha256(uuid_send(checkout)), checkout_expiry);
    SELECT aforo_disponible INTO STRICT stock FROM public.localidades
    WHERE evento_id = 'DEMO-008' AND localidad = 'General';
    SELECT count(*) INTO reservation_count FROM public.reservas;

    IF public.registrar_turno_chat(chat, gen_random_uuid(), signed_at - 120) IS NOT NULL
       OR public.registrar_turno_chat(chat, gen_random_uuid(), signed_at + 120) IS NOT NULL
       OR public.registrar_turno_chat(chat, nonce, signed_at) IS DISTINCT FROM chat THEN
        RAISE EXCEPTION 'Chat registration failed';
    END IF;
    SET LOCAL ROLE boletoai_tools_login;
    SELECT cotizacion_id INTO STRICT old_quote
    FROM public.calcular_cotizacion_exacta(chat, 'DEMO-008', 'General', 1, NULL);
    SELECT cotizacion_id INTO STRICT checkout_quote
    FROM public.calcular_cotizacion_exacta(checkout, 'DEMO-001', 'Platea', 1, NULL);
    RESET ROLE;

    IF NOT EXISTS (SELECT 1 FROM public.sesiones WHERE session_id = chat AND es_chat
                   AND vence_en = now() + INTERVAL '15 minutes') THEN
        RAISE EXCEPTION 'Chat marker or initial TTL is incorrect';
    END IF;
    -- Make the old chat and its quote expire without waiting for wall-clock time.
    UPDATE public.sesiones SET creada_en = now() - INTERVAL '1 hour',
        ultimo_uso = now() - INTERVAL '1 hour', vence_en = old_chat_expiry WHERE session_id = chat;
    UPDATE public.cotizaciones SET creada_en = old_chat_expiry - INTERVAL '15 minutes',
        vence_en = old_chat_expiry WHERE cotizacion_id = old_quote;

    SET LOCAL ROLE boletoai_user;
    IF public.registrar_turno_chat(chat, nonce, signed_at) IS NOT NULL
       OR public.registrar_turno_chat(checkout, gen_random_uuid(), signed_at) IS NOT NULL
       OR public.registrar_turno_chat(gen_random_uuid(), nonce, signed_at) IS NOT NULL THEN
        RAISE EXCEPTION 'Checkout session or reused nonce was authorized';
    END IF;
    RESET ROLE;
    IF NOT EXISTS (SELECT 1 FROM public.sesiones WHERE session_id = chat AND vence_en = old_chat_expiry
                   AND ultimo_uso = now() - INTERVAL '1 hour') THEN
        RAISE EXCEPTION 'Denied request altered the chat row';
    END IF;

    SET LOCAL ROLE boletoai_user;
    IF public.registrar_turno_chat(chat, gen_random_uuid(), signed_at) IS DISTINCT FROM chat THEN
        RAISE EXCEPTION 'Refresh from a new verified turn failed';
    END IF;
    SET LOCAL ROLE boletoai_tools_login;
    SELECT cotizacion_id, total_pagar INTO STRICT new_quote, total
    FROM public.calcular_cotizacion_exacta(chat, 'DEMO-008', 'General', 1, NULL);
    RESET ROLE;

    IF total <> 39998 OR NOT EXISTS (SELECT 1 FROM public.cotizaciones WHERE cotizacion_id = new_quote
            AND session_id = chat AND vence_en = now() + INTERVAL '15 minutes') THEN
        RAISE EXCEPTION 'Exact quote for one ticket was not persisted with the expected total/expiry';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM public.sesiones WHERE session_id = chat AND ultimo_uso = now()
                   AND vence_en = now() + INTERVAL '15 minutes')
       OR NOT EXISTS (SELECT 1 FROM public.sesiones WHERE session_id = checkout AND NOT es_chat
                      AND vence_en = checkout_expiry AND token_hash = sha256(uuid_send(checkout)))
       OR NOT EXISTS (SELECT 1 FROM public.cotizaciones WHERE cotizacion_id = old_quote AND vence_en = old_chat_expiry)
       OR NOT EXISTS (SELECT 1 FROM public.cotizaciones WHERE cotizacion_id = checkout_quote
                      AND vence_en = now() + INTERVAL '15 minutes')
       OR stock IS DISTINCT FROM (SELECT aforo_disponible FROM public.localidades
                                  WHERE evento_id = 'DEMO-008' AND localidad = 'General')
       OR reservation_count <> (SELECT count(*) FROM public.reservas) THEN
        RAISE EXCEPTION 'Refresh, checkout isolation, quote expiry, stock, or reservation regression';
    END IF;
END;
$$;

ROLLBACK;
\echo 'CQS-01 passed: registration/refresh, stale/reused nonce rejection, checkout isolation, Risas/General quote, unchanged expiry and stock'
