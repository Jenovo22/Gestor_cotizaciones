BEGIN;

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM cotizaciones) OR EXISTS (SELECT 1 FROM reservas) THEN
        RAISE EXCEPTION 'Refusing to refresh the synthetic seed after quotes or reservations exist';
    END IF;
END;
$$;

INSERT INTO eventos (
    evento_id, nombre_evento, categoria, ciudad, recinto, fecha_hora,
    edad_minima, politica_reembolso, parqueadero, accesibilidad, origen_datos
)
VALUES
    ('DEMO-001', 'Rock de Medianoche (DEMO)', 'conciertos', 'Bogotá', 'Arena Demo Bogotá', (CURRENT_DATE + 20 + TIME '20:00') AT TIME ZONE 'America/Bogota', 12, 'Reembolso hasta 48 horas antes del evento (regla de demostracion).', true, 'Acceso sin escalones en zonas generales (dato de demostracion).', 'sintetico'),
    ('DEMO-002', 'Escena de Papel (DEMO)', 'teatro', 'Bogotá', 'Teatro Demo Centro', (CURRENT_DATE + 32 + TIME '19:30') AT TIME ZONE 'America/Bogota', 7, 'Cambio de fecha sujeto a disponibilidad (regla de demostracion).', false, NULL, 'sintetico'),
    ('DEMO-003', 'Pulso Andino (DEMO)', 'conciertos', 'Medellín', 'Foro Demo Medellín', (CURRENT_DATE + 24 + TIME '21:00') AT TIME ZONE 'America/Bogota', 15, 'No reembolsable; cambio de titular permitido (regla de demostracion).', true, NULL, 'sintetico'),
    ('DEMO-004', 'Improvisando la Ciudad (DEMO)', 'comedia', 'Medellín', 'Sala Demo Laureles', (CURRENT_DATE + 16 + TIME '20:00') AT TIME ZONE 'America/Bogota', 16, 'Reembolso hasta 24 horas antes del evento (regla de demostracion).', false, 'Espacio reservado para silla de ruedas (dato de demostracion).', 'sintetico'),
    ('DEMO-005', 'Final de Barrios (DEMO)', 'deportes', 'Cali', 'Estadio Demo del Valle', (CURRENT_DATE + 38 + TIME '18:00') AT TIME ZONE 'America/Bogota', 0, 'Cambio de fecha si se reprograma el evento (regla de demostracion).', true, NULL, 'sintetico'),
    ('DEMO-006', 'La Casa de los Ecos (DEMO)', 'teatro', 'Cali', 'Teatro Demo del Rio', (CURRENT_DATE + 27 + TIME '19:00') AT TIME ZONE 'America/Bogota', 12, 'Reembolso hasta 72 horas antes del evento (regla de demostracion).', false, NULL, 'sintetico'),
    ('DEMO-007', 'Cuerdas del Nevado (DEMO)', 'conciertos', 'Manizales', 'Auditorio Demo Nevado', (CURRENT_DATE + 21 + TIME '20:00') AT TIME ZONE 'America/Bogota', 0, 'No reembolsable (regla de demostracion).', true, 'Acceso sin escalones (dato de demostracion).', 'sintetico'),
    ('DEMO-008', 'Risas a 2.150 Metros (DEMO)', 'comedia', 'Manizales', 'Club Demo Cable', (CURRENT_DATE + 35 + TIME '20:30') AT TIME ZONE 'America/Bogota', 18, 'Reembolso hasta 24 horas antes del evento (regla de demostracion).', false, NULL, 'sintetico'),
    ('DEMO-009', 'Copa Capital (DEMO)', 'deportes', 'Bogotá', 'Coliseo Demo Capital', (CURRENT_DATE + 42 + TIME '17:00') AT TIME ZONE 'America/Bogota', 0, 'Cambio de fecha si se reprograma el evento (regla de demostracion).', true, NULL, 'sintetico'),
    ('DEMO-010', 'Comedia en Construccion (DEMO)', 'comedia', 'Medellín', 'Foro Demo Centro', (CURRENT_DATE + 19 + TIME '20:00') AT TIME ZONE 'America/Bogota', 15, 'Reembolso hasta 48 horas antes del evento (regla de demostracion).', false, NULL, 'sintetico'),
    ('DEMO-011', 'Voces del Pacifico (DEMO)', 'conciertos', 'Cali', 'Arena Demo Pacifico', (CURRENT_DATE + 31 + TIME '20:00') AT TIME ZONE 'America/Bogota', 12, 'Cambio de titular permitido hasta 24 horas antes (regla de demostracion).', true, 'Zona de descanso accesible (dato de demostracion).', 'sintetico'),
    ('DEMO-012', 'Un Invierno en la Estacion (DEMO)', 'teatro', 'Manizales', 'Teatro Demo Estacion', (CURRENT_DATE + 25 + TIME '19:30') AT TIME ZONE 'America/Bogota', 10, 'Reembolso hasta 48 horas antes del evento (regla de demostracion).', false, NULL, 'sintetico')
ON CONFLICT (evento_id) DO UPDATE SET
    nombre_evento = EXCLUDED.nombre_evento,
    categoria = EXCLUDED.categoria,
    ciudad = EXCLUDED.ciudad,
    recinto = EXCLUDED.recinto,
    fecha_hora = EXCLUDED.fecha_hora,
    edad_minima = EXCLUDED.edad_minima,
    politica_reembolso = EXCLUDED.politica_reembolso,
    parqueadero = EXCLUDED.parqueadero,
    accesibilidad = EXCLUDED.accesibilidad,
    origen_datos = EXCLUDED.origen_datos;

INSERT INTO localidades (evento_id, localidad, precio_base, aforo_total, aforo_disponible)
VALUES
    ('DEMO-001', 'Platea', 120000, 120, 60), ('DEMO-001', 'General', 80000, 300, 150),
    ('DEMO-002', 'Preferencial', 90000, 80, 42), ('DEMO-002', 'General', 50000, 160, 0),
    ('DEMO-003', 'Platea', 110000, 90, 15), ('DEMO-003', 'Balcon', 70000, 100, 23),
    ('DEMO-004', 'VIP', 95000, 50, 7), ('DEMO-004', 'General', 65000, 180, 90),
    ('DEMO-005', 'Occidental', 85000, 200, 0), ('DEMO-005', 'Oriental', 65000, 200, 27),
    ('DEMO-006', 'Platea', 75000, 100, 37), ('DEMO-006', 'General', 45000, 150, 77),
    ('DEMO-007', 'VIP', 100000, 80, 28), ('DEMO-007', 'General', 60000, 180, 100),
    ('DEMO-008', 'Preferencial', 55000, 80, 20), ('DEMO-008', 'General', 35000, 120, 67),
    ('DEMO-009', 'Occidental', 90000, 250, 130), ('DEMO-009', 'Oriental', 60000, 300, 90),
    ('DEMO-010', 'VIP', 130000, 80, 16), ('DEMO-010', 'General', 70000, 180, 52),
    ('DEMO-011', 'Platea', 85000, 100, 41), ('DEMO-011', 'Balcon', 50000, 140, 70),
    ('DEMO-012', 'Preferencial', 70000, 90, 14), ('DEMO-012', 'General', 45000, 130, 39)
ON CONFLICT (evento_id, localidad) DO UPDATE SET
    precio_base = EXCLUDED.precio_base,
    aforo_total = EXCLUDED.aforo_total,
    aforo_disponible = EXCLUDED.aforo_disponible;

INSERT INTO cupones_descuento (codigo_cupon, porcentaje_descuento, activo, fecha_vencimiento, aplica_categoria)
VALUES
    ('VERANO10', 10.00, true, (CURRENT_DATE + 120)::timestamptz, NULL),
    ('TEATRO15', 15.00, true, (CURRENT_DATE + 90)::timestamptz, 'teatro'),
    ('DEPORTE5', 5.00, true, (CURRENT_DATE + 60)::timestamptz, 'deportes'),
    ('SOLOCONCIERTO', 12.00, true, (CURRENT_DATE + 45)::timestamptz, 'conciertos'),
    ('VENCIDO20', 20.00, true, (CURRENT_TIMESTAMP - INTERVAL '1 day'), NULL)
ON CONFLICT (codigo_cupon) DO UPDATE SET
    porcentaje_descuento = EXCLUDED.porcentaje_descuento,
    activo = EXCLUDED.activo,
    fecha_vencimiento = EXCLUDED.fecha_vencimiento,
    aplica_categoria = EXCLUDED.aplica_categoria;

COMMIT;
