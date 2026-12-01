BEGIN;
SET LOCAL ROLE boletoai_user;

CREATE FUNCTION public.validar_envio_cotizacion_pdf(
    p_session_id UUID,
    p_cotizacion_id UUID,
    p_nombre_completo TEXT,
    p_confirmacion_explicita BOOLEAN
)
RETURNS TABLE (
    cotizacion_id UUID,
    session_id UUID,
    nombre_completo TEXT,
    confirmacion_explicita BOOLEAN
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
    normalized_name TEXT;
BEGIN
    IF p_confirmacion_explicita IS DISTINCT FROM TRUE THEN
        RAISE EXCEPTION 'La persona no confirmó el envío del PDF' USING ERRCODE = 'check_violation';
    END IF;

    normalized_name := btrim(regexp_replace(COALESCE(p_nombre_completo, ''), '[[:space:]]+', ' ', 'g'));
    IF char_length(normalized_name) NOT BETWEEN 3 AND 120
       OR position(' ' IN normalized_name) = 0
       OR normalized_name ~ '[[:cntrl:]]' THEN
        RAISE EXCEPTION 'El nombre completo no es válido' USING ERRCODE = 'check_violation';
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM public.cotizaciones q
        WHERE q.cotizacion_id = p_cotizacion_id
          AND q.session_id = p_session_id
          AND q.vence_en > now()
          AND q.consumida_en IS NULL
    ) THEN
        RAISE EXCEPTION 'Cotización no disponible' USING ERRCODE = 'no_data_found';
    END IF;

    RETURN QUERY SELECT p_cotizacion_id, p_session_id, normalized_name, TRUE;
END;
$$;

REVOKE ALL ON FUNCTION public.validar_envio_cotizacion_pdf(UUID, UUID, TEXT, BOOLEAN) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.validar_envio_cotizacion_pdf(UUID, UUID, TEXT, BOOLEAN)
    TO boletoai_tools_login;

INSERT INTO public.schema_migrations (version, description)
VALUES ('010', 'Validate confirmed quote PDF delivery requests without writing or storing customer names');
COMMIT;
