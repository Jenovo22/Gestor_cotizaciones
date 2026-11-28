DO $$
BEGIN
    IF has_table_privilege(current_user, 'public.eventos', 'SELECT')
       OR has_table_privilege(current_user, 'public.reservas', 'INSERT') THEN
        RAISE EXCEPTION 'Database tool login has direct table access';
    END IF;
    IF NOT has_function_privilege(
        current_user,
        'public.consultar_catalogo_eventos(text,text,timestamptz,timestamptz,integer,bigint,text,integer)',
        'EXECUTE'
    ) OR NOT has_function_privilege(
        current_user,
        'public.calcular_cotizacion_exacta(uuid,text,text,integer,text)',
        'EXECUTE'
    ) THEN
        RAISE EXCEPTION 'Database tool login is missing a bounded function grant';
    END IF;
END;
$$;

SELECT count(*) AS searchable_available_localities
FROM public.consultar_catalogo_eventos(NULL, NULL, NULL, NULL, 1, NULL, 'total', 10);
