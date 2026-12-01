DO $$
DECLARE
    v_session UUID := gen_random_uuid();
    v_event RECORD;
    v_quote RECORD;
    v_first_delivery UUID;
    v_retry_delivery UUID;
BEGIN
    SELECT evento_id, localidad INTO STRICT v_event
    FROM public.eventos_localidades
    WHERE fecha_hora > now() AND aforo_disponible > 0
    ORDER BY fecha_hora, evento_id, localidad LIMIT 1;

    INSERT INTO public.sesiones (session_id, token_hash, vence_en)
    VALUES (v_session, sha256(uuid_send(gen_random_uuid())), now() + interval '15 minutes');
    SELECT * INTO STRICT v_quote
    FROM public.calcular_cotizacion_exacta(v_session, v_event.evento_id, v_event.localidad, 2, NULL);

    INSERT INTO public.quote_pdf_deliveries (cotizacion_id, session_id, status)
    VALUES (v_quote.cotizacion_id, v_session, 'SENDING')
    RETURNING delivery_id INTO v_first_delivery;
    INSERT INTO public.quote_pdf_ticket_codes (ticket_code, delivery_id, ticket_number)
    VALUES ('DEMO-00000000000000000000000000000001', v_first_delivery, 1),
           ('DEMO-00000000000000000000000000000002', v_first_delivery, 2);

    BEGIN
        INSERT INTO public.quote_pdf_ticket_codes (ticket_code, delivery_id, ticket_number)
        VALUES ('DEMO-00000000000000000000000000000001', v_first_delivery, 3);
        RAISE EXCEPTION 'Duplicate demonstration ticket code unexpectedly accepted';
    EXCEPTION WHEN unique_violation THEN
        NULL;
    END;

    BEGIN
        INSERT INTO public.quote_pdf_deliveries (cotizacion_id, session_id, status)
        VALUES (v_quote.cotizacion_id, v_session, 'SENDING');
        RAISE EXCEPTION 'Concurrent duplicate delivery unexpectedly accepted';
    EXCEPTION WHEN unique_violation THEN
        NULL;
    END;

    UPDATE public.quote_pdf_deliveries SET status = 'FAILED'
    WHERE delivery_id = v_first_delivery;
    INSERT INTO public.quote_pdf_deliveries (cotizacion_id, session_id, status)
    VALUES (v_quote.cotizacion_id, v_session, 'SENDING')
    RETURNING delivery_id INTO v_retry_delivery;
    UPDATE public.quote_pdf_deliveries SET status = 'SENT', telegram_message_id = 12345, sent_at = now()
    WHERE delivery_id = v_retry_delivery;

    BEGIN
        INSERT INTO public.quote_pdf_deliveries (cotizacion_id, session_id, status)
        VALUES (v_quote.cotizacion_id, v_session, 'SENDING');
        RAISE EXCEPTION 'Duplicate sent PDF delivery unexpectedly accepted';
    EXCEPTION WHEN unique_violation THEN
        NULL;
    END;
END;
$$;
