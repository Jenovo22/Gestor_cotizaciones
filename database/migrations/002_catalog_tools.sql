BEGIN;

CREATE ROLE boletoai_tools NOLOGIN;

CREATE FUNCTION consultar_catalogo_eventos(
    p_ciudad TEXT DEFAULT NULL,
    p_categoria TEXT DEFAULT NULL,
    p_fecha_desde TIMESTAMPTZ DEFAULT NULL,
    p_fecha_hasta TIMESTAMPTZ DEFAULT NULL,
    p_cantidad INTEGER DEFAULT 1,
    p_presupuesto_maximo BIGINT DEFAULT NULL,
    p_tipo_presupuesto TEXT DEFAULT 'total',
    p_limite INTEGER DEFAULT 10
)
RETURNS TABLE (
    evento_id TEXT,
    nombre_evento TEXT,
    categoria TEXT,
    ciudad TEXT,
    recinto TEXT,
    fecha_hora TIMESTAMPTZ,
    localidad TEXT,
    precio_base BIGINT,
    aforo_total INTEGER,
    aforo_disponible INTEGER,
    edad_minima SMALLINT,
    politica_reembolso TEXT,
    parqueadero BOOLEAN,
    accesibilidad TEXT,
    origen_datos TEXT,
    precio_total_estimado BIGINT
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
BEGIN
    IF p_cantidad NOT BETWEEN 1 AND 6 THEN
        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_QUANTITY';
    END IF;
    IF p_limite NOT BETWEEN 1 AND 50 THEN
        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_LIMIT';
    END IF;
    IF p_presupuesto_maximo IS NOT NULL AND p_presupuesto_maximo < 0 THEN
        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_BUDGET';
    END IF;
    IF p_tipo_presupuesto NOT IN ('total', 'por_persona') THEN
        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_BUDGET_TYPE';
    END IF;
    IF p_fecha_desde IS NOT NULL AND p_fecha_hasta IS NOT NULL AND p_fecha_desde > p_fecha_hasta THEN
        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_DATE_RANGE';
    END IF;
    IF p_categoria IS NOT NULL AND p_categoria NOT IN ('conciertos', 'teatro', 'comedia', 'deportes') THEN
        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_CATEGORY';
    END IF;

    RETURN QUERY
    SELECT
        e.evento_id,
        e.nombre_evento,
        e.categoria,
        e.ciudad,
        e.recinto,
        e.fecha_hora,
        l.localidad,
        l.precio_base,
        l.aforo_total,
        l.aforo_disponible,
        e.edad_minima,
        e.politica_reembolso,
        e.parqueadero,
        e.accesibilidad,
        e.origen_datos,
        precio.total_estimado
    FROM public.eventos AS e
    JOIN public.localidades AS l USING (evento_id)
    CROSS JOIN LATERAL (
        SELECT
            (l.precio_base::NUMERIC * p_cantidad)::BIGINT
            + round(l.precio_base::NUMERIC * p_cantidad * 0.12)::BIGINT
            + round(round(l.precio_base::NUMERIC * p_cantidad * 0.12) * 0.19)::BIGINT AS total_estimado
    ) AS precio
    WHERE e.fecha_hora > now()
      AND l.aforo_disponible >= p_cantidad
      AND (p_ciudad IS NULL OR lower(e.ciudad) = lower(trim(p_ciudad)))
      AND (p_categoria IS NULL OR e.categoria = p_categoria)
      AND (p_fecha_desde IS NULL OR e.fecha_hora >= p_fecha_desde)
      AND (p_fecha_hasta IS NULL OR e.fecha_hora <= p_fecha_hasta)
      AND (
          p_presupuesto_maximo IS NULL
          OR CASE p_tipo_presupuesto
              WHEN 'total' THEN precio.total_estimado <= p_presupuesto_maximo
              ELSE precio.total_estimado::NUMERIC / p_cantidad <= p_presupuesto_maximo
          END
      )
    ORDER BY e.fecha_hora, e.evento_id, l.localidad
    LIMIT p_limite;
END;
$$;

ALTER FUNCTION consultar_catalogo_eventos(TEXT, TEXT, TIMESTAMPTZ, TIMESTAMPTZ, INTEGER, BIGINT, TEXT, INTEGER)
    OWNER TO boletoai_user;
REVOKE ALL ON FUNCTION consultar_catalogo_eventos(TEXT, TEXT, TIMESTAMPTZ, TIMESTAMPTZ, INTEGER, BIGINT, TEXT, INTEGER) FROM PUBLIC;

CREATE FUNCTION calcular_cotizacion_exacta(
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

    UPDATE public.sesiones
    SET ultimo_uso = now()
    WHERE session_id = p_session_id AND vence_en > now()
    RETURNING session_id INTO v_session;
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

GRANT USAGE ON SCHEMA public TO boletoai_tools;
GRANT EXECUTE ON FUNCTION consultar_catalogo_eventos(TEXT, TEXT, TIMESTAMPTZ, TIMESTAMPTZ, INTEGER, BIGINT, TEXT, INTEGER) TO boletoai_tools;
GRANT EXECUTE ON FUNCTION calcular_cotizacion_exacta(UUID, TEXT, TEXT, INTEGER, TEXT) TO boletoai_tools;

INSERT INTO schema_migrations (version, description)
VALUES ('002', 'Parameterized catalog search and persisted exact quote tools');

COMMIT;
