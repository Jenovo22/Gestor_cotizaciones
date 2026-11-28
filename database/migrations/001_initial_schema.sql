BEGIN;

CREATE TABLE schema_migrations (
    version TEXT PRIMARY KEY,
    description TEXT NOT NULL,
    applied_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE eventos (
    evento_id TEXT PRIMARY KEY,
    nombre_evento TEXT NOT NULL,
    categoria TEXT NOT NULL CHECK (categoria IN ('conciertos', 'teatro', 'comedia', 'deportes')),
    ciudad TEXT NOT NULL,
    recinto TEXT NOT NULL,
    fecha_hora TIMESTAMPTZ NOT NULL,
    edad_minima SMALLINT NOT NULL DEFAULT 0 CHECK (edad_minima >= 0),
    politica_reembolso TEXT NOT NULL,
    parqueadero BOOLEAN NOT NULL DEFAULT false,
    accesibilidad TEXT,
    origen_datos TEXT NOT NULL DEFAULT 'sintetico' CHECK (origen_datos IN ('sintetico', 'real'))
);

CREATE TABLE localidades (
    evento_id TEXT NOT NULL REFERENCES eventos (evento_id) ON DELETE RESTRICT,
    localidad TEXT NOT NULL,
    precio_base BIGINT NOT NULL CHECK (precio_base >= 0),
    aforo_total INTEGER NOT NULL CHECK (aforo_total >= 0),
    aforo_disponible INTEGER NOT NULL CHECK (aforo_disponible >= 0 AND aforo_disponible <= aforo_total),
    PRIMARY KEY (evento_id, localidad)
);

CREATE VIEW eventos_localidades WITH (security_invoker = true) AS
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
    e.origen_datos
FROM eventos AS e
JOIN localidades AS l USING (evento_id);

CREATE TABLE cupones_descuento (
    codigo_cupon TEXT PRIMARY KEY CHECK (codigo_cupon = upper(codigo_cupon)),
    porcentaje_descuento NUMERIC(5, 2) NOT NULL CHECK (porcentaje_descuento >= 0 AND porcentaje_descuento <= 100),
    activo BOOLEAN NOT NULL DEFAULT true,
    fecha_vencimiento TIMESTAMPTZ NOT NULL,
    aplica_categoria TEXT CHECK (aplica_categoria IS NULL OR aplica_categoria IN ('conciertos', 'teatro', 'comedia', 'deportes'))
);

CREATE TABLE sesiones (
    session_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    token_hash BYTEA NOT NULL UNIQUE CHECK (octet_length(token_hash) = 32),
    creada_en TIMESTAMPTZ NOT NULL DEFAULT now(),
    ultimo_uso TIMESTAMPTZ NOT NULL DEFAULT now(),
    vence_en TIMESTAMPTZ NOT NULL,
    CHECK (vence_en > creada_en)
);

CREATE TABLE cotizaciones (
    cotizacion_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id UUID NOT NULL REFERENCES sesiones (session_id) ON DELETE RESTRICT,
    evento_id TEXT NOT NULL,
    localidad TEXT NOT NULL,
    cantidad SMALLINT NOT NULL CHECK (cantidad BETWEEN 1 AND 6),
    codigo_cupon TEXT REFERENCES cupones_descuento (codigo_cupon) ON DELETE RESTRICT,
    subtotal BIGINT NOT NULL CHECK (subtotal >= 0),
    tarifa_servicio BIGINT NOT NULL CHECK (tarifa_servicio >= 0),
    iva_servicio BIGINT NOT NULL CHECK (iva_servicio >= 0),
    descuento BIGINT NOT NULL CHECK (descuento >= 0),
    total_pagar BIGINT NOT NULL CHECK (total_pagar >= 0),
    moneda TEXT NOT NULL DEFAULT 'COP' CHECK (moneda = 'COP'),
    creada_en TIMESTAMPTZ NOT NULL DEFAULT now(),
    vence_en TIMESTAMPTZ NOT NULL,
    consumida_en TIMESTAMPTZ,
    FOREIGN KEY (evento_id, localidad) REFERENCES localidades (evento_id, localidad) ON DELETE RESTRICT,
    UNIQUE (cotizacion_id, session_id),
    CHECK (vence_en > creada_en)
);

CREATE TABLE reservas (
    codigo_reserva TEXT PRIMARY KEY CHECK (codigo_reserva ~ '^BOL-[0-9]{8}-[A-Z0-9]{4}$'),
    session_id UUID NOT NULL REFERENCES sesiones (session_id) ON DELETE RESTRICT,
    cotizacion_id UUID NOT NULL UNIQUE,
    idempotency_key TEXT NOT NULL CHECK (length(idempotency_key) BETWEEN 16 AND 128),
    evento_id TEXT NOT NULL,
    localidad TEXT NOT NULL,
    cantidad SMALLINT NOT NULL CHECK (cantidad BETWEEN 1 AND 6),
    evento_nombre_snapshot TEXT NOT NULL,
    fecha_evento_snapshot TIMESTAMPTZ NOT NULL,
    recinto_snapshot TEXT NOT NULL,
    localidad_snapshot TEXT NOT NULL,
    nombre_comprador TEXT NOT NULL CHECK (length(trim(nombre_comprador)) > 0),
    correo_comprador TEXT,
    subtotal BIGINT NOT NULL CHECK (subtotal >= 0),
    tarifa_servicio BIGINT NOT NULL CHECK (tarifa_servicio >= 0),
    iva_servicio BIGINT NOT NULL CHECK (iva_servicio >= 0),
    descuento BIGINT NOT NULL CHECK (descuento >= 0),
    total_pagar BIGINT NOT NULL CHECK (total_pagar >= 0),
    moneda TEXT NOT NULL DEFAULT 'COP' CHECK (moneda = 'COP'),
    estado TEXT NOT NULL DEFAULT 'PRERESERVADO' CHECK (estado IN ('PRERESERVADO')),
    fecha_creacion TIMESTAMPTZ NOT NULL DEFAULT now(),
    FOREIGN KEY (evento_id, localidad) REFERENCES localidades (evento_id, localidad) ON DELETE RESTRICT,
    FOREIGN KEY (cotizacion_id, session_id) REFERENCES cotizaciones (cotizacion_id, session_id) ON DELETE RESTRICT,
    UNIQUE (session_id, idempotency_key)
);

CREATE TABLE telegram_vinculos (
    session_id UUID PRIMARY KEY REFERENCES sesiones (session_id) ON DELETE RESTRICT,
    chat_id BIGINT UNIQUE,
    estado TEXT NOT NULL CHECK (estado IN ('PENDIENTE', 'VINCULADO', 'EXPIRADO')),
    token_hash BYTEA NOT NULL UNIQUE CHECK (octet_length(token_hash) = 32),
    token_vence_en TIMESTAMPTZ NOT NULL,
    vinculado_en TIMESTAMPTZ,
    consumido_en TIMESTAMPTZ,
    CHECK ((estado = 'VINCULADO' AND chat_id IS NOT NULL AND vinculado_en IS NOT NULL AND consumido_en IS NOT NULL)
        OR (estado <> 'VINCULADO' AND chat_id IS NULL AND vinculado_en IS NULL))
);

CREATE TABLE notificaciones (
    notificacion_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    codigo_reserva TEXT NOT NULL REFERENCES reservas (codigo_reserva) ON DELETE RESTRICT,
    destinatario_chat_id BIGINT NOT NULL,
    canal TEXT NOT NULL DEFAULT 'TELEGRAM' CHECK (canal = 'TELEGRAM'),
    estado TEXT NOT NULL DEFAULT 'PENDIENTE' CHECK (estado IN ('PENDIENTE', 'ENVIANDO', 'ENVIADO', 'FALLIDO')),
    intentos INTEGER NOT NULL DEFAULT 0 CHECK (intentos >= 0),
    siguiente_reintento TIMESTAMPTZ,
    error_sanitizado TEXT,
    telegram_message_id TEXT,
    fecha_creacion TIMESTAMPTZ NOT NULL DEFAULT now(),
    fecha_envio TIMESTAMPTZ,
    UNIQUE (codigo_reserva, canal)
);

CREATE INDEX eventos_ciudad_categoria_fecha_idx ON eventos (ciudad, categoria, fecha_hora);
CREATE INDEX localidades_disponibles_idx ON localidades (evento_id, localidad) WHERE aforo_disponible > 0;
CREATE INDEX cotizaciones_sesion_fecha_idx ON cotizaciones (session_id, creada_en DESC);
CREATE INDEX reservas_sesion_fecha_idx ON reservas (session_id, fecha_creacion DESC);
CREATE INDEX notificaciones_pendientes_idx ON notificaciones (siguiente_reintento, fecha_creacion)
    WHERE estado IN ('PENDIENTE', 'FALLIDO');

INSERT INTO schema_migrations (version, description)
VALUES ('001', 'Initial BoletoAI schema and synthetic catalog view');

COMMIT;
