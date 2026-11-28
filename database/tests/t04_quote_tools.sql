\set ON_ERROR_STOP on

BEGIN;

DO $$
BEGIN
    IF has_table_privilege('boletoai_tools', 'public.eventos', 'SELECT')
       OR has_table_privilege('boletoai_tools', 'public.reservas', 'INSERT') THEN
        RAISE EXCEPTION 'Tool role has direct table privileges';
    END IF;
    IF NOT has_function_privilege(
        'boletoai_tools',
        'public.calcular_cotizacion_exacta(uuid,text,text,integer,text)',
        'EXECUTE'
    ) THEN
        RAISE EXCEPTION 'Tool role cannot execute the bounded quote function';
    END IF;
END;
$$;

SET ROLE boletoai_user;
INSERT INTO public.sesiones (token_hash, vence_en)
VALUES (decode(repeat('a', 64), 'hex'), now() + INTERVAL '1 hour')
RETURNING session_id \gset
RESET ROLE;

SET ROLE boletoai_tools;
SELECT count(*) > 0 AS search_found_available_events
FROM public.consultar_catalogo_eventos('Bogotá', 'conciertos', NULL, NULL, 2, NULL, 'total', 10)
\gset
\if :search_found_available_events
    \echo 'Parameterized catalog search passed'
\else
    \echo 'Catalog search did not return expected available synthetic events'
    \quit 1
\endif

SELECT total_pagar = 250272
   AND subtotal = 240000
   AND tarifa_servicio = 28800
   AND iva_servicio = 5472
   AND descuento = 24000 AS quote_matches_reference_fixture
FROM public.calcular_cotizacion_exacta(:'session_id', 'DEMO-001', 'Platea', 2, 'VERANO10')
\gset
\if :quote_matches_reference_fixture
    \echo 'Persisted quote matches the 250272 COP reference fixture'
\else
    \echo 'Exact quote did not match the 250272 COP reference fixture'
    \quit 1
\endif

SELECT set_config('boletoai.test_session_id', :'session_id', true);
DO $$
DECLARE
    v_session UUID := current_setting('boletoai.test_session_id')::UUID;
BEGIN
    BEGIN
        PERFORM * FROM public.calcular_cotizacion_exacta(v_session, 'DEMO-001', 'Platea', 2, 'VENCIDO20');
        RAISE EXCEPTION 'Expected expired coupon to be rejected';
    EXCEPTION WHEN SQLSTATE '22023' THEN
        IF SQLERRM <> 'INVALID_COUPON' THEN RAISE; END IF;
    END;

    BEGIN
        PERFORM * FROM public.calcular_cotizacion_exacta(v_session, 'DEMO-002', 'General', 1, NULL);
        RAISE EXCEPTION 'Expected sold-out locality to be rejected';
    EXCEPTION WHEN SQLSTATE '23514' THEN
        IF SQLERRM <> 'INSUFFICIENT_CAPACITY' THEN RAISE; END IF;
    END;

    BEGIN
        PERFORM * FROM public.calcular_cotizacion_exacta(v_session, 'DEMO-001', 'Platea', 7, NULL);
        RAISE EXCEPTION 'Expected quantity above six to be rejected';
    EXCEPTION WHEN SQLSTATE '22023' THEN
        IF SQLERRM <> 'INVALID_QUANTITY' THEN RAISE; END IF;
    END;
END;
$$;
\echo 'Expired coupon, sold-out capacity, and invalid quantity checks passed'
RESET ROLE;

SELECT count(*) = 1 AS quote_was_persisted
FROM public.cotizaciones
WHERE session_id = :'session_id'
\gset
\if :quote_was_persisted
    \echo 'Quote persistence passed'
\else
    \echo 'Quote was not persisted for the requesting session'
    \quit 1
\endif

ROLLBACK;
