# Contrato API v1 (diseño; sólo health y ready implementados en scaffold)

REST JSON, UUID/int según entidad canónica, UTC ISO 8601, schema OpenAPI generado y revisado por cambios. Los endpoints previstos se implementan en sprint correspondiente. Errores RFC-style: `{error:{code,message,request_id,details}}` sin trace ni secrets; standard FastAPI 422 se adapta S07. Version v1; breaking changes v2 y ADR. Colecciones envelope `items, next_cursor, as_of, source, freshness`, page_limit 1..100, stable sort. Filtros allowlist.

| Método/ruta bajo /api/v1 | Query o input | Salida | Sprint |
|---|---|---|---|
| GET /health | — | status/version | 00 |
| GET /ready | — | status/database; 503 temporal | 00 |
| GET /leagues | season, provider | coverage por competición | 07 |
| GET /fixtures | from,to,league_id,status,cursor,limit | calendario/score/observed_at | 07 |
| GET /fixtures/{id} | as_of opcional | detalle/revision/status | 07 |
| GET /fixtures/{id}/injuries | as_of | observaciones y availability | 07 |
| GET /fixtures/{id}/events | as_of,cursor | eventos/retract | 07/09 |
| GET /fixtures/{id}/statistics | as_of | stats, unidades, source | 07 |
| GET /fixtures/{id}/predictions | phase,as_of,model_version | probabilities, tail, freshness/version | 07 |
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

## Predicción (ejemplo sintético)
Ver examples.json. No retornar score 'seguro'. Distribución joint grid con tail, probabilities sum 1 con tolerancia, phase/cutoff, model_version, feature_version y availability. Si sólo baseline está disponible, razón. Si no hay datos suficientes, prediction=null con unavailable_reason; no silencioso.

## Live
WS notifica invalidaciones incluso correcciones, con sequence persistida por fixture y observed_at. UI reconecta con backoff; si gap, expire o reset, refetch REST. No almacenar todos los eventos en browser. Polling al backend si WS cae, no al proveedor. Freshness timestamp se refiere a observación, no promesa de evento instantáneo.
