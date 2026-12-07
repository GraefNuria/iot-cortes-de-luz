-- Base de datos: Mapa colaborativo de cortes de luz
CREATE TABLE casas (
    id             TEXT PRIMARY KEY,            -- ej: casa07 (coincide con el topic MQTT)
    nombre         TEXT NOT NULL,               -- ej: Casa 7
    manzana        TEXT NOT NULL,               -- A, B, C, D
    lat            DOUBLE PRECISION NOT NULL,   -- posicion en el mapa (barrio ficticio)
    lon            DOUBLE PRECISION NOT NULL,
    estado_actual  TEXT NOT NULL DEFAULT 'sin_datos' CHECK (estado_actual IN ('con_luz','sin_luz','sin_datos')),
    ultimo_reporte TIMESTAMPTZ
);

CREATE TABLE cortes (
    id           SERIAL PRIMARY KEY,
    casa_id      TEXT NOT NULL REFERENCES casas(id),
    inicio       TIMESTAMPTZ NOT NULL DEFAULT now(),
    fin          TIMESTAMPTZ,                   -- NULL mientras el corte sigue
    duracion_min NUMERIC(10,2)                  -- se calcula al cerrar el corte
);
CREATE INDEX idx_cortes_casa ON cortes(casa_id);
CREATE UNIQUE INDEX uq_corte_abierto ON cortes(casa_id) WHERE fin IS NULL;  -- un solo corte abierto por casa

-- 20 casas en 4 manzanas (A,B,C,D) de 5 casas, coordenadas alrededor de un punto ficticio
INSERT INTO casas (id, nombre, manzana, lat, lon)
SELECT format('casa%s', lpad(n::text, 2, '0')),
       format('Casa %s', n),
       chr(65 + (n - 1) / 5),
       -34.6000 + (((n - 1) / 5) / 2) * 0.0030 + (((n - 1) % 5) / 3) * 0.0008 ,
       -58.3800 + (((n - 1) / 5) % 2) * 0.0035 + (((n - 1) % 5) % 3) * 0.0008
FROM generate_series(1, 20) AS n;

-- Registra un cambio de estado. Devuelve si hubo cambio real (para no alertar dos veces).
CREATE OR REPLACE FUNCTION registrar_estado(p_casa TEXT, p_estado TEXT)
RETURNS TABLE (cambio BOOLEAN, casa TEXT, nombre TEXT, manzana TEXT, estado TEXT, duracion_min NUMERIC)
LANGUAGE plpgsql AS $$
DECLARE
    v_anterior TEXT;
    v_nombre   TEXT;
    v_manzana  TEXT;
    v_dur      NUMERIC := NULL;
BEGIN
    IF p_estado NOT IN ('con_luz','sin_luz') THEN
        RETURN;
    END IF;

    SELECT c.estado_actual, c.nombre, c.manzana INTO v_anterior, v_nombre, v_manzana
    FROM casas c WHERE c.id = p_casa FOR UPDATE;
    IF NOT FOUND THEN
        RETURN;  -- casa desconocida
    END IF;

    UPDATE casas SET estado_actual = p_estado, ultimo_reporte = now() WHERE id = p_casa;

    IF p_estado = 'sin_luz' AND v_anterior <> 'sin_luz' THEN
        INSERT INTO cortes (casa_id) VALUES (p_casa);
        RETURN QUERY SELECT TRUE, p_casa, v_nombre, v_manzana, p_estado, v_dur;
    ELSIF p_estado = 'con_luz' AND v_anterior = 'sin_luz' THEN
        UPDATE cortes
           SET fin = now(),
               duracion_min = round(EXTRACT(EPOCH FROM (now() - inicio)) / 60.0, 2)
         WHERE casa_id = p_casa AND fin IS NULL
        RETURNING cortes.duracion_min INTO v_dur;
        RETURN QUERY SELECT TRUE, p_casa, v_nombre, v_manzana, p_estado, v_dur;
    ELSE
        RETURN QUERY SELECT FALSE, p_casa, v_nombre, v_manzana, p_estado, v_dur;
    END IF;
END;
$$;
