"""Historial privado de lugares donde el usuario ya dejó tarjetas. Todo filtrado por el usuario del token;
el lugar de otro usuario es 404. Sin datos de contacto: solo coordenadas, ciudad, nota y las marcas tf/tt."""

import uuid
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import text

from app.core.database import db_engine
from app.core.security import get_current_user_id
from app.routes.clientes import MAX_CITY_KM
from app.schemas.lugar import LugarCreate, LugarPatch
from cities import canonical_city, nearest_city

router = APIRouter()

_COLS = "id, CAST(lat AS float8) AS lat, CAST(lon AS float8) AS lon, ciudad, nota, tf, tt, fecha_hora, client_uuid"

# ON CONFLICT con el client_uuid del propio usuario: un reenvío devuelve 0 filas y se lee la existente.
_INSERT_SQL = text(f"""
    INSERT INTO lugares_tarjeteados (usuario, lat, lon, ciudad, nota, tf, tt, fecha_hora, client_uuid)
    VALUES (:user_id, :lat, :lon, :ciudad, :nota, :tf, :tt, COALESCE(CAST(:fecha_hora AS TIMESTAMPTZ), NOW()),
            CAST(:client_uuid AS UUID))
    ON CONFLICT (usuario, client_uuid) DO NOTHING
    RETURNING {_COLS}
""")
_BY_CLIENT_UUID_SQL = text(f"SELECT {_COLS} FROM lugares_tarjeteados WHERE usuario = :user_id AND client_uuid = :client_uuid")

_LIST_SQL = text(f"""
    SELECT {_COLS} FROM lugares_tarjeteados
    WHERE usuario = :user_id
      AND (CAST(:ciudad AS TEXT) IS NULL OR ciudad = CAST(:ciudad AS TEXT))
      AND (CAST(:tf AS BOOLEAN) IS NULL OR tf = CAST(:tf AS BOOLEAN))
      AND (CAST(:tt AS BOOLEAN) IS NULL OR tt = CAST(:tt AS BOOLEAN))
      AND (CAST(:desde AS DATE) IS NULL OR (fecha_hora AT TIME ZONE 'America/Sao_Paulo')::date >= CAST(:desde AS DATE))
      AND (CAST(:hasta AS DATE) IS NULL OR (fecha_hora AT TIME ZONE 'America/Sao_Paulo')::date <= CAST(:hasta AS DATE))
    ORDER BY fecha_hora DESC, id
    LIMIT :limit
""")

_PATCH_SQL = text(f"""
    UPDATE lugares_tarjeteados
       SET nota = CASE WHEN CAST(:set_nota AS BOOLEAN) THEN CAST(:nota AS TEXT) ELSE nota END,
           tf = COALESCE(CAST(:tf AS BOOLEAN), tf),
           tt = COALESCE(CAST(:tt AS BOOLEAN), tt),
           fecha_hora = COALESCE(CAST(:fecha_hora AS TIMESTAMPTZ), fecha_hora)
     WHERE id = :id AND usuario = :user_id
    RETURNING {_COLS}
""")

_DELETE_SQL = text("DELETE FROM lugares_tarjeteados WHERE id = :id AND usuario = :user_id RETURNING id")


def _db():
    if not db_engine:
        raise HTTPException(status_code=500, detail="Database connection unavailable")
    return db_engine


def _serialize(row) -> dict:
    item = dict(row._mapping)
    item["id"] = str(item["id"])
    item["client_uuid"] = str(item["client_uuid"]) if item["client_uuid"] else None
    return item


@router.post("/api/lugares", status_code=201)
def create_lugar(body: LugarCreate, response: Response, user_id: str = Depends(get_current_user_id)):
    """Ciudad: la conocida más cercana (a menos de MAX_CITY_KM) o null. Reenviar el mismo client_uuid devuelve el ya guardado (200)."""
    params = {**body.model_dump(), "user_id": user_id, "nota": body.nota or None,
              "client_uuid": str(body.client_uuid) if body.client_uuid else None,
              "ciudad": nearest_city(body.lat, body.lon, MAX_CITY_KM)}
    try:
        with _db().begin() as conn:
            row = conn.execute(_INSERT_SQL, params).fetchone()
            if row is None:
                row = conn.execute(_BY_CLIENT_UUID_SQL, params).fetchone()
                response.status_code = 200
    except Exception:  # driver messages embed bound parameters and row data: fixed text only
        raise HTTPException(status_code=500, detail="Error al guardar el lugar") from None
    response.headers["Cache-Control"] = "no-store"
    return _serialize(row)


@router.get("/api/lugares")
def list_lugares(
    response: Response,
    ciudad: str | None = None,
    tf: bool | None = None,
    tt: bool | None = None,
    desde: date | None = None,
    hasta: date | None = None,
    limit: int = Query(200, ge=1, le=1000),
    user_id: str = Depends(get_current_user_id),
):
    """Los lugares propios, el más reciente primero. desde/hasta son días de America/Sao_Paulo."""
    if ciudad:
        ciudad = canonical_city(ciudad)
        if ciudad is None:
            raise HTTPException(status_code=422, detail="Ciudad desconocida")
    try:
        with _db().connect() as conn:
            rows = conn.execute(_LIST_SQL, {"user_id": user_id, "ciudad": ciudad or None, "tf": tf, "tt": tt,
                                            "desde": desde, "hasta": hasta, "limit": limit}).fetchall()
    except Exception:
        raise HTTPException(status_code=500, detail="Error al consultar lugares") from None
    response.headers["Cache-Control"] = "no-store"
    return [_serialize(r) for r in rows]


@router.patch("/api/lugares/{lugar_id}")
def patch_lugar(lugar_id: uuid.UUID, body: LugarPatch, response: Response, user_id: str = Depends(get_current_user_id)):
    params = {**body.model_dump(), "set_nota": "nota" in body.model_fields_set, "id": str(lugar_id), "user_id": user_id}
    params["nota"] = params["nota"] or None
    try:
        with _db().begin() as conn:
            row = conn.execute(_PATCH_SQL, params).fetchone()
    except Exception:
        raise HTTPException(status_code=500, detail="Error al guardar el lugar") from None
    if row is None:
        raise HTTPException(status_code=404, detail="Lugar no encontrado")
    response.headers["Cache-Control"] = "no-store"
    return _serialize(row)


@router.delete("/api/lugares/{lugar_id}", status_code=204)
def delete_lugar(lugar_id: uuid.UUID, user_id: str = Depends(get_current_user_id)):
    try:
        with _db().begin() as conn:
            row = conn.execute(_DELETE_SQL, {"id": str(lugar_id), "user_id": user_id}).fetchone()
    except Exception:
        raise HTTPException(status_code=500, detail="Error al borrar el lugar") from None
    if row is None:
        raise HTTPException(status_code=404, detail="Lugar no encontrado")
    return Response(status_code=204)
