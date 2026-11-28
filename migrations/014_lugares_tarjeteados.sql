-- Lugares donde el usuario ya dejó tarjetas (historial privado). /api/tarjetas/ruta no vuelve a proponerlos.
-- Idempotente. Mismo DDL que app/db/bootstrap.py LUGARES_TARJETEADOS_DDL (un test los mantiene idénticos).
-- client_uuid lo manda la app: reenviar sin red el mismo POST no duplica el lugar.
CREATE TABLE IF NOT EXISTS lugares_tarjeteados (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    usuario UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    lat NUMERIC(10,7) NOT NULL,
    lon NUMERIC(10,7) NOT NULL,
    ciudad TEXT,
    nota VARCHAR(500),
    tf BOOLEAN NOT NULL DEFAULT FALSE,
    tt BOOLEAN NOT NULL DEFAULT FALSE,
    fecha_hora TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    client_uuid UUID,
    CONSTRAINT lugares_tarjeteados_lat_range CHECK (lat BETWEEN -90 AND 90),
    CONSTRAINT lugares_tarjeteados_lon_range CHECK (lon BETWEEN -180 AND 180),
    CONSTRAINT lugares_tarjeteados_usuario_client_uuid_key UNIQUE (usuario, client_uuid)
);
CREATE INDEX IF NOT EXISTS idx_lugares_tarjeteados_usuario_fecha ON lugares_tarjeteados(usuario, fecha_hora DESC);
CREATE INDEX IF NOT EXISTS idx_lugares_tarjeteados_usuario_lat ON lugares_tarjeteados(usuario, lat);
