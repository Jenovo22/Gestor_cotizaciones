BEGIN;
DO $$
DECLARE
    v_session UUID := gen_random_uuid();
    v_other_session UUID := gen_random_uuid();
    v_event RECORD;
    v_quote RECORD;
    v_validated RECORD;
BEGIN
    SELECT evento_id, localidad INTO STRICT v_event
    FROM public.eventos_localidades
    WHERE fecha_hora > now() AND aforo_disponible > 0
    ORDER BY fecha_hora, evento_id, localidad LIMIT 1;
    INSERT INTO public.sesiones (session_id, token_hash, vence_en)
    VALUES (v_session, sha256(uuid_send(gen_random_uuid())), now()+interval '15 minutes'),
           (v_other_session, sha256(uuid_send(gen_random_uuid())), now()+interval '15 minutes');
    SELECT * INTO STRICT v_quote
    FROM public.calcular_cotizacion_exacta(v_session, v_event.evento_id, v_event.localidad, 1, NULL);

    SELECT * INTO STRICT v_validated
    FROM public.validar_envio_cotizacion_pdf(v_session, v_quote.cotizacion_id,
                                               '  Cliente   Ficticio Demo  ', TRUE);
    IF v_validated.nombre_completo <> 'Cliente Ficticio Demo'
       OR v_validated.confirmacion_explicita IS NOT TRUE
       OR v_validated.cotizacion_id <> v_quote.cotizacion_id THEN
        RAISE EXCEPTION 'Validated quote PDF request does not match the authorized quote/name';
    END IF;

    BEGIN
        PERFORM * FROM public.validar_envio_cotizacion_pdf(v_session, v_quote.cotizacion_id,
                                                           'Cliente Ficticio Demo', FALSE);
        RAISE EXCEPTION 'Missing confirmation unexpectedly accepted';
    EXCEPTION WHEN check_violation THEN
        NULL;
    END;

    BEGIN
        PERFORM * FROM public.validar_envio_cotizacion_pdf(v_session, v_quote.cotizacion_id,
                                                           'SoloNombre', TRUE);
        RAISE EXCEPTION 'Single-word customer name unexpectedly accepted';
    EXCEPTION WHEN check_violation THEN
        NULL;
    END;

    BEGIN
        PERFORM * FROM public.validar_envio_cotizacion_pdf(v_other_session, v_quote.cotizacion_id,
                                                           'Cliente Ficticio Demo', TRUE);
        RAISE EXCEPTION 'Cross-session quote unexpectedly accepted';
    EXCEPTION WHEN no_data_found THEN
        NULL;
    END;
END;
$$;
ROLLBACK;
