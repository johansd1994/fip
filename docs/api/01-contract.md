# Contrato API v1 (implementados: health, ready, leagues, métricas de liga, fixtures, detalle de fixture, teams, métricas de equipo, players, predicciones, modelos, calibración, detalle de partido, métricas de jugador, datos y trabajos)

REST JSON, UUID/int según entidad canónica, UTC ISO 8601, schema OpenAPI generado y revisado por cambios. Los endpoints previstos se implementan en sprint correspondiente. Errores RFC-style: `{error:{code,message,request_id,details}}` sin trace ni secrets; standard FastAPI 422 se adapta S07. Version v1; breaking changes v2 y ADR. Colecciones envelope `items, next_cursor, as_of, source, freshness`, page_limit 1..100, stable sort. Filtros allowlist.

| Método/ruta bajo /api/v1 | Query o input | Salida | Sprint |
|---|---|---|---|
| GET /health | — | status/version | 00 |
| GET /ready | — | status/database; 503 temporal | 00 |
| GET /leagues | season, provider | coverage por competición | 07 |
| GET /leagues/{id}/metrics | season,from,to | KPIs de una competición y coverage | 08 |
| GET /fixtures | from,to,league_id,season,team_id,status,cursor,limit | calendario/score/observed_at | 07 |
| GET /fixtures/{id} | as_of opcional | detalle/revision/status | 07 |
| GET /fixtures/{id}/injuries | as_of | reportes y availability | 07 |
| GET /fixtures/{id}/events | as_of,cursor,limit | eventos y availability | 07/09 |
| GET /fixtures/{id}/statistics | as_of | stats, unidades, source | 07 |
| GET /fixtures/{id}/predictions | model_version | predicción publicada o motivo | 07 |
| GET /predictions/upcoming | league,cursor,limit | próximos 7 días con su predicción o motivo | ml/02 |
| GET /predictions/performance | — | aciertos, LogLoss y Brier de lo predicho | ml/02 |
| GET /predictions/cards/performance | — | LogLoss y Brier de las tarjetas pronosticadas | ml/03 |
| GET /teams | search,league_id,season,cursor,limit | equipos | 07 |
| GET /teams/{id}/metrics | season,from,to | KPIs, series y coverage | 07 |
| GET /teams/{id}/squad | — | plantilla actual | ADR 013 |
| GET /players | search,cursor,limit | jugadores, equipo actual, historial y partidos con estadísticas | 08 |
| GET /players/{id}/metrics | season,from,to | per90, sample size, availability | 07 |
| GET /models | cursor,limit | versiones, estado y LogLoss | 07 |
| GET /models/{id}/metrics | split,segment | métricas, intervalos y n | 07 |
| GET /models/{id}/calibration | split | tramos de probabilidad y conteos | 08 |
| GET /data/runs | provider,state,cursor,limit | ingestas, conteos, fallos neutrales | 07 |
| GET /data/coverage | league_id,season,cursor,limit | capacidades por temporada; null desconocido | 07 |
| GET /data/quota | provider | límites, intentos, restante y saldo informado | 07 |
| POST /jobs | type,idempotency_key | 202 job_id, state | 07/09 |
| GET /jobs/{id} | — | estado, intentos, instantes y código de error | 07/09 |
| GET /live | — | partidos del día, estado, predicción, worker y cuota | 09 |
| GET /fixtures/{id}/live | cursor,limit | estados en vivo y predicciones | 09 |
| WS /ws/live | last_sequence (reconectar) | changed/heartbeat/reset | 09 |
| GET /graphs | team_id,fixture_id,from,to | graph snapshots | 10 |
| GET /graphs/{id} | min_weight visualization | nodes, edges, metrics, coverage | 10 |
| POST /graphs/{id}/sensitivity | remove_node_id | derived metrics, scenario flag | 10 |
| GET /players/{id}/similar | graph_version,limit | similarity, graph scope | 11 |

POSTs locales require opt-in, allowlisted params, idempotency, no arbitrary path/URL or command. Validate origin for write/WS, bind backend localhost; no public exposures. 404 unknown, 409 state conflict, 429 local budget, 422 invalid input, 503 source/DB unavailable; data stale can return 200 with stale flag, nunca inventar.

## Reglas de las lecturas (Sprint 07, entrega 1)
El detalle exacto de campos está en [openapi.json](openapi.json), que se regenera con `uv run python ops/scripts/export_openapi.py`.

- **Colecciones** (`/leagues`, `/fixtures`, `/teams`, `/players`): `limit` 1 a 100, 50 por defecto. Orden: ligas, equipos y jugadores por nombre normalizado e id; partidos por inicio e id. Paginación por clave, sin OFFSET.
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
- **Temporadas en `/leagues`:** `last_kickoff_at` es el último inicio registrado y puede ser un partido futuro; `last_result_at` es el inicio del último partido terminado (`FT`, `AET`, `PEN`), o `null` si no hay ninguno. La web llama «En curso» a la temporada «Y» del 1 de julio de Y al 30 de junio de Y+1 (Bogotá); la API no lo decide.
- **Métricas de equipo:** sólo partidos terminados, a 90 minutos. Cada promedio es `{value, n}` sobre los partidos con el dato; con `n = 0`, `value` es null. Sin partidos, los totales son null y `matches` es 0. `coverage.fixtures` cuenta todos los partidos filtrados.
- **Seguridad:** `Host` admitido `127.0.0.1` y `localhost` (ajuste `ALLOWED_HOSTS`); CORS para los orígenes configurados, con GET y POST (la única ruta POST es `/jobs`). `X-Request-ID` se devuelve siempre; el recibido se usa sólo si tiene 8 a 64 letras, números o guiones.

## Errores
| HTTP | code | Cuándo |
|---|---|---|
| 400 | `invalid_host` | `Host` fuera de la lista |
| 403 | `jobs_disabled` | `POST /jobs` con `JOBS_ENABLED=false` |
| 403 | `origin_not_allowed` | `POST /jobs` sin `Origin` o con uno no permitido |
| 404 | `not_found` | Ruta o recurso inexistente |
| 405 | `method_not_allowed` | Método no permitido |
| 409 | `idempotency_conflict` | La clave ya se usó para otro tipo de trabajo |
| 413 | `payload_too_large` | Cuerpo de más de 1.024 bytes |
| 422 | `validation_error` | Parámetro inválido; `details.fields` indica campo y regla, sin el valor |
| 422 | `invalid_cursor` | Cursor inválido o de otros filtros |
| 500 | `internal_error` | Fallo inesperado; el registro guarda clase y ubicación, sin mensaje |
| 503 | `database_unavailable` | Sin conexión, sin conexiones libres, consulta de más de 5 s o tabla o columna ausente (base sin migrar) |

El rechazo de un preflight CORS lo responde el middleware con texto plano; no usa este formato.

## Indicadores de competición (Sprint 08, entrega 1)
`GET /leagues/{id}/metrics` (`season`, `from`, `to`) responde `{league, metric_version, kpis, coverage}` más `as_of`, `source` y `freshness`, con las mismas reglas que las métricas de equipo: 404 si la competición no existe; 422 con un parámetro no declarado o `from` posterior a `to`.

- Sólo partidos terminados, a 90 minutos, con sus dos filas en `gold.team_match_metrics`; cada partido cuenta una vez.
- `kpis`: `matches`; `home_wins`, `draws`, `away_wins` y `goals` (null sin partidos, nunca 0); `goals_avg`, `home_goals_avg`, `away_goals_avg`, `shots_avg` y `xg_avg` como `{value, n}`.
- **Tiros y xG** son el total del partido (ambos equipos) y sólo cuentan si los dos tienen el dato.
- `coverage`: `fixtures` (todos los filtrados), `with_metrics`, `with_shots` y `with_xg`.
- `stale`: además de la regla común, un partido terminado sin sus dos filas de la revisión vigente.

## Búsqueda de jugadores (Sprint 08, entrega 3)
`GET /players` (`search`, `cursor`, `limit`) responde `{items, next_cursor}` más `as_of`, `source` y `freshness`, con las reglas comunes de las colecciones. Sólo lectura, sin migración.

| Campo de cada elemento | Contenido |
|---|---|
| `id`, `name` | Id interno y nombre vigente |
| `current_team` | `{id, name, last_sheet_at}` o null. Ver [Equipo actual y plantilla](#equipo-actual-y-plantilla-adr-013) |
| `previous_teams` | `{id, name, seasons}` de los demás equipos con los que figura en planillas, estadísticas o reportes de lesiones guardados; primero la temporada más reciente. No es una trayectoria completa |
| `statistics_matches` | Partidos con estadísticas suyas guardadas, con cualquier filtro. Con 0, `/players/{id}/metrics` no tiene cifras |

- **Búsqueda:** igual que en `/teams`: se compara con `silver.player_names.normalized_name` (también nombres anteriores), que se escribe con la misma función que normaliza la consulta. No importan mayúsculas, tildes ni espacios repetidos; `%` y `_` son caracteres normales. Las letras que Unicode no descompone (`ø`, `ł`) hay que escribirlas tal cual.
- **Homónimos:** el nombre no identifica; se distinguen por `id`, `current_team`, `previous_teams` y `statistics_matches`.
- **Frescura:** sale de los partidos en los que figuran todos los jugadores encontrados, no sólo los de la página devuelta.
- No hay filtros por equipo ni por «con estadísticas»: la pantalla no los necesita.

## Equipo actual y plantilla (ADR 013)
La regla está en [el diseño de importación](../data/07-season-import.md#equipo-actual-de-un-jugador). Este cambio sustituye `teams` sin compatibilidad hacia atrás: el único cliente es la web. `GET /players/{id}/metrics` añade también `current_team` y `previous_teams`, que no dependen de sus filtros.

- **Temporada en curso:** la «Y» va del 1 de julio de Y al 30 de junio de Y+1, en Bogotá; es la misma definición que usa la web. No se configura: sale del reloj. Desde el 1 de julio, y hasta que haya planillas de la nueva, nadie tiene equipo actual y las plantillas salen vacías.
- **`current_team`:** equipo de la planilla (titular o suplente) del partido de inicio más reciente de la temporada. Con el mismo inicio, gana el partido de id mayor. Sólo se leen las planillas y estadísticas del proveedor preferido de cada partido. Un reporte de lesión no lo define.

`GET /teams/{id}/squad` responde `{team, season, items}` más `as_of`, `source` y `freshness`; 404 si el equipo no existe. Sin paginar: está acotada por las planillas de un equipo en una temporada (41 jugadores como máximo en la copia medida). Orden: portero, defensa, centrocampista, delantero, sin posición; dentro de cada una, nombre e id.

| Campo de cada jugador | Contenido |
|---|---|
| `player` | `{id, name}` |
| `position` | `goalkeeper`, `defender`, `midfielder`, `forward` o null: de la última planilla del equipo en la temporada que la indique («suplente» no es una posición) |
| `shirt_number` | De la última planilla que lo indique, o null |
| `last_sheet_at` | Inicio del partido de su última planilla |
| `statistics_matches` | Partidos de la temporada con este equipo y estadísticas suyas |
| `minutes` | Suma de los minutos conocidos en esos partidos, o null. Puede juntar fuentes, que no siempre coinciden |

`as_of` y `freshness` salen de los partidos del equipo en la temporada; `source` añade los proveedores de las planillas.

## Predicciones y modelos (Sprint 07, entrega 2)
**Son una evaluación retrospectiva, no pronósticos en vivo.** Son las probabilidades que la evaluación walk-forward calculó para 2023/24 (`validation`) y 2024/25 (`test`) con lo disponible en `cutoff_at`, publicadas después con `models publish`. Aquí no hay predicciones de partidos futuros. Ninguna petición entrena, calcula un modelo ni carga las librerías de ML. Ejemplos sintéticos en [openapi.json](openapi.json). Los partidos sin jugar tienen su propia sección, [Próximos partidos](#próximos-partidos-ml02).

`GET /fixtures/{id}/predictions` responde `{fixture_id, prediction, unavailable_reason}`. Sin `model_version` sirve la versión campeona. No admite `as_of` ni `phase`.

| Campo de `prediction` | Contenido |
|---|---|
| `model_version`, `family`, `is_champion`, `phase`, `feature_version` | Versión registrada a la que pertenece |
| `cutoff_at`, `kickoff_at`, `evaluation_split` | Corte, inicio conocido al evaluar y tramo |
| `probabilities` | `home`, `draw`, `away` a 90 minutos, **sin calibrar**; suman 1 |
| `expected_goals` | M0, M2 y M3; en M1, M4, M5 y M6 es null y `expected_goals_unavailable_reason` dice `model_does_not_estimate_goals` |
| `joint_distribution` | Sólo M2 y M3: `matrix[local][visitante]`, `tail` (masa fuera de la matriz), `rho` y el modelo al que pertenece. Si es null, `joint_distribution_unavailable_reason`: `model_does_not_estimate_goals` o `model_without_score_matrix` (M0) |
| `warnings` | Avisos de la evaluación, por ejemplo `imputed_features` o `missing_features` |
| `provenance` | `block`, `evaluation_sha256`, `params_sha256` y `from_registered_artifact` |
| `published_at` | Cuándo se publicó |

`from_registered_artifact` es `false` en 2024/25: cada mes se reajustó con los hiperparámetros congelados de la versión, y esos parámetros no están en su artefacto registrado. En 2023/24 es `true`: los parámetros son byte a byte los del artefacto.

| `unavailable_reason` (200, `prediction: null`) | Cuándo |
|---|---|
| `competition_not_modelled` | Copas y competiciones fuera de la cohorte |
| `no_champion` | Sin `model_version` y sin campeón |
| `outside_published_period` | El partido empieza antes o después de todo lo publicado de esa versión (por ejemplo 2022/23) |
| `not_published` | La versión no tiene predicciones publicadas, o no la de este partido aunque su fecha está dentro de lo publicado |

404: partido o `model_version` desconocidos.

- `GET /models`: colección ordenada por id (`limit`, `cursor`), con `state`, `chosen_by_rule` y `log_loss` sobre todas las ligas por split. `as_of` es el último registro; `source`, el proveedor de los datos de entrenamiento.
- `GET /models/{id}/metrics`: `{model, metrics}` sin paginar; filtros `split` y `segment` (`all`, `new_teams` o id de liga del proveedor). Con `n = 0`, `value`, `low` y `high` son null. 404 si la versión no existe.

## Próximos partidos (ml/02)
Diseño: [predicción de próximos partidos](../ml/02-upcoming-predictions.md). Sólo lectura, con la migración 0016. La API **no calcula**: sirve lo que guardó `models cli upcoming --write`.

**Predicción que cuenta:** por versión, la última publicada antes del inicio vigente y calculada para ese mismo inicio. Se sirven el campeón previo al partido y el M3 de su misma evaluación. Si cambia el campeón, los partidos quedan sin predicción hasta el siguiente cálculo y el rendimiento se cuenta desde cero.

### `GET /predictions/upcoming`
`league` (id interno de la competición), `cursor`, `limit`. Colección con las reglas comunes, ordenada por inicio e id: partidos `NS` con inicio posterior a ahora y no más de 7 días después, **copas incluidas**. Un partido empezado, aplazado o anulado no aparece.

Cada elemento: `id` (del partido), `kickoff_at`, `league`, `season`, `home`, `away`, `prediction` y `unavailable_reason`.

| `unavailable_reason` | Cuándo |
|---|---|
| `competition_not_modelled` | Copas |
| `not_computed` | Nada guardado de la versión campeona (también las fases que no son regulares) |
| `kickoff_changed` | Se predijo para otro inicio: hay que volver a calcular |

| Campo de `prediction` | Contenido |
|---|---|
| `computed_at`, `published_at` | Instante del cálculo y de guardado |
| `trained_through` | Inicio del último resultado de la liga usado |
| `champion` | `model_version`, `family`, `probabilities` |
| `goals_model` | M3: `model_version`, `family`, `probabilities`, `expected_goals`, `likeliest_scores` (tres), `over_2_5`. null si no hay fila de M3; marcadores y `over_2_5` null sin matriz (M3 reemplazado por M0) |
| `clear_favourite` | Las dos probabilidades más altas del campeón difieren 0,10 o más |
| `models_agree` | El «equipo más probable» de un modelo es el de mayor probabilidad entre local y visitante; el empate no es un equipo. Es false sólo si cada modelo favorece a un equipo distinto; si uno no separa a ninguno, true. null sin M3 |
| `warnings` | Códigos: `stale_results` (la liga tiene un partido de fase regular con inicio anterior en más de un día al cálculo y sin resultado; aplazados y anulados no cuentan), `low_history` (un equipo con menos de 20 partidos guardados), `rho_clipped`, `fallback_m0` |

`freshness` sale de todos los partidos de la ventana y el filtro.

### `GET /predictions/performance`
Sin parámetros. Sobre los partidos `FT`, `AET` o `PEN` con marcador a 90 minutos que tienen predicción que cuenta del campeón y de M3, para medir a ambos sobre la misma muestra.

| Campo | Contenido |
|---|---|
| `matches`, `enough_sample` | `enough_sample` es false con menos de 100 |
| `champion`, `goals_model` | `model_version`, `family`, `hits`, `log_loss`, `brier`; null si no hay campeón (o M3) |
| `league_frequencies` | Los mismos tres valores para M0 |

`hits` cuenta los aciertos del resultado más probable (local, empate o visitante; en un empate de probabilidades, en ese orden). Las frecuencias de liga son el M0 del mismo ajuste, con su `strength` registrado, y **se guardan con cada predicción**: una corrección posterior de resultados impediría reconstruirlas. Sin partidos, `matches` es 0, los tres valores son null (nunca 0) y la frescura es `unknown`.

### `upcoming` en `GET /fixtures/{id}/predictions`
Campo opcional añadido, con la forma de `prediction` de arriba; si no aplica, la clave no aparece y la respuesta es la de antes. Sólo cuando `prediction` es null, sin `model_version`, en una liga y con predicción que cuenta; incluye partidos ya empezados o terminados. `prediction` y `unavailable_reason` no cambian.

## Tarjetas (ml/03)
Sólo lectura, con la migración 0018. La API **no calcula**: sirve lo que guardó `cards.cli upcoming --write`. Cuenta la última fila publicada para el inicio vigente; un partido reprogramado queda sin pronóstico.

### `cards`
En cada elemento de `GET /predictions/upcoming` (null sin cálculo y en copas) y en `GET /fixtures/{id}/predictions` (la clave no aparece sin cálculo, con `model_version` o en un partido con predicción evaluada).

| Campo | Contenido |
|---|---|
| `model_version`, `computed_at`, `published_at` | `c1` e instantes de cálculo y guardado |
| `home`, `away` | `expected_yellows`, `league_mean` (promedio de la liga en esa localía), `sheet_date` (partido de cuya planilla salen los titulares probables; null sin planilla) y `players_at_risk` (hasta tres: `player`, `probability` si es titular) |
| `expected_total`, `five_or_more` | Suma de ambos equipos y probabilidad de 5 amarillas o más (suma de dos Poisson) |
| `league_red_rate` | Frecuencia de la liga; no es un pronóstico |
| `warnings` | `stale_sheets`, `no_sheet`, `low_history`, `ligue1_inconclusive` |

### `GET /predictions/cards/performance`
Sin parámetros. Partidos terminados con pronóstico guardado para su inicio.

| Campo | Contenido |
|---|---|
| `model_version`, `matches`, `enough_sample` | `matches`: con al menos un equipo de tarjetas conocidas; `enough_sample` es false con menos de 100 |
| `team_yellows` | `n` (equipos-partido), `excluded_unknown`, `log_loss`, `league_mean_log_loss` |
| `starters` | Titulares previstos que fueron titulares: `n`, `excluded_unknown`, `brier`, `league_share_brier` |

Sin datos, las métricas son null (nunca 0) y la frescura es `unknown`.

## Calibración (Sprint 08, entrega 4)
`GET /models/{id}/calibration?split=validation|test` (`split` obligatorio). Sólo lectura, sin migración: agrega las predicciones ya publicadas contra el resultado a 90 minutos de la revisión vigente. No calcula ningún modelo ni carga librerías de ML.

Responde `{model_version, family, split, availability, calibrated, predictions, outcomes}` más `as_of`, `source` y `freshness`, que salen de los partidos con predicción publicada.

| Campo | Contenido |
|---|---|
| `availability` | `available`; `not_published` (la versión no tiene predicciones en ese split); `no_results` (las tiene, sin ningún resultado a 90 minutos). En los dos últimos, `outcomes` es null: nunca ceros |
| `calibrated` | Siempre false: las probabilidades publicadas no están calibradas |
| `predictions` | `published` es la suma de `scored`, `awarded` (AWD, WO: no se jugaron 90 minutos), `not_finished`, `without_result` y `superseded` (cortes anteriores del mismo partido: cuenta el último) |
| `outcomes` | `home`, `draw` y `away`, cada uno con 10 tramos |
| Tramo | `lower`, `upper`, `n`, `mean_predicted`, `observed_frequency`; con `n = 0`, los dos últimos son null |

- **Tramos:** la misma función que el informe de evaluación. Cada tramo incluye su borde inferior y no el superior, salvo el último, que incluye el 1.
- **Sin ECE, por liga ni por periodo:** el proyecto no define ECE, y sus tablas de calibración son por resultado sobre todas las ligas.
- 404 si la versión no existe; 422 sin `split`, con otro valor o con un parámetro no declarado.

## Detalle, jugadores y datos (Sprint 07, entrega 3)
**Detalle de partido** (`injuries`, `events`, `statistics`): `{fixture_id, availability, items}` más `as_of`, `source` y `freshness`.

| `availability` | `items` | Significado |
|---|---|---|
| `not_collected` | null | Nunca se guardó (o no hasta `as_of`): no dice nada del partido |
| `empty` | [] | Se guardó y no trae nada de este partido |
| `available` | filas | Con datos |

- Se sirve la última foto guardada; con `as_of`, la última guardada hasta entonces. `as_of` de la respuesta es el pedido y `freshness.observed_at` el de la foto. El estado (`closed`, `fresh`, `stale`) sale del partido.
- **Lesiones:** se recopilan por temporada; `empty` significa que el reporte de la temporada no incluye el partido, no que no hubiera lesionados. Sólo equipo, jugador, `report_kind` y `reason`; primero el local.
- **Eventos:** en el orden del proveedor, con `limit` 1 a 100 y cursor. Sin comentarios libres. Un evento retirado desaparece de la foto siguiente; un cursor de la anterior responde 422 `invalid_cursor`.
- **Estadísticas:** una fila por equipo y código, con `unit`; `value` puede ser null. Una respuesta vacía del proveedor se descarta al transformar y figura como `not_collected`.

**`/players/{id}/metrics`** (`season`, `from`, `to`; sin `as_of`): `matches`, `minutes {total, n}`, `statistics` y `coverage.fixtures_collected`. Por código: `total` (sólo en conteos e indicadores sí/no; null en el resto), `average {value, n}` sobre los valores conocidos y, sólo para conteos, `per90 {value, n, minutes}` con los partidos con dato y minutos mayores que cero; sin ellos, `value` null. El proveedor omite muchos valores (a menudo en lugar de cero), así que con `n` bajo las cifras no representan todos los partidos. `availability`: `not_collected` si ningún partido del filtro tiene estadísticas de jugadores, `empty` si las hay y el jugador no figura. 404 si el jugador no existe.

**Datos:**
- `/data/runs`: de la más reciente a la más antigua; `state` es `running`, `succeeded`, `stopped` o `failed`. Conteos y `error_code` como nombre de clase; cualquier otro texto se sustituye por `unrecognized_error`.
- `/data/coverage`: una fila por temporada, ordenada por id interno de temporada.
- `/data/quota`: sólo del registro persistente, nunca consulta al proveedor. `utc_day` y `attempted_utc_day` describen el día UTC en curso; el presupuesto (`daily_limit`, `remaining_last_24h`) se aplica sobre 24 horas móviles ([ADR 010](../adr/010-rolling-quota-window.md)). `observed` es el último saldo que informó el proveedor y puede ser antiguo. Sólo `api_football`.

## Trabajos (Sprint 07, entrega 4)
La API sólo encola y consulta; los ejecuta el worker `uv run python -m src.pipelines.jobs.cli work`.

`POST /api/v1/jobs` con cuerpo JSON `{"type": ..., "idempotency_key": ...}` responde 202 `{job_id, state}`.

| `type` | Qué ejecuta |
|---|---|
| `refresh_metrics` | `gold.team_match_metrics` desde silver, todas las temporadas (igual que `transformation.cli metrics`) |
| `build_features` | `gold.match_features` de las temporadas abiertas, con el mismo esquema y reglas que `features.cli build`; 2024/25 sigue sellada |

- Ninguno consulta al proveedor ni gasta cuota.
- **Sin parámetros:** cualquier campo adicional, `params` incluido, responde 422.
- **`idempotency_key`:** 8 a 100 caracteres entre letras sin tilde, números y `. _ : -`. La misma clave devuelve el mismo trabajo, con su estado actual, también si las peticiones llegan a la vez; con otro `type`, 409. Las claves no caducan.
- **Apagado por defecto:** con `JOBS_ENABLED=false`, `POST` responde 403. `GET` sigue disponible: sólo lee.
- **`Origin`:** `POST` exige uno de los orígenes de `CORS_ORIGINS` o el de la propia API (mismo esquema y `Host`), que es el que envía Swagger en `/docs`. Se comprueba además de CORS y de la lista de `Host`. Un cliente que no sea un navegador debe enviarlo.

`GET /api/v1/jobs/{job_id}` devuelve `job_id`, `type`, `state`, `attempts`, `max_attempts` (3), `created_at`, `updated_at`, `started_at` (del último intento), `finished_at` y `error_code` (sólo el nombre de la clase del último fallo). No hay porcentaje de avance. 404 si no existe; un id que no sea UUID, 422.

| `state` | Significado |
|---|---|
| `queued` | Pendiente, también entre un intento fallido y el siguiente (con `error_code`) |
| `running` | Un worker lo tiene |
| `succeeded` | Terminado |
| `failed` | Tres intentos fallidos o abandonados (`LeaseExpired`) |

## En vivo (S09)
Sólo lectura: la API **no consulta al proveedor ni calcula modelos**, sirve lo que guardó el [worker](../operations/02-runbook.md#seguimiento-en-vivo-s09). Los campos exactos están en [openapi.json](openapi.json). Es actualización cada varios minutos: los instantes son de observación, no del hecho. Lo desconocido es null, nunca 0.

### `GET /live`
- **Día:** el de America/Bogota, para las siete competiciones. Incluye además un partido iniciado hasta 3,5 horas antes de la medianoche si sigue sin terminar.
- **Campos:** `date`, `generated_at`, `synthetic`, `stale`, `last_sequence`, `worker` (null si nunca se ejecutó), `quota` en vivo (`used`, `limit`, `remaining`, `blocked_until`), `items`, `as_of` y `source`.
- **Cada partido:** `status` (el más reciente, del calendario o en vivo), `phase`, `stale`, `result` (confirmado a los 90 minutos), `live`, `prediction` o `unavailable_reason`, y `pre_match` (misma forma que en [próximos partidos](#próximos-partidos-ml02)).

| `phase` | Cuándo |
|---|---|
| `scheduled` | Sin observar y dentro de las 3,5 horas desde el inicio |
| `in_play` | En la última respuesta en vivo |
| `interrupted` | `SUSP` o `INT` |
| `unconfirmed` | Dejó de aparecer en vivo, o nunca se vio pasadas 3,5 horas; falta el cierre |
| `finished` | `FT`, `AET` o `PEN`, visto en vivo o confirmado por el calendario |
| `not_played` | `PST`, `CANC`, `ABD`, `AWD` o `WO` |

- **`stale`:** más del doble del intervalo vigente (5 minutos si no hay) sin observación, o worker detenido o sin latido en 2 minutos; no aplica a terminados ni a no jugados. El `stale` general es true si el worker no está vivo o algún partido está atrasado.
- **`unavailable_reason`:** `not_observed`, `not_computed` (el estado aún no tiene predicción) o el motivo guardado ([T3b](../ml/04-in-play.md#estado-de-t3b)).
- **Repetición sintética:** una base con algún partido de `synthetic_replay` responde `synthetic: true`, sólo con esos partidos. «Ahora» es entonces el latido del worker (tiempo simulado); por eso un proceso de repetición muerto sin detenerse no se detecta. `computed_at` y `published_at` siguen siendo del reloj real.

### `GET /fixtures/{id}/live`
Colección con `fixture_id` y `synthetic`, por `revision_no` (orden de guardado), `limit` 1 a 100 y cursor. Cada estado trae `observed_at` (primera vez que se vio), `corrected` (ese estado quitó un gol), `minute_regressed` y su predicción o motivo. 404 si el partido no existe; sin seguimiento, `items` vacío.

**Sin eventos:** las respuestas en vivo sólo se guardan sin procesar (bronze) y la API no las interpreta. Goles y expulsiones se deducen de los cambios entre estados.

### `WS /ws/live?last_sequence=`
Un canal para todos los partidos. `last_sequence` es el de `GET /live`.

| Mensaje | Campos | Significado |
|---|---|---|
| `changed` | `sequence`, `fixture_id`, `change_type` (`state` o `prediction`) | Volver a leer por REST |
| `heartbeat` | `last_sequence` (null antes de la primera lectura), `database_available` | Cada 15 s |
| `reset` | `last_sequence` | Leer todo de nuevo: sin posición, posterior a la base, más de 200 cambios de atraso o falta un número |

- La base se lee cada 2 segundos, una vez para todos y sólo con alguien conectado. Con la base caída el canal sigue abierto y se recupera.
- Se rechaza antes de aceptar (403) un `Host` fuera de `ALLOWED_HOSTS` o un `Origin` ausente o fuera de `CORS_ORIGINS`.
- Como máximo 20 conexiones (la siguiente se cierra con 1013). Lo recibido se ignora; más de 1.024 caracteres cierra con 1009.
- **No se anuncian** un partido que desaparece de la respuesta, el paso a `stale`, el estado del worker, la cuota ni el calendario: el cliente debe releer `GET /live` periódicamente (cada 30 segundos) además de reaccionar a los avisos.
