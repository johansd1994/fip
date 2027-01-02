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

## Seguimiento en vivo (S09)

Requiere la migración 0014 (haz un respaldo antes de aplicarla a una base con datos). Es un proceso aparte del worker de trabajos.

### Worker real

Consume cuota del proveedor y **exige autorización**. Está apagado por defecto: necesita `LIVE_ENABLED=true`, `API_FOOTBALL_ENABLED=true` y `API_FOOTBALL_KEY`.

```bash
uv run python -m src.pipelines.live.cli run
```

Sólo consulta en vivo mientras un partido vigilado está entre su inicio y su cierre, cada 5 minutos como mínimo (más espaciado si la cuota no alcanza). El cupo en vivo es de 50 en 24 horas; el calendario y el cierre usan el cupo general. No guarda cursor: al reiniciarlo recalcula el plan desde la base. Ctrl+C lo detiene y deja el estado `stopped`.

Estado en `metadata.live_worker` (una fila):

| state | Significado | Acción |
|---|---|---|
| active | hay partidos que seguir: consulta o espera la siguiente | ninguna; `next_poll_at` indica cuándo |
| paused | no hay partidos, o reintenta tras un fallo pasajero (`error_code` con su nombre) | sin código, ninguna; con código, revisar red, proveedor o base. El código de la base se borra al completar el siguiente turno; el del proveedor, con la siguiente solicitud correcta |
| no_quota | cupo agotado o bloqueo por 429 | esperar; no cambiar de cuenta |
| stopped | se detuvo; con `error_code`, por un error que no se arregla solo | `ProviderAuthError`/`ProviderConfigError`: revisar credenciales y configuración; `ProgrammingError`, `IntegrityError` o `DataError`: revisar migraciones (`uv run alembic current`) y datos, y volver a iniciarlo |

`heartbeat_at` avanza al menos cada 30 segundos, también durante las esperas. Si tiene varios minutos de antigüedad y el estado no es `stopped`, el proceso murió (por ejemplo, al cerrar la terminal sin Ctrl+C).

Sólo puede haber un worker por base. El segundo termina con «Ya hay un worker en vivo» y código distinto de cero. El bloqueo pertenece a la conexión: si el proceso muere se libera solo, y si el worker pierde esa conexión (por ejemplo, al reiniciar PostgreSQL) se detiene sin escribir más; hay que volver a iniciarlo. Un partido que desaparece de la respuesta en vivo no se da por terminado: se confirma con el cierre del día. Las fallas pasajeras (proveedor, o conexión perdida o rechazada de la base) se reintentan con espera creciente, hasta 15 minutos. Cualquier otro error de la base (tabla ausente, restricción, datos) detiene el worker con código distinto de cero, para no gastar cuota en solicitudes que no se pueden guardar.

### Predicción en vivo

El worker guarda una predicción por cada estado nuevo sólo si la versión de `configs/in_play.json` está registrada ([diseño](../ml/04-in-play.md#diseño-de-t3b)). Para registrarla hacen falta las dos reglas aceptadas en `artifacts/in_play/evaluation.json` de esa misma versión (`in_play.cli evaluate`). Predecir necesita las dependencias de modelos (`uv sync --group models`); sin ellas el worker sigue los partidos sin predecir y lo avisa.

```bash
uv run python -m src.pipelines.in_play.cli register          # sólo informa
uv run python -m src.pipelines.in_play.cli register --write  # la da de alta como candidata
```

Repetirlo no cambia nada. Si la versión no está registrada, el worker sigue sin predecir y registra una vez `in_play_version_not_registered`; si el modelo falta o es de otro código, lo avisa al iniciar. Un fallo del cálculo (`prediction_failed`) no detiene el seguimiento y se reintenta en la vuelta siguiente. Cada predicción sin probabilidades lleva su motivo en `ml.live_predictions.unavailable_reason`. Sin pronóstico M3 publicado antes del inicio (`models cli upcoming --write`), el motivo es `no_pre_match_forecast`. Las sirve la API (`GET /api/v1/live`) y las muestra la pantalla «En vivo».

### Repetición sintética

Jornada inventada de ocho partidos (goles, gol anulado, roja, tiempo añadido, prórroga y penales, suspensión, respuestas atrasadas y repetidas, caídas del proveedor, 429, respuesta vacía y datos sin eventos). No usa red ni clave. **Sólo se ejecuta en una base cuyo nombre termine en `_test`**; sus datos quedan con el proveedor `synthetic_replay`, para etiquetarlos como «Datos sintéticos».

```bash
docker compose exec -T postgres createdb -U fip football_replay_test
export DATABASE_URL=...   # la URL de .env, con la base football_replay_test
uv run alembic upgrade head
uv run python -m src.pipelines.live.cli replay --speed 60
unset DATABASE_URL
```

`--speed` son los segundos simulados por segundo real: con 60, las cinco horas de la jornada duran unos cinco minutos. Cada ejecución simula una fecha posterior a la anterior, sin mezclarlas.

## Conjuntos de datos de temporadas (ADR 013)

Requiere la migración 0015. Las versiones y los SHA-256 están en `configs/datasets.yaml`, incluido el commit de openfootball.

```bash
uv run python -m src.pipelines.datasets.cli download          # a data/external/, con manifiesto
uv run python -m src.pipelines.datasets.cli import            # simulación: no escribe
uv run python -m src.pipelines.datasets.cli import --apply
uv run python -m src.pipelines.transformation.cli metrics
```

`teams` en ese archivo son parejas revisadas a mano (ID de 11footy: ID de API-Football) para equipos con pocos partidos comunes. Antes de aplicar, revisa «Posibles duplicados» en la simulación; sólo detecta nombres iguales.

La importación se niega si hay calendarios de API-Football pendientes (`transformation.cli fixtures`) o si un archivo falta o está alterado. Es una sola transacción. Haz un respaldo y ensaya en una copia antes de la base principal. Las filas en cuarentena por equipo, partido o liga se reintentan al volver a publicar los calendarios una vez creados los vínculos.

### Resultados diarios (Open Matchday)

```bash
uv run python -m src.pipelines.datasets.cli refresh                 # último commit, los siete archivos
uv run python -m src.pipelines.datasets.cli import-results          # simulación: no escribe
uv run python -m src.pipelines.datasets.cli import-results --apply
uv run python -m src.pipelines.transformation.cli metrics
```

Sólo termina partidos ya guardados: antes publica los calendarios pendientes. Usa la última descarga completa y toma su hora como `observed_at`. Las eliminatorias no se publican y los nombres que no puede vincular quedan en cuarentena; revisa la simulación.

### Jugadores y planillas (entrega B2)

Requiere la migración 0017 y los partidos ya importados (`import` e `import-results`). Para los jugadores de Open Matchday requiere además una descarga de `refresh` y los nombres de equipo vinculados por `import-results --apply`; sin ninguna descarga completa, avisa y carga sólo 11footy, y con un archivo alterado no carga nada.

```bash
uv run alembic upgrade head
uv run python -m src.pipelines.datasets.cli download
uv run python -m src.pipelines.datasets.cli refresh
uv run python -m src.pipelines.datasets.cli import-results --apply
uv run python -m src.pipelines.datasets.cli import-players          # simulación: no escribe
uv run python -m src.pipelines.datasets.cli import-players --apply
```

Importa de 2022/23 a 2026/27. En 2022/23 a 2024/25 sólo añade el ID de 11footy al partido guardado y su planilla; no crea ni cambia partidos, y un partido con estadísticas de API-Football se queda con ellas. La primera carga de esas temporadas tarda unos 6 minutos, usa hasta 1,1 GB de memoria y deja la base en unos 720 MB compactada; como la simulación revierte todo, deja espacio sin reutilizar hasta que actúe `VACUUM`. La simulación hace todo el trabajo y lo revierte, así que tarda lo mismo que la carga. Es una sola transacción y repetirla con los mismos archivos no cambia nada. Haz un respaldo y ensaya en una copia antes de la base principal. Las planillas rechazadas quedan en `bronze.quarantine` con su regla y se vuelven a juzgar en la siguiente importación, también con una versión nueva de los datos. El informe cuenta también los partidos en que los goles de los jugadores no dan el marcador; esos datos se dejan como vienen. Un jugador vinculado con inicial pasa a mostrarse con su nombre completo.

Para deshacer el vínculo de un jugador:

```bash
uv run python -m src.pipelines.datasets.cli unlink-player --player-id 123          # simulación
uv run python -m src.pipelines.datasets.cli unlink-player --player-id 123 --apply
```

Las líneas «(Open Matchday; N de otra fuente)» cuentan los partidos que completa esa fuente y los N que no toca. Si aparece «Nombres de equipo sin vincular», sus partidos quedan en cuarentena (`DQ_TEAM`): comprueba en el archivo de resultados que la grafía es del mismo club, añádela en `open_matchday.aliases` de `configs/datasets.yaml` y repite.

Las filas y los ID de 11footy y Open Matchday pasan a un jugador nuevo (si el jugador no es de API-Football, sólo los de Open Matchday) y el vínculo queda registrado como `manual_unlink`, así que la siguiente importación no lo rehace. El downgrade de 0017 se niega mientras haya planillas importadas.

## Predicción de próximos partidos (ml/02)

Requiere la migración 0016 (respaldo antes de aplicarla a una base con datos) y el campeón y el M3 registrados. En este orden:

```bash
uv run python -m src.pipelines.datasets.cli refresh
uv run python -m src.pipelines.datasets.cli import-results --apply
uv run python -m src.pipelines.datasets.cli import-players --apply
uv run python -m src.pipelines.transformation.cli metrics
uv run python -m src.pipelines.models.cli upcoming --write
uv run python -m src.pipelines.cards.cli upcoming --write
```

`import-players` actualiza planillas y equipo actual; las predicciones de resultado no usan esos datos, las de tarjetas sí.

Sin `--write`, `upcoming` sólo muestra el resultado; conviene mirarlo antes. Cada línea tiene la hora de Bogotá, los equipos, las probabilidades del campeón (local/empate/visitante), los goles esperados y tres marcadores de M3 y los avisos; al final, los partidos omitidos y el motivo (`already_started`, `not_scheduled`, `has_result`, `not_regular_season`, `rescheduled`, `not_in_fit_data`).

- Con `stale_results`, actualiza resultados antes de guardar: la fuerza de los equipos está atrasada.
- Repetir agrega filas nuevas; para medir cuenta la última anterior al inicio. Tras un cambio de horario, vuelve a calcular.
- Las filas no se pueden modificar ni borrar. El downgrade de 0016 se niega mientras haya alguna.
- El aviso «el código de los modelos no es el registrado» no detiene el comando: compara el hash de `src/ml`, `src/domain/features.py` y `src/pipelines/models/data.py` con el de la versión.

## Pronóstico de tarjetas (ml/03, T1)

```bash
uv run python -m src.pipelines.cards.cli evaluate
```

Sólo lee 2022/23 y 2023/24 y no escribe en la base. Deja `evaluation.json` y `summary.md` en `artifacts/cards/` (`--out` para otra carpeta) y tarda menos de un minuto. Con los mismos datos, los archivos son idénticos.

## Predicción en vivo (ml/04, T3a)

```bash
uv run python -m src.pipelines.in_play.cli fit        # escribe configs/in_play.json
uv run python -m src.pipelines.in_play.cli evaluate   # deja artifacts/in_play/
```

No escriben en la base ni usan la red; tardan menos de un minuto y son deterministas. `fit` lee los archivos fijados de 11footy (2010/11 a 2022/23); `evaluate`, sólo 2023/24 y en sólo lectura. Si cambia el código del ajuste, `evaluate` pide repetir `fit`.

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

### Próximos partidos (T2)

Requiere la migración 0018 (respaldo antes de aplicarla a una base con datos). Va al final de la rutina diaria de predicciones, después de `import-players`:

```bash
uv run python -m src.pipelines.cards.cli upcoming          # ensayo, no escribe
uv run python -m src.pipelines.cards.cli upcoming --write
```

Tarda cerca de 30 segundos. Cada partido muestra las amarillas esperadas (y el promedio de la liga), «5 o más», la frecuencia de rojas, los avisos y los tres titulares probables con más riesgo de cada equipo, con la fecha de su planilla. Los omitidos usan los motivos de `models cli upcoming`, más `no_card_data`.

- Con `stale_sheets`, ejecuta antes `refresh`, `import-results --apply` e `import-players --apply`.
- Las filas no se pueden modificar ni borrar; repetir agrega otras y cuenta la última anterior al inicio. El downgrade de 0018 se niega mientras haya alguna.
