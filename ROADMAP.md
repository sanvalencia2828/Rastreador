# Roadmap — Rastreador

Estado verificado contra el código y los tests de esta rama (`pytest tests`: 233 pasan, 28 se omiten sin `TEST_PG_URL`; en CI corren contra PostGIS).
Solo se marca `[x]` lo que existe en el código y tiene test o se comprobó a mano.

## Fase 1 — Datos

- [x] ETL de CNPJ de la Receita Federal (`cnpj_etl.py`, `cnpj_etl_polars.py`)
- [x] Descarga y filtrado de Maringá en streaming, con reintentos y verificación CRC (`scripts/descargar_maringa.py`, `tests/test_descargar_maringa.py`)
- [x] `load_filtered_cnpj.py` con validación de entrada, detección de codificación y reinicio de la geocodificación si cambia la dirección (`tests/test_load_filtered_cnpj.py`)
- [x] Geocodificación con reintentos limitados (`MAX_GEOCODE_ATTEMPTS`), errores de red separados y corte tras 5 seguidos (`enriquecer_lojas.py`, `tests/test_enriquecer_lojas.py`)
- [x] Lista única de ciudades: Pirapó/Cambira sustituidas por Marialva/Mandaguari (`cities.py`)
- [ ] Confirmar el código de la Receita de Mandaguari (hoy `None`: el loader rechaza sus filas)
- [ ] Confirmar en producción la grafía de `municipio` (p. ej. "Maringá" con tilde)
- [ ] Sustituir el JSON versionado de Londrina por datos de la región de Maringá, o documentar por qué se mantiene

## Fase 2 — API

- [x] `GET /api/heatmap` solo con coordenadas reales y sin datos de contacto (`tests/test_heatmap_coords.py`)
- [x] `GET /api/clusters/emergentes` con `ST_ClusterDBSCAN` de PostGIS
- [ ] Clusters sin base de datos: hoy el respaldo reparte comercios en 5 polos fijos por hash, no los calcula
- [x] Ciudades: `GET/POST /api/cities`, rutas y estadísticas por ciudad
- [x] Clientes: `GET /api/clientes` y `POST /api/clientes` filtrados por usuario (`tests/test_clientes_api.py`)
- [x] Rutas semanales `POST /api/routes/generate-week` y `/api/routes/generate` desde los clientes del usuario (`tests/test_generate_week.py`, `tests/test_rutas_semana.py`)
- [x] Cobertura de calles por usuario `GET /api/street-coverage` con trigger en PostGIS (`tests/test_street_coverage_trigger.py`)
- [x] Auth: login/registro con scrypt, límite de intentos y rutas protegidas (`tests/test_auth_login.py`, `tests/test_auth_required.py`)
- [x] OSRM solo si `OSRM_URL` apunta a un host privado (`tests/test_osrm_privacy.py`)

## Fase 3 — Frontend

- [x] Mapa con Leaflet (`frontend/src/app/components/MapView.tsx`, `dashboard/MapaCobertura.tsx`)
- [ ] Migrar el mapa a MapLibre o quitar `maplibre-gl` y `react-map-gl` de `package.json` (instalados, sin uso)
- [x] Selector de día (lunes a viernes) para Maringá en la página de generar ruta
- [x] Página `/week` con las rutas semanales
- [x] Página "Novo cliente" (`/clientes/nuevo`) con GPS del navegador
- [x] Login con token de sesión y redirección en 401

## Fase 4 — Infraestructura

- [x] Docker Compose con PostGIS y servicios de ML
- [ ] Servicio `api` en Docker Compose (está comentado; el puerto 8001 no coincide con el 8000 del README)
- [x] Render: `render.yaml` con `healthCheckPath: /health` y PostGIS habilitado al arrancar
- [x] CI en GitHub Actions: pytest contra PostGIS, tests del pipeline de ML y build del frontend
- [ ] Demo pública que responda: hoy `rastreador-ochre.vercel.app` da 404 y `rastreador-api.onrender.com` no responde

## Fase 5 — Privacidad

- [x] Tests que impiden datos de contacto en archivos versionados (`tests/test_no_contact_data.py`, `tests/test_clientes_privacy.py`)
- [x] `clientes*.csv` fuera de git y respuestas públicas sin teléfonos (`tests/test_db_privacy.py`)

## Pendiente

- [ ] Arreglar la demo de Vercel o apuntarla a la API de Render
- [x] Licencia MIT (`LICENSE`)
- [ ] Resolver los 3 PR abiertos (#2, #3, #4)
- [ ] Importador de Google Maps y `/api/v1` (pendientes del PR #3, cerrado sin fusionar)
- [x] Documentar las variables de entorno en `.env.example`
- [ ] Mensajes de consola compatibles con Windows (cp1252) en la generación de datos de muestra
