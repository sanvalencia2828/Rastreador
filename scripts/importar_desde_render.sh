#!/usr/bin/env bash
# Copia UNA VEZ la base de Render (rastreador-db) a la base del VPS (docker-compose.prod.yml).
# Guía: docs/DEPLOY_VPS.md, paso "d0) Traer la base de Render".
#
#   scripts/importar_desde_render.sh
#
# - Pide la "External Database URL" de Render sin mostrarla en pantalla; no la guarda en ningún lado.
# - Solo levanta `db`. Córrelo ANTES de arrancar la API: la base del VPS tiene que estar vacía.
#   Si ya tiene tablas, se detiene sin tocar nada.
# - Guarda una copia del volcado en ~/respaldos-render/ (permisos 600) y lo carga en una sola
#   transacción: o entra todo o no entra nada.
# - Solo muestra conteos de filas, nunca datos.
#
# La base de Render tiene que estar accesible (si venció, pásala antes a un plan pago en el panel
# de Render). Usa la imagen postgres:18 solo como cliente (pg_dump/psql), que sirve para cualquier
# versión de Render.
# shellcheck disable=SC2016  # las '$VAR' entre comillas simples se expanden dentro de los contenedores
set -euo pipefail

cd "$(dirname "$0")/.."
COMPOSE=(docker compose -f docker-compose.prod.yml)
CLIENT_IMAGE="${CLIENT_IMAGE:-postgres:18}"
umask 077

[ -f .env ] || { echo "falta .env en $(pwd) (paso c de la guía)" >&2; exit 1; }

read -r -s -p "Pega la External Database URL de Render (no se verá en pantalla): " RENDER_URL
echo
case "$RENDER_URL" in
    postgres://* | postgresql://*) ;;
    *) echo "eso no parece una URL de Postgres (empieza por postgresql://)" >&2; exit 2 ;;
esac
export RENDER_URL

echo "1/5 Levantando solo la base del VPS..."
"${COMPOSE[@]}" up -d --wait db
"${COMPOSE[@]}" stop api > /dev/null 2>&1 || true

db_ctr="$("${COMPOSE[@]}" ps -q db)"
net="$(docker inspect -f '{{range $k, $v := .NetworkSettings.Networks}}{{$k}}{{"\n"}}{{end}}' "$db_ctr" | head -1)"
PGUSER="$("${COMPOSE[@]}" exec -T db sh -c 'printf %s "$POSTGRES_USER"' < /dev/null)"
PGDATABASE="$("${COMPOSE[@]}" exec -T db sh -c 'printf %s "$POSTGRES_DB"' < /dev/null)"
PGPASSWORD="$("${COMPOSE[@]}" exec -T db sh -c 'printf %s "$POSTGRES_PASSWORD"' < /dev/null)"
export PGUSER PGDATABASE PGPASSWORD

vps_psql() {  # psql 18 contra la base del VPS, por la red interna de Docker (no abre puertos)
    docker run --rm -i --network "$net" -e PGUSER -e PGDATABASE -e PGPASSWORD -e PGHOST=db \
        "$CLIENT_IMAGE" psql -X -v ON_ERROR_STOP=1 "$@"
}
render_psql() {
    docker run --rm -e RENDER_URL "$CLIENT_IMAGE" sh -c 'psql -X -v ON_ERROR_STOP=1 "$RENDER_URL" "$@"' sh "$@"
}

echo "2/5 Comprobando que la base del VPS está vacía..."
ntables="$(vps_psql -tAc "SELECT count(*) FROM pg_tables WHERE schemaname = 'public' AND tablename <> 'spatial_ref_sys'" < /dev/null)"
if [ "$ntables" != "0" ]; then
    echo "La base del VPS ya tiene $ntables tablas (¿arrancó la API antes?). No toco nada." >&2
    echo "Si no tiene nada que quieras conservar, vacíala y vuelve a correr este script:" >&2
    echo "  docker compose -f docker-compose.prod.yml down        # (sin -v no borra nada)" >&2
    echo "  docker volume rm rastreador_pgdata                    # BORRA la base del VPS" >&2
    exit 1
fi

echo "3/5 Conectando a Render..."
render_version="$(render_psql -tAc 'SHOW server_version' < /dev/null)" \
    || { echo "No pude conectar a Render. ¿La base está en plan pago y copiaste la External URL?" >&2; exit 1; }
render_count() { render_psql -tAc "SELECT count(*) FROM $1" < /dev/null 2> /dev/null || echo "-"; }
r_users="$(render_count users)"; r_clientes="$(render_count clientes)"
echo "    Render: Postgres $render_version, $r_users usuarios, $r_clientes clientes"

dump="$HOME/respaldos-render/render_$(date +%F_%H%M%S).sql"
mkdir -p "$(dirname "$dump")"
echo "4/5 Copiando la base de Render a $dump ..."
# solo el esquema public: PostGIS ya viene instalado en la imagen del VPS (y trae sus esquemas
# tiger y topology, que chocarían)
docker run --rm -e RENDER_URL "$CLIENT_IMAGE" \
    sh -c 'pg_dump "$RENDER_URL" --schema=public --no-owner --no-privileges' > "$dump.tmp"
mv "$dump.tmp" "$dump"
echo "    $(du -h "$dump" | cut -f1) copiados."

echo "5/5 Cargando la copia en la base del VPS (todo o nada)..."
# transaction_timeout solo existe desde Postgres 17 (el VPS usa 15), y el esquema public ya existe
sed -e '/^SET transaction_timeout/d' -e '/^CREATE SCHEMA public;$/d' "$dump" | vps_psql -q --single-transaction > /dev/null

count() { vps_psql -tAc "SELECT count(*) FROM $1" < /dev/null 2> /dev/null || echo "-"; }
v_users="$(count users)"; v_clientes="$(count clientes)"
echo
echo "Listo. VPS: $v_users usuarios, $v_clientes clientes (Render tenía $r_users y $r_clientes)."
if [ "$v_users" = "$r_users" ] && [ "$v_clientes" = "$r_clientes" ]; then
    echo "Los conteos coinciden. Ahora arranca todo con:"
    echo "  docker compose -f docker-compose.prod.yml up -d --build"
else
    echo "OJO: los conteos no coinciden; no arranques la API y revisa la salida de arriba." >&2
    exit 1
fi
