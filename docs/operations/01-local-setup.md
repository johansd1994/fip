# Getting started (Windows 11 + Git Bash + VS Code)

## Preflight
1. Descomprime el ZIP en una ruta corta fuera de carpetas sincronizadas si es posible. Abre Git Bash en esa carpeta.
2. Instala Git, VS Code, uv, Node 22 LTS (>=22.22), Docker Desktop con WSL2 según documentación oficial. No reinstales si ya tienes herramienta compatible.
3. Ejecuta:
```bash
git --version
uv --version
uv python list --only-installed
node --version
npm --version
docker version
docker compose version
```
Registra versión/CPU/RAM/disco libre en S00 REVIEW.md. Asegura que Docker Engine está iniciado. Si Python 3.12 no está instalado: `uv python install 3.12`. No usar Python de Microsoft Store ambiguo.

## Entorno, PostgreSQL y migración
```bash
cp -n .env.example .env   # -n: no reemplaza un .env existente
# Edita .env: password local, puerto y URL consistentes.
docker compose config --quiet
docker compose up -d postgres
docker compose ps
docker compose exec postgres pg_isready -U fip -d football
uv sync --group dev --group analysis --group models --group ml
uv run alembic upgrade head
uv run alembic current
```
Si 5432 ocupado, cambia POSTGRES_PORT y DATABASE_URL. Si cambias POSTGRES_USER/DB en volumen existente, no se recrea automáticamente; usa nuevo proyecto/volumen tras backup, no borres sin permiso. Password con caracteres reservados en URL debe percent-encode. La migración 0001 sólo crea metadata schema; S02 agrega modelo real. No activar API real todavía.

## Backend (terminal A)
```bash
uv run python -m uvicorn football_api.main:app --app-dir apps/api/src --host 127.0.0.1 --port 8000 --reload --reload-dir apps/api/src --reload-dir src
```
```bash
curl http://127.0.0.1:8000/api/v1/health
curl http://127.0.0.1:8000/api/v1/ready
```
Health debe 200 incluso DB caída; ready 200 con DB, 503 sin DB. API docs http://127.0.0.1:8000/docs.

## Frontend (terminal B)
```bash
cd apps/web
npm install
npm run dev
```
Abre http://localhost:5173. Debe abrir el inicio con filtros y partidos; sin backend muestra un error con botón para reintentar. Vite proxy local /api; no config provider key en cliente. Prototipo completo aparte en docs/design/prototype.html (no representa aplicación implementada).

## Pruebas de extremo a extremo
Requieren el Microsoft Edge instalado (Windows 11 lo trae). No se descarga ningún navegador: `npm ci` no lo hace y no hay que ejecutar `playwright install`.

```bash
cd apps/web
npm run test:e2e   # compila y usa los puertos 4182 (API sintética) y 4183; no toca 8000 ni 5173
npm run captures   # capturas públicas con datos sintéticos
```
No necesitan Docker, base de datos ni API key. Trazas y resultados quedan en `test-results` (ignorado por Git). `ops/scripts/check.sh` no las incluye, para que funcione sin Edge; ejecútalas aparte.

## Git y pruebas
```bash
git init
git status --short
# Tras verificar .gitignore y no secretos, usa una rama si el usuario autoriza.
bash ops/scripts/check.sh
uv run mypy src/config src/application
```
Generar y revisar locks (uv.lock, apps/web/package-lock.json) después de instalación exitosa; luego `uv sync --locked --group dev --group analysis --group models --group ml` y `npm ci`. Desde S06 las pruebas necesitan el grupo `ml` (XGBoost y LightGBM). Opcionales: agregar `--group data --group graph` sólo al sprint aplicable. No lanzar live tests automáticamente.

## Parar
Ctrl+C en terminales. `docker compose stop` conserva volumen. `docker compose down` conserva volumen por defecto. Nunca agregar -v sin respaldo y confirmación. Ver runbook.

## Seguimiento en vivo (S09)

`LIVE_ENABLED` (por defecto `false`) permite que `python -m src.pipelines.live.cli run` consulte al proveedor. `API_FOOTBALL_LIVE_RESERVE` (por defecto 50) es la parte del presupuesto diario reservada al vivo. Si no se define, es 50 o el presupuesto diario, lo que sea menor; si se define, no puede superar el presupuesto diario. La repetición sintética no necesita ninguna de las dos. Comandos y estados en el [runbook](02-runbook.md).

## Registro de modelos (S06)

La migración 0010 crea el esquema `ml`. Haz un respaldo antes de aplicarla a una base con datos. Su downgrade se niega a borrar `ml.model_promotions` si tiene filas.

Los artefactos registrados viven en `artifacts/registry` y el historial de MLflow en `artifacts/mlflow`; Git ignora ambos. PostgreSQL decide el campeón: si `artifacts/registry` se pierde, `predict` usa M0 con aviso hasta que se registre de nuevo la misma evaluación.

### Evaluación final con 2024/25

**2024/25 ya se abrió, el 2026-12-24, y la migración 0011 está aplicada a la base principal** ([reporte](../../reports/s06-final/report.md)). Repetirla añade otra apertura al registro y exige autorización expresa. Pasos, en orden:

1. Commit y push del código (el comando exige árbol limpio y `HEAD` en la rama remota).
2. Respaldo y `uv run alembic upgrade head` (0011; su downgrade se niega a borrar aperturas).
3. `uv run python -m src.pipelines.transformation.cli metrics`, para que gold coincida con silver.
4. Ensayo, sin leer 2024/25: `uv run python -m src.pipelines.models.cli final`.
5. Con autorización: `uv run python -m src.pipelines.models.cli final --open-season 2024 --reason "motivo"`.

El reporte queda en `reports/generated/final` y los parámetros en `artifacts/final`. Si la corrida falla después de registrar la apertura, repetir la misma configuración es válido; si cambió el código, los datos abiertos o los resultados ya medidos, exige `--repeat-reason "motivo"`. El comando nunca cambia el campeón: si no mejora a M0, imprime el `promote` que hay que ejecutar.

### Publicar predicciones

Escribe en la base principal las predicciones de la evaluación final para servirlas por API. **Exige autorización.** No entrena, no repite la evaluación ni abre la temporada.

1. Respaldo y `uv run alembic upgrade head` (0012; su downgrade se niega a borrar predicciones).
2. Ensayo: `uv run python -m src.pipelines.models.cli publish`. Debe anunciar 24.528 nuevas.
3. `uv run python -m src.pipelines.models.cli publish --write`. Repetirlo inserta 0.

Lee `reports/s06-final`, `artifacts/final` y `artifacts/registry` (opciones `--out`, `--artifacts`, `--registry`). Tras una corrida nueva de `final`, cuyo reporte queda en `reports/generated/final`, añade `--out reports/generated/final`. Si algo no coincide con su hash o con la base, no publica nada.

La interfaz de MLflow es opcional y sólo local, con la telemetría apagada (Git Bash):

```bash
MLFLOW_DISABLE_TELEMETRY=true DO_NOT_TRACK=true \
  uv run mlflow ui --backend-store-uri sqlite:///artifacts/mlflow/mlflow.db --host 127.0.0.1
```
