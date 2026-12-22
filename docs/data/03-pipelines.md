# Pipeline y calidad de datos

## Estrategia
- Ingesta Inicial: manifest de datasets autorizados, referencia/cobertura, fixtures, selección de eventos; paginación y checkpoint sólo después de commit.
- Incremental: calendario próximos 7 días y recientes, lineups alrededor del inicio, lesiones según cuota/ventana, resultados pendientes y correcciones. No pedir todo cada vez.
- Worker calcula budget persistente y reserva intento antes del HTTP. 429: respetar Retry-After y no gastar presupuesto adicional si agotado. Timeout, 5xx backoff con jitter hasta max_retries, sin retry automático de 401/403. 200 puede retornar errors/paging: validar envelope. Redactar key.
- Bronze: commit del raw autorizado o puntero+hash junto a metadata; cuarentena si schema no cumple. Conservar cada observación. Idempotencia por contenido y evento/revisión.
- Silver: normalización de tipos/UTC/enums, canonical mapping. Ambigüedad → review manual. No combinar xG de modelos/proveedores sin indicarlo.
- Gold: mart incremental por fixtures afectados; recalcular features sólo para ventanas invalidadas, persistir linaje.
- Graph: snapshots por partido/equipo/ventana de eventos completos, algoritmos versionados (S10).
- ML: batch de features point-in-time, inferencia escribe append-only; model registry; worker publica cambios.

```mermaid
stateDiagram-v2
  [*] --> Queued
  Queued --> Running
  Running --> RawCommitted
  RawCommitted --> Validated
  RawCommitted --> Quarantined
  Validated --> Published
  Running --> RetryWait
  RetryWait --> Queued
  Running --> Failed
  Quarantined --> Queued: corrección parser/mapping
  Published --> [*]
```

## DQ reglas
| Regla | Severidad | Acción |
|---|---|---|
| DQ01 claves/referencias nulas o duplicadas | Critical | rollback silver, cuarentena |
| DQ02 score/campos de dominio negativos | Critical | no publicar revisión |
| DQ03 validación JSON y contract drift | Critical | raw y alerta, no transformar |
| DQ04 cobertura nula / falta xG | Warning | null + bandera, no inventar |
| DQ05 timestamp futuro respecto a cutoff | Critical | bloquear feature/predicción |
| DQ06 mapeo incierto jugador/club | Critical para fusionar | cola de revisión; no merge |
| DQ07 falta de paginación / conteos | Critical | ejecución incompleta, reanudar |
| DQ08 anomalía de frescura | Warning | UI stale; fallback |
| DQ09 corrección/VAR | Info | versionar evento y recalcular si aplica |
| DQ10 fuente/commit/lineage faltante | Critical | bloquear exportación/modelo |
| DQ11 stat unit inconsistente | Critical | cuarentena |
| DQ12 odds/datos excluidos | Critical | no ingestar campos fuera de alcance |

Los endpoints de negocio leen silver/gold, nunca raw. Persistir errores con run_id, conteos y hashes; fixtures sintéticos versionados para probar replays.
