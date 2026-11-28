DO $$
DECLARE
    event_count INTEGER;
    locality_count INTEGER;
    synthetic_count INTEGER;
    city_count INTEGER;
    category_count INTEGER;
    view_count INTEGER;
    fixture_total BIGINT;
BEGIN
    SELECT count(*) INTO event_count FROM eventos;
    SELECT count(*) INTO locality_count FROM localidades;
    SELECT count(*) INTO synthetic_count FROM eventos WHERE origen_datos = 'sintetico';
    SELECT count(DISTINCT ciudad) INTO city_count FROM eventos;
    SELECT count(DISTINCT categoria) INTO category_count FROM eventos;
    SELECT count(*) INTO view_count FROM eventos_localidades;

    IF event_count <> 12 OR locality_count <> 24 OR synthetic_count <> 12 THEN
        RAISE EXCEPTION 'Unexpected catalog size or non-synthetic event found';
    END IF;
    IF city_count <> 4 OR category_count <> 4 OR view_count <> 24 THEN
        RAISE EXCEPTION 'Catalog distribution or compatibility view is incomplete';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM localidades WHERE aforo_disponible = 0)
       OR NOT EXISTS (SELECT 1 FROM localidades WHERE aforo_disponible > 0) THEN
        RAISE EXCEPTION 'Catalog must include both sold-out and available localities';
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM cupones_descuento
        WHERE codigo_cupon = 'VERANO10' AND activo AND fecha_vencimiento > now()
    ) OR NOT EXISTS (
        SELECT 1 FROM cupones_descuento
        WHERE codigo_cupon = 'VENCIDO20' AND fecha_vencimiento <= now()
    ) THEN
        RAISE EXCEPTION 'Expected active and expired coupon fixtures';
    END IF;

    SELECT subtotal + tarifa + iva - descuento
    INTO fixture_total
    FROM (
        SELECT
            subtotal,
            round(subtotal::NUMERIC * 0.12)::BIGINT AS tarifa,
            round(round(subtotal::NUMERIC * 0.12) * 0.19)::BIGINT AS iva,
            round(subtotal::NUMERIC * 0.10)::BIGINT AS descuento
        FROM (SELECT 2::BIGINT * precio_base AS subtotal FROM localidades WHERE evento_id = 'DEMO-001' AND localidad = 'Platea') AS base
    ) AS quote;
    IF fixture_total <> 250272 THEN
        RAISE EXCEPTION 'Expected pricing fixture total 250272 COP, got %', fixture_total;
    END IF;

    BEGIN
        INSERT INTO localidades (evento_id, localidad, precio_base, aforo_total, aforo_disponible)
        VALUES ('DEMO-001', 'INVALID-CAPACITY-TEST', 1, 1, 2);
        RAISE EXCEPTION 'Capacity CHECK constraint accepted aforo_disponible > aforo_total';
    EXCEPTION WHEN check_violation THEN
        NULL;
    END;
END;
$$;

SELECT
    (SELECT count(*) FROM eventos) AS eventos_sinteticos,
    (SELECT count(*) FROM localidades) AS localidades,
    (SELECT count(*) FROM cupones_descuento) AS cupones,
    (SELECT count(*) FROM localidades WHERE aforo_disponible = 0) AS localidades_agotadas,
    (SELECT count(DISTINCT ciudad) FROM eventos) AS ciudades;
