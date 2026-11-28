BEGIN;

CREATE OR REPLACE FUNCTION calcular_cotizacion_exacta(
    p_session_id UUID,
    p_evento_id TEXT,
    p_localidad TEXT,
    p_cantidad INTEGER,
    p_codigo_cupon TEXT DEFAULT NULL
)
RETURNS TABLE (
    cotizacion_id UUID,
    evento_id TEXT,
    localidad TEXT,
    cantidad SMALLINT,
    codigo_cupon TEXT,
    subtotal BIGINT,
    tarifa_servicio BIGINT,
    iva_servicio BIGINT,
    descuento BIGINT,
    total_pagar BIGINT,
    moneda TEXT,
    creada_en TIMESTAMPTZ,
    vence_en TIMESTAMPTZ
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
    v_session UUID;
    v_event_category TEXT;
    v_event_time TIMESTAMPTZ;
    v_price BIGINT;
    v_capacity INTEGER;
    v_coupon_code TEXT;
    v_coupon_percent NUMERIC(5, 2) := 0;
    v_subtotal BIGINT;
    v_fee BIGINT;
    v_tax BIGINT;
    v_discount BIGINT := 0;
    v_total BIGINT;
    v_quote_id UUID := gen_random_uuid();
    v_created_at TIMESTAMPTZ := now();
    v_expires_at TIMESTAMPTZ := now() + INTERVAL '15 minutes';
BEGIN
    IF p_cantidad NOT BETWEEN 1 AND 6 THEN
        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_QUANTITY';
    END IF;

    UPDATE public.sesiones AS s
    SET ultimo_uso = now()
    WHERE s.session_id = p_session_id AND s.vence_en > now()
    RETURNING s.session_id INTO v_session;
    IF NOT FOUND THEN
        RAISE EXCEPTION USING ERRCODE = '28000', MESSAGE = 'INVALID_OR_EXPIRED_SESSION';
    END IF;

    SELECT e.categoria, e.fecha_hora, l.precio_base, l.aforo_disponible
    INTO v_event_category, v_event_time, v_price, v_capacity
    FROM public.eventos AS e
    JOIN public.localidades AS l USING (evento_id)
    WHERE e.evento_id = p_evento_id AND l.localidad = p_localidad;
    IF NOT FOUND THEN
        RAISE EXCEPTION USING ERRCODE = 'P0002', MESSAGE = 'EVENT_LOCALITY_NOT_FOUND';
    END IF;
    IF v_event_time <= now() THEN
        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'EVENT_ALREADY_STARTED';
    END IF;
    IF v_capacity < p_cantidad THEN
        RAISE EXCEPTION USING ERRCODE = '23514', MESSAGE = 'INSUFFICIENT_CAPACITY';
    END IF;

    IF p_codigo_cupon IS NOT NULL AND length(trim(p_codigo_cupon)) > 0 THEN
        v_coupon_code := upper(trim(p_codigo_cupon));
        SELECT c.porcentaje_descuento
        INTO v_coupon_percent
        FROM public.cupones_descuento AS c
        WHERE c.codigo_cupon = v_coupon_code
          AND c.activo
          AND c.fecha_vencimiento > now()
          AND (c.aplica_categoria IS NULL OR c.aplica_categoria = v_event_category);
        IF NOT FOUND THEN
            RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_COUPON';
        END IF;
    ELSE
        v_coupon_code := NULL;
    END IF;

    v_subtotal := (v_price::NUMERIC * p_cantidad)::BIGINT;
    v_fee := round(v_subtotal::NUMERIC * 0.12)::BIGINT;
    v_tax := round(v_fee::NUMERIC * 0.19)::BIGINT;
    v_discount := round(v_subtotal::NUMERIC * v_coupon_percent / 100)::BIGINT;
    v_total := v_subtotal + v_fee + v_tax - v_discount;

    INSERT INTO public.cotizaciones (
        cotizacion_id, session_id, evento_id, localidad, cantidad, codigo_cupon,
        subtotal, tarifa_servicio, iva_servicio, descuento, total_pagar, moneda,
        creada_en, vence_en
    )
    VALUES (
        v_quote_id, v_session, p_evento_id, p_localidad, p_cantidad, v_coupon_code,
        v_subtotal, v_fee, v_tax, v_discount, v_total, 'COP', v_created_at, v_expires_at
    );

    RETURN QUERY SELECT
        v_quote_id, p_evento_id, p_localidad, p_cantidad::SMALLINT, v_coupon_code,
        v_subtotal, v_fee, v_tax, v_discount, v_total, 'COP'::TEXT, v_created_at, v_expires_at;
END;
$$;

ALTER FUNCTION calcular_cotizacion_exacta(UUID, TEXT, TEXT, INTEGER, TEXT) OWNER TO boletoai_user;
REVOKE ALL ON FUNCTION calcular_cotizacion_exacta(UUID, TEXT, TEXT, INTEGER, TEXT) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION calcular_cotizacion_exacta(UUID, TEXT, TEXT, INTEGER, TEXT) TO boletoai_tools;

INSERT INTO schema_migrations (version, description)
VALUES ('003', 'Qualify session update columns in exact quote function');

COMMIT;
