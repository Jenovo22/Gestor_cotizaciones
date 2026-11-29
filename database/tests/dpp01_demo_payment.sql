DO $$
DECLARE
    v_session UUID := gen_random_uuid();
    v_event RECORD;
    v_quote RECORD;
    v_candidate TEXT;
    v_code TEXT;
    v_constraint TEXT;
    v_index INTEGER;
    v_values TEXT[] := ARRAY[repeat('a', 63), repeat('a', 64), NULL];
    v_suffixes TEXT[] := ARRAY['A001', 'A002', 'A003'];
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_schema = 'public' AND table_name = 'reservas'
          AND column_name = 'pago_demo_confirmado_en' AND data_type = 'timestamp with time zone'
    ) THEN
        RAISE EXCEPTION 'Missing simulated-payment confirmation timestamp';
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_schema = 'public' AND table_name = 'reservas'
          AND column_name = 'cedula_hmac' AND data_type = 'text'
    ) THEN
        RAISE EXCEPTION 'Missing national-ID HMAC fingerprint';
    END IF;
    IF EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_schema = 'public' AND table_name = 'reservas'
          AND column_name IN ('cedula', 'national_id', 'documento_identidad')
    ) THEN
        RAISE EXCEPTION 'Raw national-ID column must not be stored';
    END IF;

    SELECT evento_id, nombre_evento, fecha_hora, recinto, localidad
    INTO STRICT v_event
    FROM public.eventos_localidades
    WHERE fecha_hora > now() AND aforo_disponible > 0
    ORDER BY fecha_hora, evento_id, localidad
    LIMIT 1;

    INSERT INTO public.sesiones (session_id, token_hash, vence_en)
    VALUES (v_session, sha256(uuid_send(gen_random_uuid()) || uuid_send(gen_random_uuid())), now() + interval '15 minutes');

    FOR v_index IN 1..3 LOOP
        SELECT * INTO STRICT v_quote
        FROM public.calcular_cotizacion_exacta(v_session, v_event.evento_id, v_event.localidad, 1, NULL);
        v_code := 'BOL-' || to_char(now() AT TIME ZONE 'America/Bogota', 'YYYYMMDD') || '-' || v_suffixes[v_index];
        v_candidate := v_values[v_index];

        IF v_index = 1 THEN
            BEGIN
                INSERT INTO public.reservas (
                    codigo_reserva, session_id, cotizacion_id, idempotency_key, evento_id, localidad,
                    cantidad, evento_nombre_snapshot, fecha_evento_snapshot, recinto_snapshot, localidad_snapshot,
                    nombre_comprador, subtotal, tarifa_servicio, iva_servicio, descuento, total_pagar, cedula_hmac
                ) VALUES (
                    v_code, v_session, v_quote.cotizacion_id, 'dpp01-test-key-' || v_index, v_event.evento_id,
                    v_event.localidad, 1, v_event.nombre_evento, v_event.fecha_hora, v_event.recinto, v_event.localidad,
                    'Synthetic Test', v_quote.subtotal, v_quote.tarifa_servicio, v_quote.iva_servicio,
                    v_quote.descuento, v_quote.total_pagar, v_candidate
                );
                RAISE EXCEPTION 'cedula_hmac accepted a 63-character value';
            EXCEPTION WHEN check_violation THEN
                GET STACKED DIAGNOSTICS v_constraint = CONSTRAINT_NAME;
                IF v_constraint <> 'reservas_cedula_hmac_check' THEN
                    RAISE EXCEPTION 'Invalid HMAC failed a different constraint: %', v_constraint;
                END IF;
            END;
        ELSE
            INSERT INTO public.reservas (
                codigo_reserva, session_id, cotizacion_id, idempotency_key, evento_id, localidad,
                cantidad, evento_nombre_snapshot, fecha_evento_snapshot, recinto_snapshot, localidad_snapshot,
                nombre_comprador, subtotal, tarifa_servicio, iva_servicio, descuento, total_pagar, cedula_hmac
            ) VALUES (
                v_code, v_session, v_quote.cotizacion_id, 'dpp01-test-key-' || v_index, v_event.evento_id,
                v_event.localidad, 1, v_event.nombre_evento, v_event.fecha_hora, v_event.recinto, v_event.localidad,
                'Synthetic Test', v_quote.subtotal, v_quote.tarifa_servicio, v_quote.iva_servicio,
                v_quote.descuento, v_quote.total_pagar, v_candidate
            );
        END IF;
    END LOOP;
END;
$$;
