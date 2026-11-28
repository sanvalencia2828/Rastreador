"""Visitas a clientes contra Postgres real: dueño, atrasado, historial, reintento sin duplicar y sin contacto.

Se omite sin TEST_PG_URL (ver tests/test_clientes_pg.py para levantar un Postgres desechable).
Estos tests hacen DROP TABLE: la base debe llamarse test*; nunca apuntes a la de desarrollo.
"""

import os
import re
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from app.core.security import create_jwt_token
from app.db import bootstrap
from app.main import app
from app.routes import clientes

PG = os.environ.get("TEST_PG_URL")
pg_only = pytest.mark.skipif(not PG, reason="TEST_PG_URL no definido (Postgres desechable)")
client = TestClient(app)
CONTACT = re.compile(r"telefone|telefono|\bddd|correio|correo|\bemail|e_mail|\bfax\b", re.IGNORECASE)
USERS_DDL = """CREATE TABLE IF NOT EXISTS users (id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    username VARCHAR(255) UNIQUE NOT NULL, password_hash VARCHAR(255) NOT NULL DEFAULT 'x')"""


def test_migration_013_and_bootstrap_ddl_are_identical():
    lines = (Path(__file__).resolve().parent.parent / "migrations" / "013_cliente_visitas.sql").read_text(encoding="utf-8").splitlines()
    body = " ".join(line for line in lines if not line.startswith("--"))
    assert " ".join(body.split()) == " ".join(bootstrap.CLIENTE_VISITAS_DDL.split())


@pytest.fixture
def pg(monkeypatch):
    url = make_url(PG)  # not an assert: python -O would strip it and the fixture DROPs tables
    if not (url.database or "").startswith("test") or url.host not in (None, "localhost", "127.0.0.1"):
        pytest.exit("TEST_PG_URL debe ser local y apuntar a una base cuyo nombre empiece por 'test'", returncode=2)
    engine = create_engine(PG)
    with engine.begin() as c:
        c.execute(text("DROP TABLE IF EXISTS cliente_visitas, clientes CASCADE"))
        c.execute(text(USERS_DDL))
        c.execute(text("DELETE FROM users"))
        for ddl in (bootstrap.CLIENTES_DDL, bootstrap.CLIENTES_VISITA_DIARIA_DDL, bootstrap.CLIENTES_ATRASADO_DDL,
                    bootstrap.CLIENTE_VISITAS_DDL, bootstrap.CLIENTE_VISITAS_DDL):  # dos veces: idempotente
            c.execute(text(ddl))
    monkeypatch.setattr(clientes, "db_engine", engine)
    yield engine
    with engine.begin() as c:
        c.execute(text("DROP TABLE IF EXISTS cliente_visitas, clientes CASCADE"))
    engine.dispose()


def _user(engine, name, municipio="Maringá", atrasado=True):
    with engine.begin() as c:
        uid = str(c.execute(text("INSERT INTO users(username) VALUES (:n) RETURNING id"), {"n": name}).scalar())
        cid = str(c.execute(text("""INSERT INTO clientes (user_id, external_id, nombre_negocio, municipio, atrasado)
                                    VALUES (:u, 'C1', :nom, :m, :a) RETURNING id"""),
                            {"u": uid, "nom": f"Loja {name}", "m": municipio, "a": atrasado}).scalar())
    return cid, {"Authorization": f"Bearer {create_jwt_token({'user_id': uid})}"}


def _visitar(cid, h, **body):
    return client.post(f"/api/clientes/{cid}/visitas", json=body, headers=h)


@pg_only
def test_visit_clears_atrasado_and_sets_ultima_visita(pg):
    cid, h = _user(pg, "a")
    res = _visitar(cid, h, nota="cobrado la mitad", resultado="cobrado")
    assert res.status_code == 201, res.text
    v = res.json()
    assert v["atrasado"] is False and v["ultima_visita"] and v["resultado"] == "cobrado"
    (fila,) = client.get("/api/clientes", headers=h).json()
    assert fila["atrasado"] is False and fila["ultima_visita"]


@pg_only
def test_quitar_atrasado_false_keeps_it(pg):
    cid, h = _user(pg, "a")
    assert _visitar(cid, h, quitar_atrasado=False).json()["atrasado"] is True


@pg_only
def test_other_users_client_is_404_everywhere(pg):
    cid_a, h_a = _user(pg, "a")
    _, h_b = _user(pg, "b")
    vid = _visitar(cid_a, h_a).json()["id"]
    assert _visitar(cid_a, h_b).status_code == 404
    assert client.get(f"/api/clientes/{cid_a}/visitas", headers=h_b).status_code == 404
    assert client.get("/api/clientes/visitas", headers=h_b).json() == []
    assert client.delete(f"/api/clientes/visitas/{vid}", headers=h_b).status_code == 404
    with pg.begin() as c:  # B no pudo quitarle 'atrasado' ni borrarle la visita
        assert c.execute(text("SELECT count(*) FROM cliente_visitas")).scalar() == 1


@pg_only
def test_retry_with_same_id_does_not_duplicate(pg):
    cid, h = _user(pg, "a")
    vid = str(uuid.uuid4())
    marcada = (datetime.now(timezone.utc) - timedelta(hours=3)).isoformat()
    assert _visitar(cid, h, id=vid, fecha_hora=marcada).status_code == 201
    again = _visitar(cid, h, id=vid, fecha_hora=marcada)
    assert again.status_code == 200 and again.json()["id"] == vid
    hist = client.get(f"/api/clientes/{cid}/visitas", headers=h).json()
    assert len(hist) == 1 and datetime.fromisoformat(hist[0]["fecha_hora"]) == datetime.fromisoformat(marcada)


@pg_only
def test_someone_elses_visit_id_is_409(pg):
    cid_a, h_a = _user(pg, "a")
    cid_b, h_b = _user(pg, "b")
    vid = _visitar(cid_a, h_a).json()["id"]
    assert _visitar(cid_b, h_b, id=vid).status_code == 409


@pg_only
def test_history_filters_city_and_date_newest_first(pg):
    cid_m, h = _user(pg, "a")
    with pg.begin() as c:
        uid = c.execute(text("SELECT user_id FROM clientes WHERE id = :c"), {"c": cid_m}).scalar()
        cid_s = str(c.execute(text("""INSERT INTO clientes (user_id, external_id, nombre_negocio, municipio)
                                      VALUES (:u, 'C2', 'Loja Sarandi', 'Sarandi') RETURNING id"""), {"u": uid}).scalar())
    ayer = (datetime.now(timezone.utc) - timedelta(days=1, hours=1)).isoformat()
    _visitar(cid_m, h, fecha_hora=ayer)
    _visitar(cid_m, h, nota="hoy")
    _visitar(cid_s, h)
    todas = client.get("/api/clientes/visitas", headers=h).json()
    assert len(todas) == 3 and todas[-1]["fecha_hora"] < todas[0]["fecha_hora"]
    solo_m = client.get("/api/clientes/visitas", params={"ciudad": "maringa"}, headers=h).json()
    assert {v["municipio"] for v in solo_m} == {"Maringá"} and len(solo_m) == 2
    hoy = datetime.now(timezone(timedelta(hours=-3))).date().isoformat()
    de_hoy = client.get("/api/clientes/visitas", params={"desde": hoy}, headers=h).json()
    assert len(de_hoy) == 2 and all(v["nombre"] for v in de_hoy)
    assert client.get("/api/clientes/visitas", params={"ciudad": "Narnia"}, headers=h).status_code == 422


@pg_only
def test_delete_recomputes_ultima_visita(pg):
    cid, h = _user(pg, "a")
    antes = (datetime.now(timezone.utc) - timedelta(days=2)).isoformat()
    _visitar(cid, h, fecha_hora=antes)
    vid = _visitar(cid, h).json()["id"]
    assert client.delete(f"/api/clientes/visitas/{vid}", headers=h).status_code == 204
    (fila,) = client.get("/api/clientes", headers=h).json()
    assert datetime.fromisoformat(fila["ultima_visita"]) == datetime.fromisoformat(antes)
    assert client.delete(f"/api/clientes/visitas/{vid}", headers=h).status_code == 404  # reintento: ya no está


@pg_only
@pytest.mark.parametrize("fecha", [timedelta(hours=1), -timedelta(days=31)])
def test_implausible_fecha_hora_is_422(pg, fecha):
    cid, h = _user(pg, "a")
    assert _visitar(cid, h, fecha_hora=(datetime.now(timezone.utc) + fecha).isoformat()).status_code == 422


@pg_only
def test_no_contact_fields_in_any_response(pg):
    cid, h = _user(pg, "a")
    bodies = [_visitar(cid, h, nota="ok").text,
              client.get("/api/clientes/visitas", headers=h).text,
              client.get(f"/api/clientes/{cid}/visitas", headers=h).text]
    assert not any(CONTACT.search(b) for b in bodies)
