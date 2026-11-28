"""Private per-user customer list."""

import uuid
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import text

from app.core.database import db_engine
from app.core.security import get_current_user_id
from app.schemas.cliente import ClienteCreate, ClientePatch, VisitaCreate
from cities import canonical_city, nearest_city

router = APIRouter()

_COLUMNS = ("id, external_id, nombre_cliente, nombre_negocio, direccion, bairro, municipio, cep, "
            "lat, lon, geocode_status, geocode_source, nota, visita_diaria, atrasado, ultima_visita")

_LIST_SQL = text(f"""
    SELECT {_COLUMNS}
    FROM clientes
    WHERE user_id = :user_id
    ORDER BY nombre_negocio, id
    LIMIT :limit
""")

_INSERT_SQL = text(f"""
    INSERT INTO clientes (user_id, external_id, nombre_cliente, nombre_negocio, direccion, bairro,
                          municipio, lat, lon, geocode_status, geocode_source, nota, visita_diaria)
    VALUES (:user_id, :external_id, :nombre_cliente, :nombre_negocio, :direccion, :bairro,
            :municipio, :lat, :lon, :geocode_status, :geocode_source, :nota, :visita_diaria)
    RETURNING {_COLUMNS}
""")

# Only the owner's row matches; the id arrives already validated as a UUID. Coordinates typed in the app are
# 'manual', so reloading the CSV never overwrites them (seed_clientes skips manual rows).
_PATCH_SQL = text(f"""
    UPDATE clientes SET municipio = COALESCE(:municipio, municipio),
                        visita_diaria = COALESCE(:visita_diaria, visita_diaria),
                        atrasado = COALESCE(:atrasado, atrasado),
                        nombre_negocio = COALESCE(:nombre_negocio, nombre_negocio),
                        nota = CASE WHEN CAST(:set_nota AS BOOLEAN) THEN CAST(:nota AS TEXT) ELSE nota END,
                        lat = COALESCE(CAST(:lat AS NUMERIC), lat),
                        lon = COALESCE(CAST(:lon AS NUMERIC), lon),
                        geocode_status = CASE WHEN CAST(:lat AS NUMERIC) IS NULL THEN geocode_status ELSE 'ok' END,
                        geocode_source = CASE WHEN CAST(:lat AS NUMERIC) IS NULL THEN geocode_source ELSE 'manual' END,
                        updated_at = NOW()
    WHERE id = :id AND user_id = :user_id
    RETURNING {_COLUMNS}
""")
MAX_CITY_KM = 40


def _serialize(row) -> dict:
    item = dict(row._mapping)
    item["id"] = str(item["id"])
    for key in ("lat", "lon"):
        if item[key] is not None:
            item[key] = float(item[key])
    return item


@router.post("/api/clientes", status_code=201)
def create_cliente(
    body: ClienteCreate,
    response: Response,
    user_id: str = Depends(get_current_user_id),
):
    """Create a customer owned by the caller. With lat/lon it is located; otherwise it stays 'pendiente'."""
    if not db_engine:
        raise HTTPException(status_code=500, detail="Database connection unavailable")
    located = body.lat is not None
    municipio = body.municipio
    if municipio is None:
        municipio = nearest_city(body.lat, body.lon, MAX_CITY_KM) if located else "Maringá"
        if municipio is None:
            raise HTTPException(status_code=422, detail=f"Ninguna ciudad conocida a menos de {MAX_CITY_KM} km de esa ubicación")
    params = {
        **body.model_dump(),
        "municipio": municipio,
        "user_id": user_id,
        "external_id": str(uuid.uuid4()),
        "geocode_status": "ok" if located else "pendiente",
        "geocode_source": "manual" if located else None,
    }
    try:
        with db_engine.begin() as conn:
            row = conn.execute(_INSERT_SQL, params).fetchone()
    except Exception:  # driver messages embed bound parameters and row data: fixed text only
        raise HTTPException(status_code=500, detail="Error al guardar el cliente") from None
    response.headers["Cache-Control"] = "no-store"
    return _serialize(row)


@router.get("/api/clientes")
def list_clientes(
    response: Response,
    limit: int = Query(100, ge=1, le=500),
    user_id: str = Depends(get_current_user_id),
):
    """The caller's own customers only (never another user's)."""
    if not db_engine:
        raise HTTPException(status_code=500, detail="Database connection unavailable")
    try:
        with db_engine.connect() as conn:
            rows = conn.execute(_LIST_SQL, {"user_id": user_id, "limit": limit}).fetchall()
    except Exception:  # driver messages embed bound parameters and row data: fixed text only
        raise HTTPException(status_code=500, detail="Error al consultar clientes") from None
    response.headers["Cache-Control"] = "no-store"
    return [_serialize(row) for row in rows]


@router.patch("/api/clientes/{cliente_id}")
def patch_cliente(
    cliente_id: uuid.UUID,
    body: ClientePatch,
    response: Response,
    user_id: str = Depends(get_current_user_id),
):
    """Edit one of the caller's customers (only the fields sent); another user's id is a 404.
    New lat/lon without municipio picks the nearest known city (if any within MAX_CITY_KM)."""
    if not db_engine:
        raise HTTPException(status_code=500, detail="Database connection unavailable")
    params = {**body.model_dump(), "set_nota": "nota" in body.model_fields_set,
              "id": str(cliente_id), "user_id": user_id}
    params["nota"] = params["nota"] or None
    if body.lat is not None and body.municipio is None:  # lejos de toda ciudad conocida: se queda la que tenía
        params["municipio"] = nearest_city(body.lat, body.lon, MAX_CITY_KM)
    try:
        with db_engine.begin() as conn:
            row = conn.execute(_PATCH_SQL, params).fetchone()
    except Exception:  # driver messages embed bound parameters and row data: fixed text only
        raise HTTPException(status_code=500, detail="Error al guardar el cliente") from None
    if row is None:
        raise HTTPException(status_code=404, detail="Cliente no encontrado")
    response.headers["Cache-Control"] = "no-store"
    return _serialize(row)


# ---- Visitas a clientes: solo del dueño; ningún SELECT toca columnas de contacto ----
_VISITA_COLS = "v.id, v.cliente_id, v.fecha_hora, v.nota, v.resultado"
_OWN_SQL = text("SELECT 1 FROM clientes WHERE id = :cliente_id AND user_id = :user_id FOR UPDATE")
_VISITA_INSERT_SQL = text("""
    INSERT INTO cliente_visitas (id, cliente_id, usuario, fecha_hora, nota, resultado)
    VALUES (COALESCE(CAST(:id AS UUID), gen_random_uuid()), :cliente_id, :user_id,
            COALESCE(CAST(:fecha_hora AS TIMESTAMPTZ), NOW()), :nota, :resultado)
    ON CONFLICT (id) DO NOTHING
    RETURNING id, cliente_id, fecha_hora, nota, resultado
""")
_VISITA_BY_ID_SQL = text(f"""
    SELECT {_VISITA_COLS} FROM cliente_visitas v
    WHERE v.id = :id AND v.usuario = :user_id AND v.cliente_id = :cliente_id
""")
_AFTER_VISITA_SQL = text("""
    UPDATE clientes SET ultima_visita = GREATEST(COALESCE(ultima_visita, :fecha_hora), :fecha_hora),
                        atrasado = CASE WHEN CAST(:quitar AS BOOLEAN) THEN FALSE ELSE atrasado END,
                        updated_at = NOW()
    WHERE id = :cliente_id AND user_id = :user_id
    RETURNING atrasado, ultima_visita
""")
_HISTORIAL_SQL = text(f"""
    SELECT {_VISITA_COLS}, COALESCE(c.nombre_negocio, c.nombre_cliente) AS nombre, c.municipio
    FROM cliente_visitas v JOIN clientes c ON c.id = v.cliente_id AND c.user_id = v.usuario
    WHERE v.usuario = :user_id
      AND (CAST(:cliente_id AS UUID) IS NULL OR v.cliente_id = CAST(:cliente_id AS UUID))
      AND (CAST(:ciudad AS TEXT) IS NULL OR c.municipio = CAST(:ciudad AS TEXT))
      AND (CAST(:desde AS DATE) IS NULL OR (v.fecha_hora AT TIME ZONE 'America/Sao_Paulo')::date >= CAST(:desde AS DATE))
      AND (CAST(:hasta AS DATE) IS NULL OR (v.fecha_hora AT TIME ZONE 'America/Sao_Paulo')::date <= CAST(:hasta AS DATE))
    ORDER BY v.fecha_hora DESC, v.id
    LIMIT :limit
""")
_VISITA_DELETE_SQL = text("""
    WITH d AS (DELETE FROM cliente_visitas WHERE id = :id AND usuario = :user_id RETURNING cliente_id)
    UPDATE clientes c SET ultima_visita = (SELECT MAX(fecha_hora) FROM cliente_visitas v
                                           WHERE v.cliente_id = c.id AND v.id <> :id)
    FROM d WHERE c.id = d.cliente_id
    RETURNING c.id
""")


def _visita(row) -> dict:
    item = dict(row._mapping)
    item["id"], item["cliente_id"] = str(item["id"]), str(item["cliente_id"])
    return item


def _historial(user_id, cliente_id=None, ciudad=None, desde=None, hasta=None, limit=100):
    with db_engine.connect() as conn:
        rows = conn.execute(_HISTORIAL_SQL, {"user_id": user_id, "cliente_id": cliente_id, "ciudad": ciudad,
                                             "desde": desde, "hasta": hasta, "limit": limit}).fetchall()
    return [_visita(r) for r in rows]


@router.post("/api/clientes/{cliente_id}/visitas", status_code=201)
def create_visita(
    cliente_id: uuid.UUID,
    body: VisitaCreate,
    response: Response,
    user_id: str = Depends(get_current_user_id),
):
    """Registra una visita; por defecto quita 'atrasado'. Reenviar el mismo id devuelve la visita ya guardada (200)."""
    if not db_engine:
        raise HTTPException(status_code=500, detail="Database connection unavailable")
    params = {"cliente_id": str(cliente_id), "user_id": user_id, "id": str(body.id) if body.id else None,
              "fecha_hora": body.fecha_hora, "nota": body.nota or None, "resultado": body.resultado}
    try:
        with db_engine.begin() as conn:
            if conn.execute(_OWN_SQL, params).fetchone() is None:
                raise HTTPException(status_code=404, detail="Cliente no encontrado")
            row = conn.execute(_VISITA_INSERT_SQL, params).fetchone()
            nueva = row is not None
            if not nueva:  # ese id ya existe: reintento de la misma visita, o un id ajeno
                row = conn.execute(_VISITA_BY_ID_SQL, params).fetchone()
                if row is None:
                    raise HTTPException(status_code=409, detail="Ese id de visita ya está en uso")
                response.status_code = 200
            estado = conn.execute(_AFTER_VISITA_SQL, {**params, "fecha_hora": row.fecha_hora,
                                                      "quitar": body.quitar_atrasado and nueva}).fetchone()
    except HTTPException:
        raise
    except Exception:  # driver messages embed bound parameters and row data: fixed text only
        raise HTTPException(status_code=500, detail="Error al guardar la visita") from None
    response.headers["Cache-Control"] = "no-store"
    return {**_visita(row), "atrasado": estado.atrasado, "ultima_visita": estado.ultima_visita}


@router.get("/api/clientes/visitas")
def list_visitas(
    response: Response,
    ciudad: str | None = None,
    desde: date | None = None,
    hasta: date | None = None,
    limit: int = Query(100, ge=1, le=500),
    user_id: str = Depends(get_current_user_id),
):
    """Últimas visitas a los clientes propios; desde/hasta son días de America/Sao_Paulo."""
    if not db_engine:
        raise HTTPException(status_code=500, detail="Database connection unavailable")
    if ciudad:
        ciudad = canonical_city(ciudad)
        if ciudad is None:
            raise HTTPException(status_code=422, detail="Ciudad desconocida")
    try:
        items = _historial(user_id, ciudad=ciudad or None, desde=desde, hasta=hasta, limit=limit)
    except Exception:
        raise HTTPException(status_code=500, detail="Error al consultar visitas") from None
    response.headers["Cache-Control"] = "no-store"
    return items


@router.get("/api/clientes/{cliente_id}/visitas")
def list_visitas_cliente(
    cliente_id: uuid.UUID,
    response: Response,
    limit: int = Query(100, ge=1, le=500),
    user_id: str = Depends(get_current_user_id),
):
    """Historial de un cliente propio; el de otro usuario es 404."""
    if not db_engine:
        raise HTTPException(status_code=500, detail="Database connection unavailable")
    try:
        with db_engine.connect() as conn:
            own = conn.execute(text("SELECT 1 FROM clientes WHERE id = :c AND user_id = :u"),
                               {"c": str(cliente_id), "u": user_id}).fetchone()
        items = _historial(user_id, cliente_id=str(cliente_id), limit=limit) if own else None
    except Exception:
        raise HTTPException(status_code=500, detail="Error al consultar visitas") from None
    if items is None:
        raise HTTPException(status_code=404, detail="Cliente no encontrado")
    response.headers["Cache-Control"] = "no-store"
    return items


@router.delete("/api/clientes/visitas/{visita_id}", status_code=204)
def delete_visita(visita_id: uuid.UUID, user_id: str = Depends(get_current_user_id)):
    """Desmarcar 'visitado': borra la visita propia y recalcula la última visita (no vuelve a poner 'atrasado')."""
    if not db_engine:
        raise HTTPException(status_code=500, detail="Database connection unavailable")
    try:
        with db_engine.begin() as conn:
            row = conn.execute(_VISITA_DELETE_SQL, {"id": str(visita_id), "user_id": user_id}).fetchone()
    except Exception:
        raise HTTPException(status_code=500, detail="Error al borrar la visita") from None
    if row is None:
        raise HTTPException(status_code=404, detail="Visita no encontrada")
    return Response(status_code=204)
