"""Lugares tarjeteados contra Postgres real: aislamiento por usuario, orden, filtros, reenvío sin duplicar.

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
from app.routes import lugares

PG = os.environ.get("TEST_PG_URL")
pg_only = pytest.mark.skipif(not PG, reason="TEST_PG_URL no definido (Postgres desechable)")
client = TestClient(app)
CONTACT = re.compile(r"telefone|telefono|\bddd|correio|correo|\bemail|e_mail|\bfax\b", re.IGNORECASE)
USERS_DDL = """CREATE TABLE IF NOT EXISTS users (id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    username VARCHAR(255) UNIQUE NOT NULL, password_hash VARCHAR(255) NOT NULL DEFAULT 'x')"""
MARINGA = (-23.4205, -51.9330)
MARIALVA = (-23.4855, -51.7927)


def test_migration_014_and_bootstrap_ddl_are_identical():
    lines = (Path(__file__).resolve().parent.parent / "migrations" / "014_lugares_tarjeteados.sql").read_text(encoding="utf-8").splitlines()
    body = " ".join(line for line in lines if not line.startswith("--"))
    assert " ".join(body.split()) == " ".join(bootstrap.LUGARES_TARJETEADOS_DDL.split())


@pytest.fixture
def pg(monkeypatch):
    url = make_url(PG)  # not an assert: python -O would strip it and the fixture DROPs tables
    if not (url.database or "").startswith("test") or url.host not in (None, "localhost", "127.0.0.1"):
        pytest.exit("TEST_PG_URL debe ser local y apuntar a una base cuyo nombre empiece por 'test'", returncode=2)
    engine = create_engine(PG)
    with engine.begin() as c:
        c.execute(text("DROP TABLE IF EXISTS lugares_tarjeteados CASCADE"))
        c.execute(text(USERS_DDL))
        c.execute(text("DELETE FROM users"))
        c.execute(text(bootstrap.LUGARES_TARJETEADOS_DDL))
        c.execute(text(bootstrap.LUGARES_TARJETEADOS_DDL))  # dos veces: idempotente
    monkeypatch.setattr(lugares, "db_engine", engine)
    yield engine
    with engine.begin() as c:
        c.execute(text("DROP TABLE IF EXISTS lugares_tarjeteados CASCADE"))
    engine.dispose()


def _user(engine, name):
    with engine.begin() as c:
        uid = str(c.execute(text("INSERT INTO users(username) VALUES (:n) RETURNING id"), {"n": name}).scalar())
    return {"Authorization": f"Bearer {create_jwt_token({'user_id': uid})}"}


def _crear(h, punto=MARINGA, **body):
    return client.post("/api/lugares", json={"lat": punto[0], "lon": punto[1], **body}, headers=h)


def _hace(**kw):
    return (datetime.now(timezone.utc) - timedelta(**kw)).isoformat()


@pg_only
def test_create_sets_city_from_coords(pg):
    h = _user(pg, "a")
    res = _crear(h, tf=True, nota="  dejé 3  ")
    assert res.status_code == 201, res.text
    lugar = res.json()
    assert lugar["ciudad"] == "Maringá" and lugar["tf"] is True and lugar["tt"] is False and lugar["nota"] == "dejé 3"
    assert _crear(h, punto=MARIALVA).json()["ciudad"] == "Marialva"


@pg_only
def test_users_are_isolated(pg):
    a, b = _user(pg, "a"), _user(pg, "b")
    lid = _crear(a).json()["id"]
    assert client.get("/api/lugares", headers=b).json() == []
    assert client.patch(f"/api/lugares/{lid}", json={"tt": True}, headers=b).status_code == 404
    assert client.delete(f"/api/lugares/{lid}", headers=b).status_code == 404
    (mio,) = client.get("/api/lugares", headers=a).json()
    assert mio["tt"] is False  # B no pudo cambiarlo


@pg_only
def test_newest_first_and_filters(pg):
    h = _user(pg, "a")
    _crear(h, tf=True, fecha_hora=_hace(days=3), nota="viejo")
    _crear(h, punto=MARIALVA, tt=True, fecha_hora=_hace(hours=1), nota="marialva")
    _crear(h, tf=True, tt=True, fecha_hora=_hace(minutes=5), nota="nuevo")
    notas = lambda **q: [x["nota"] for x in client.get("/api/lugares", params=q, headers=h).json()]  # noqa: E731
    assert notas() == ["nuevo", "marialva", "viejo"]
    assert notas(ciudad="maringa") == ["nuevo", "viejo"]
    assert notas(tf="true") == ["nuevo", "viejo"]
    assert notas(tt="true", tf="false") == ["marialva"]
    hace_2_dias = (datetime.now(timezone(timedelta(hours=-3))) - timedelta(days=2)).date().isoformat()
    assert notas(desde=hace_2_dias) == ["nuevo", "marialva"]
    assert notas(hasta=hace_2_dias) == ["viejo"]
    assert client.get("/api/lugares", params={"ciudad": "Narnia"}, headers=h).status_code == 422


@pg_only
def test_resend_with_same_client_uuid_does_not_duplicate(pg):
    h = _user(pg, "a")
    cu = str(uuid.uuid4())
    first = _crear(h, client_uuid=cu, tf=True)
    again = _crear(h, client_uuid=cu, tf=True)
    assert first.status_code == 201 and again.status_code == 200 and again.json()["id"] == first.json()["id"]
    assert len(client.get("/api/lugares", headers=h).json()) == 1
    # el mismo client_uuid en OTRO usuario es un lugar distinto (único por usuario)
    otro = _user(pg, "b")
    assert _crear(otro, client_uuid=cu).status_code == 201


@pg_only
def test_patch_only_sent_fields_and_delete(pg):
    h = _user(pg, "a")
    lid = _crear(h, tf=True, nota="x").json()["id"]
    res = client.patch(f"/api/lugares/{lid}", json={"tt": True, "fecha_hora": _hace(days=1)}, headers=h)
    assert res.status_code == 200 and res.json()["tf"] is True and res.json()["tt"] is True and res.json()["nota"] == "x"
    assert client.patch(f"/api/lugares/{lid}", json={"nota": ""}, headers=h).json()["nota"] is None
    assert client.patch(f"/api/lugares/{lid}", json={}, headers=h).status_code == 422
    assert client.delete(f"/api/lugares/{lid}", headers=h).status_code == 204
    assert client.delete(f"/api/lugares/{lid}", headers=h).status_code == 404


@pg_only
@pytest.mark.parametrize("pedido", ["post", "patch"])
def test_future_time_is_rejected(pg, pedido):
    h = _user(pg, "a")
    futura = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()
    if pedido == "post":
        assert _crear(h, fecha_hora=futura).status_code == 422
    else:
        lid = _crear(h).json()["id"]
        assert client.patch(f"/api/lugares/{lid}", json={"fecha_hora": futura}, headers=h).status_code == 422


@pg_only
def test_outside_parana_is_rejected(pg):
    h = _user(pg, "a")
    assert _crear(h, punto=(MARINGA[1], MARINGA[0])).status_code == 422  # lat/lon al revés


@pg_only
def test_no_contact_fields(pg):
    h = _user(pg, "a")
    bodies = [_crear(h, nota="ok").text, client.get("/api/lugares", headers=h).text]
    assert not any(CONTACT.search(b) for b in bodies)
