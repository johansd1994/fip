# Contrato API v1 (implementados: health, ready, leagues, fixtures, detalle de fixture, teams y métricas de equipo)

REST JSON, UUID/int según entidad canónica, UTC ISO 8601, schema OpenAPI generado y revisado por cambios. Los endpoints previstos se implementan en sprint correspondiente. Errores RFC-style: `{error:{code,message,request_id,details}}` sin trace ni secrets; standard FastAPI 422 se adapta S07. Version v1; breaking changes v2 y ADR. Colecciones envelope `items, next_cursor, as_of, source, freshness`, page_limit 1..100, stable sort. Filtros allowlist.

| Método/ruta bajo /api/v1 | Query o input | Salida | Sprint |
|---|---|---|---|
| GET /health | — | status/version | 00 |
| GET /ready | — | status/database; 503 temporal | 00 |
| GET /leagues | season, provider | coverage por competición | 07 |
| GET /fixtures | from,to,league_id,season,team_id,status,cursor,limit | calendario/score/observed_at | 07 |
| GET /fixtures/{id} | as_of opcional | detalle/revision/status | 07 |
| GET /fixtures/{id}/injuries | as_of | observaciones y availability | 07 |
| GET /fixtures/{id}/events | as_of,cursor | eventos/retract | 07/09 |
| GET /fixtures/{id}/statistics | as_of | stats, unidades, source | 07 |
| GET /fixtures/{id}/predictions | phase,as_of,model_version | probabilities, tail, freshness/version | 07 |
| GET /teams | search,league_id,season,cursor,limit | equipos | 07 |
| GET /teams/{id}/metrics | season,from,to | KPIs, series y coverage | 07 |
| GET /players/{id}/metrics | season,from,to | per90, sample size, availability | 07 |
| GET /models | target,phase | versiones/estado/metrics | 07 |
| GET /models/{id}/metrics | split,segment | métricas, intervalos y n | 07 |
| GET /data/runs | provider,state,cursor | ingestas, conteos, fallos neutrales | 07 |
| GET /data/coverage | league,season | lista capabilities con null unknown | 07 |
| GET /data/quota | provider | allocated, attempted, remaining, observed | 07 |
| POST /jobs | type,params,idempotency_key | 202 job_id, state | 07/09 |
| GET /jobs/{id} | — | status/progress/redacted error | 07/09 |
| WS /ws/fixtures/{id} | last_sequence (reconectar) | fixture_updated/prediction_updated/reset | 09 |
| GET /graphs | team_id,fixture_id,from,to | graph snapshots | 10 |
| GET /graphs/{id} | min_weight visualization | nodes, edges, metrics, coverage | 10 |
| POST /graphs/{id}/sensitivity | remove_node_id | derived metrics, scenario flag | 10 |
| GET /players/{id}/similar | graph_version,limit | similarity, graph scope | 11 |

POSTs locales require opt-in, allowlisted params, idempotency, no arbitrary path/URL or command. Validate origin for write/WS, bind backend localhost; no public exposures. 404 unknown, 409 state conflict, 429 local budget, 422 invalid input, 503 source/DB unavailable; data stale can return 200 with stale flag, nunca inventar.

## Reglas de las lecturas (Sprint 07, entrega 1)
El detalle exacto de campos está en [openapi.json](openapi.json), que se regenera con `uv run python ops/scripts/export_openapi.py`.

- **Colecciones** (`/leagues`, `/fixtures`, `/teams`): `limit` 1 a 100, 50 por defecto. Orden: ligas y equipos por nombre normalizado e id; partidos por inicio e id. Paginación por clave, sin OFFSET.
- **Cursor:** opaco y ligado a la ruta y a los filtros con que se emitió (no a `limit`). Uno mal formado o usado con otros filtros responde 422 `invalid_cursor`. No está firmado: sólo indica una posición y todo su contenido se valida.
- **Parámetros:** un parámetro no declarado responde 422. Los instantes (`from`, `to`, `as_of`) llevan zona horaria (`Z`); `from` y `to` incluyen sus extremos. En una URL, `+05:00` se escribe `%2B05:00`.
- **Filtros:** `league_id` y `team_id` son ids internos; `season` es el año inicial (`2023`); `status` es el código del proveedor (`FT`, `NS`). `search` ignora mayúsculas y tildes y busca también en nombres anteriores; en blanco no filtra. La frescura de `/teams` sale de los partidos de los equipos encontrados.
- **`as_of` y `source`:** `as_of` es la última observación de los partidos que respaldan la respuesta (null si no hay); `source` es la lista de proveedores de esos partidos. En `/fixtures/{id}`, `as_of` es el instante pedido (null si no se pidió).
- **`freshness`:** `{status, observed_at}`, calculado sobre todos los partidos filtrados, no sólo la página.

| status | Significado |
|---|---|
| `closed` | Todos terminados o anulados (FT, AET, PEN, AWD, WO, CANC, ABD): historial cerrado, su antigüedad no importa |
| `fresh` | Hay partidos abiertos y ninguno empezó hace más de 24 horas |
| `stale` | Un partido abierto empezó hace más de 24 horas, o (métricas de equipo) gold no refleja un partido terminado |
| `unknown` | No hay partidos que respalden la respuesta |

- **`observed_at` de un partido:** primera recepción de la revisión vigente.
- **Sin revisión a la fecha:** 200 con `revision: null` y `unavailable_reason: no_revision_as_of`; las identidades (liga, temporada, equipos y sus nombres vigentes) se entregan igual.
- **Cobertura:** por temporada y capacidad (`injuries`, `events`, `statistics`, `lineups`, `players`); `null` significa que nunca se registró.
- **Métricas de equipo:** sólo partidos terminados, a 90 minutos. Cada promedio es `{value, n}` sobre los partidos con el dato; con `n = 0`, `value` es null. Sin partidos, los totales son null y `matches` es 0. `coverage.fixtures` cuenta todos los partidos filtrados.
- **Seguridad:** `Host` admitido `127.0.0.1` y `localhost` (ajuste `ALLOWED_HOSTS`); CORS para los orígenes configurados y sólo GET. `X-Request-ID` se devuelve siempre; el recibido se usa sólo si tiene 8 a 64 letras, números o guiones.

## Errores
| HTTP | code | Cuándo |
|---|---|---|
| 400 | `invalid_host` | `Host` fuera de la lista |
| 404 | `not_found` | Ruta o recurso inexistente |
| 405 | `method_not_allowed` | Método no permitido |
| 422 | `validation_error` | Parámetro inválido; `details.fields` indica campo y regla, sin el valor |
| 422 | `invalid_cursor` | Cursor inválido o de otros filtros |
| 500 | `internal_error` | Fallo inesperado; el registro guarda clase y ubicación, sin mensaje |
| 503 | `database_unavailable` | Sin conexión, sin conexiones libres o consulta de más de 5 s |

El rechazo de un preflight CORS lo responde el middleware con texto plano; no usa este formato.

## Predicción (ejemplo sintético)
Ver examples.json. No retornar score 'seguro'. Distribución joint grid con tail, probabilities sum 1 con tolerancia, phase/cutoff, model_version, feature_version y availability. Si sólo baseline está disponible, razón. Si no hay datos suficientes, prediction=null con unavailable_reason; no silencioso.

## Live
WS notifica invalidaciones incluso correcciones, con sequence persistida por fixture y observed_at. UI reconecta con backoff; si gap, expire o reset, refetch REST. No almacenar todos los eventos en browser. Polling al backend si WS cae, no al proveedor. Freshness timestamp se refiere a observación, no promesa de evento instantáneo.
