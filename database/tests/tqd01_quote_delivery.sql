DO $$
DECLARE
    v_session UUID := gen_random_uuid();
    v_other_session UUID := gen_random_uuid();
    v_event RECORD;
    v_quote RECORD;
    v_intent UUID;
    v_token BYTEA := sha256(uuid_send(gen_random_uuid()) || uuid_send(gen_random_uuid()));
    v_failed BOOLEAN := false;
BEGIN
    SELECT evento_id, localidad INTO STRICT v_event
    FROM public.eventos_localidades WHERE fecha_hora > now() AND aforo_disponible > 0
    ORDER BY fecha_hora, evento_id, localidad LIMIT 1;
    INSERT INTO public.sesiones(session_id, token_hash, vence_en)
    VALUES (v_session, sha256(uuid_send(gen_random_uuid()) || uuid_send(gen_random_uuid())), now()+interval '15 minutes'),
           (v_other_session, sha256(uuid_send(gen_random_uuid()) || uuid_send(gen_random_uuid())), now()+interval '15 minutes');
    SELECT * INTO STRICT v_quote FROM public.calcular_cotizacion_exacta(v_session, v_event.evento_id, v_event.localidad, 1, NULL);

    BEGIN
        INSERT INTO public.quote_delivery_intents(cotizacion_id, session_id, token_hash, expires_at)
        VALUES (v_quote.cotizacion_id, v_other_session, v_token, now()+interval '1 minute');
        RAISE EXCEPTION 'Cross-session quote delivery intent unexpectedly accepted';
    EXCEPTION WHEN foreign_key_violation THEN
        NULL;
    END;

    BEGIN
        INSERT INTO public.quote_delivery_intents(cotizacion_id, session_id, token_hash, expires_at)
        VALUES (v_quote.cotizacion_id, v_session, v_token, v_quote.vence_en + interval '1 second');
        RAISE EXCEPTION 'Intent longer than quote unexpectedly accepted';
    EXCEPTION WHEN check_violation THEN
        NULL;
    END;

    INSERT INTO public.quote_delivery_intents(cotizacion_id, session_id, token_hash, expires_at)
    VALUES (v_quote.cotizacion_id, v_session, v_token, LEAST(v_quote.vence_en, now()+interval '1 minute'))
    RETURNING intent_id INTO v_intent;
    UPDATE public.quote_delivery_intents SET status='SENDING', chat_id=42, consumed_at=now()
    WHERE intent_id=v_intent AND status='PENDING';
    UPDATE public.quote_delivery_intents SET status='SENDING', chat_id=43, consumed_at=now()
    WHERE intent_id=v_intent AND status='PENDING';
    IF (SELECT chat_id FROM public.quote_delivery_intents WHERE intent_id=v_intent) <> 42 THEN
        RAISE EXCEPTION 'One-use claim changed its bound private chat';
    END IF;
    BEGIN
        INSERT INTO public.quote_delivery_intents(cotizacion_id, session_id, token_hash, expires_at)
        VALUES (v_quote.cotizacion_id, v_session, v_token, LEAST(v_quote.vence_en, now()+interval '1 minute'));
        RAISE EXCEPTION 'Token replay unexpectedly accepted';
    EXCEPTION WHEN unique_violation THEN
        NULL;
    END;
END;
$$;
