# Operaciones, recuperación y observabilidad

## Problemas habituales
| Síntoma | Diagnóstico | Acción |
|---|---|---|
| API 503 ready, health ok | docker compose ps/logs postgres, pg_isready, DATABASE_URL | corregir credenciales/puerto; reintentar; no borrar volumen |
| Frontend sin API | comprobar curl API; proxy Vite; DevTools | arrancar backend 8000; no sustituir con datos fake sin etiqueta |
| Puerto ocupado | Windows Get-NetTCPConnection / netstat -ano | configurar puerto y URL/proxy consistente |
| 401/403 provider | token/plan/terms | detener jobs, rotar key si comprometida |
| 429 / quota | headers/ledger + dashboard | esperar ventana, reducing scope/poll; no cambiar cuenta para eludir límites |
| Error 200 con envelope errors | raw autorizado + run log | cuarentena, corregir parser, replay |
| StatsBomb schema drift | manifest/commit mismatch | fijar commit, adaptar parser con fixtures/test |
| Sin cobertura de lesiones/xG | coverage matrix | desconocido, degrade/no feature, informar |
| Predicción inconsistente | version/hash/feature cutoff | bloquear modelo, volver a champion anterior auditado |
| DB migration failure | alembic current + logs | restaurar DB de prueba primero; no ejecutar downgrade ciego |
| Live stale | worker/lease/quota/source | indicar stale visible, reanudar desde checkpoint y refetch |
| OOM GNN | memoria y batch | reducir graph window/batch, CPU o suspender experimento |

## Backup antes de migración (Git Bash)
Los backups pueden incluir datos con restricciones. Verifica permisos, destino privado, espacio y retención; no subir al Git.
```bash
mkdir -p artifacts/backups
docker compose exec -T postgres pg_dump -U fip -Fc football > artifacts/backups/football.dump
docker compose exec -T postgres pg_restore --list < artifacts/backups/football.dump
```
Restore sólo en DB nueva de prueba con aprobación (ajusta usuario según .env):
```bash
docker compose exec -T postgres createdb -U fip football_restore
docker compose exec -T postgres pg_restore -U fip -d football_restore --no-owner --exit-on-error < artifacts/backups/football.dump
```
Comprobar conteos, hashes, migration revision, permisos y consultas. Nunca restaura sobre original sin confirmación. Respaldar también artefactos aprobados y manifest; DB no incluye todos los archivos locales. Registrar procedimiento RPO/RTO medido en S09. Eliminar backups sólo según política aprobada.

## Observabilidad
Log JSON con timestamp UTC, level, run_id/request_id, job type, provider, endpoint sin secretos, latency_ms, counts, state, error_code. Métricas: quota_remaining, failed_runs, latest_success_at, stale_age, DQ critical, candidate/champion y drift, p95 API. No raw secrets ni URL passwords. Rotación local y retención (propuesta 14 días logs, confirmar términos de raw y política de retención). Scheduler se detiene ante critical/quota, conserva cursor; lock PostgreSQL impide doble ejecución.
