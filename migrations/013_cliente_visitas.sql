-- Visitas a los clientes propios: historial y fecha de la última visita en clientes.
-- Idempotente. Mismo DDL que app/db/bootstrap.py CLIENTE_VISITAS_DDL (un test los mantiene idénticos).
-- El id lo puede mandar la app: reintentar sin red el mismo POST no duplica la visita.
CREATE TABLE IF NOT EXISTS cliente_visitas (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    cliente_id UUID NOT NULL REFERENCES clientes(id) ON DELETE CASCADE,
    usuario UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    fecha_hora TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    nota VARCHAR(500),
    resultado VARCHAR(20) NOT NULL DEFAULT 'visitado',
    CONSTRAINT cliente_visitas_resultado_check CHECK (resultado IN ('visitado', 'pedido', 'cobrado', 'ausente'))
);
CREATE INDEX IF NOT EXISTS idx_cliente_visitas_usuario_fecha ON cliente_visitas(usuario, fecha_hora DESC);
CREATE INDEX IF NOT EXISTS idx_cliente_visitas_cliente_fecha ON cliente_visitas(cliente_id, fecha_hora DESC);
ALTER TABLE clientes ADD COLUMN IF NOT EXISTS ultima_visita TIMESTAMPTZ;
