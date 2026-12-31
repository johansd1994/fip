# Modelo lógico PostgreSQL (objetivo S02, evoluciona)

PK internas surrogate BIGINT identity o UUID; timestamps TIMESTAMPTZ UTC; dinero/cuotas excluidos. Todas las entidades con identificación por proveedor mediante mapping separado. Event IDs naturales si proveedor los garantiza; API-Football puede carecer de ID de evento, conservar payload revisionado y reconciliar por fingerprint/candidate matching, nunca inventar identificador estable por minuto. Team season no equivale a team global. Season puede ser año inicial o competición puntual.

```mermaid
erDiagram
  LEAGUE ||--o{ SEASON : has
  SEASON ||--o{ FIXTURE : schedules
  TEAM ||--o{ FIXTURE : home
  TEAM ||--o{ FIXTURE : away
  TEAM ||--o{ ROSTER : has
  PLAYER ||--o{ ROSTER : joins
  FIXTURE ||--o{ FIXTURE_REVISION : has
  FIXTURE ||--o{ EVENT : records
  FIXTURE ||--o{ LINEUP : includes
  PLAYER ||--o{ LINEUP : plays
  PLAYER ||--o{ INJURY_OBSERVATION : reported
  FIXTURE ||--o{ FEATURE_SNAPSHOT : input
  FEATURE_SNAPSHOT ||--o{ PREDICTION : feeds
  MODEL_VERSION ||--o{ PREDICTION : produces
  GRAPH_SNAPSHOT ||--o{ GRAPH_NODE : contains
  GRAPH_SNAPSHOT ||--o{ GRAPH_EDGE : contains
```

## Diccionario inicial (tabla, grano, columnas clave)

| Schema.table | Grano / PK o natural unique | Campos y notas |
|---|---|---|
| metadata.ingestion_runs | run_id UUID | provider, command, state, started_at, finished_at, request_count (temporadas consultadas, sin reintentos HTTP), stored_count, error_code (nombre de clase, sin texto del proveedor). Implementada en 0003 |
| metadata.quota_ledger | request_id UUID | provider, account_alias, endpoint, attempted_at, completed_at, outcome, http_status, daily_remaining, minute_remaining, blocked_until, purpose live/general (por defecto general); reserva atómica antes de request; ventanas móviles sin day key (ADR 010) y un cupo por propósito (ADR 012). Implementada en 0002; purpose en 0014 |
| metadata.coverage | provider + season_id + capability + observed_at | fixtures_covered, fixtures_total. Implementada en 0005 |
| metadata.data_quality_results | run_id + rule_id | severity, checked, failed, passed. Implementada en 0004 |
| metadata.payload_transforms | payload_id + parser_version | run_id, processed_at; checkpoint. Implementada en 0004 |
| metadata.jobs | job_id UUID; unique idempotency_key | job_type refresh_metrics/build_features, state queued/running/succeeded/failed, attempts 0 a 3, lease_token y lease_until (sólo en running), error_code (nombre de clase), created_at, updated_at, started_at, finished_at; sin parámetros. Índice parcial de pendientes. El downgrade se niega si quedan pendientes. Implementada en 0013 |
| metadata.live_changes | sequence identity creciente | fixture_id (FK), change_type state/prediction, created_at. Se escribe bajo el candado del único worker en vivo, así que el orden de la secuencia es el de confirmación. Implementada en 0014 |
| metadata.live_worker | una sola fila | heartbeat_at, state active/paused/no_quota/stopped, interval_seconds, next_poll_at, error_code (nombre de clase, sin texto del proveedor). Implementada en 0014 |
| metadata.mapping_reviews | review_id; unique entity_type + first_id + second_id | normalized_name, payload_id, created_at, decision, reviewed_at. Implementada en 0004 |
| metadata.entity_links | unique provider + entity_type + external_id | entity_id (sin FK: apunta a la tabla de entity_type), method, evidence JSONB (sólo conteos e IDs), created_at. Un vínculo por cada ID de proveedor emparejado con una entidad existente. Implementada en 0015; el downgrade se niega si tiene filas. Open Matchday no trae IDs de equipo: su external_id de equipo es `liga:nombre` (ID de liga de API-Football). Métodos de jugador: initial_surname, full_name y manual_unlink (vínculo deshecho, con el jugador anterior en la evidencia). Además, 0015 agrega name_rank (prioridad del proveedor que dijo el nombre, 0 la mayor) a silver.team_names y silver.player_names: el nombre visible sale de la mayor prioridad. name_rank -1 marca el nombre completo que sustituye en pantalla a uno con inicial |
| metadata.source_discrepancies | unique fixture_id + provider + payload_id + field | field status/score_90/kickoff_at, stored_value y incoming_value (texto, nulo si se desconoce), created_at. Observaciones que la prioridad no dejó escribir. Implementada en 0015; el downgrade se niega si tiene filas |
| bronze.raw_payloads | payload_id | run_id, provider, endpoint, canonical_params, observed_at, source (api/local_import), sha256 del JSON canónico, results, payload JSONB; guarda cada cambio de contenido, aunque vuelva a uno anterior; sin cabeceras. Implementada en 0003, historia completa en 0006 |
| bronze.raw_observations | provider + endpoint + canonical_params + observed_at + sha256 | run_id. Sólo se agrega; incluye las repeticiones que no guardan payload. Implementada en 0007 |
| bronze.quarantine | quarantine_id | payload_id, row_index nullable, rule_id, reason (sin valores), parser_version, created_at, resolved_at. Implementada en 0004 |
| silver.countries | country_id | name, code nullable |
| silver.leagues | league_id | name, normalized_name, country texto nullable. Implementada en 0004 |
| silver.seasons | season_id; unique league_id + label | Implementada en 0004, sin fechas |
| silver.teams | team_id | name vigente. Implementada en 0004 |
| silver.team_names | team_id + name | normalized_name, latest_kickoff_at, latest_observed_at. Implementada en 0004 |
| silver.players | player_id | name vigente. Implementada en 0005 |
| silver.player_names | player_id + name | normalized_name, latest_kickoff_at, latest_observed_at. Implementada en 0005 |
| silver.snapshots | snapshot_id; unique payload_id + parser_version | kind, season_id o fixture_id, observed_at, available_at, content_sha256, content_snapshot_id. Implementada en 0005 |
| silver.venues | venue_id | name, normalized_name, city nullable. Implementada en 0004 |
| silver.coaches | coach_id | name |
| silver.rosters | roster_id | player_id, team_id, valid_from/to, available_at, source |
| silver.{league,team,venue,fixture,player}_external_ids | unique(provider, external_id) | FK a la entidad. Implementadas en 0004 y 0005 |
| silver.fixtures | fixture_id | season_id, home_team_id, away_team_id. Revisión vigente en la vista `silver.current_fixture_revisions`. Implementada en 0004 |
| silver.fixture_revisions | fixture_id + revision_no | kickoff_at, status, round, stage, venue_id nullable, ft/et/pen por separado (et sin los goles de los 90 minutos), observed_at, available_at, payload_id. Implementada en 0004 |
| silver.fixture_observations | fixture_id + payload_id | observed_at, revision_no. Implementada en 0004 |
| silver.live_states | state_id identity; unique fixture_id + revision_no; sólo se agrega (triggers; TRUNCATE sólo si está vacía) | observed_at, payload_id (FK a bronze), status (código del periodo), elapsed y extra nullable, home/away_goals, home/away_red_cards (nulo si se desconoce), minute_regressed, score_corrected. Fila nueva sólo cuando cambia algo distinto de la hora de observación. Implementada en 0014 |
| silver.live_observations | fixture_id + observed_at | revision_no (FK a live_states). Una por partido y consulta, aunque nada cambie: base de la frescura. El estado vigente es el de la observación más reciente (vista `silver.current_live_states`); una respuesta atrasada se guarda sin reemplazarlo. Implementada en 0014 |
| silver.fixture_events | snapshot_id + row_no | fixture_id, team_id, player_id nullable, related_player_id nullable y related_role (assist/player_in), event_type, detail, comments, elapsed, extra. Sin ID de evento del proveedor. Vista current_fixture_events. Implementada en 0005; coordenadas y StatsBomb en S10 |
| silver.fixture_lineups | snapshot_id + row_no | fixture_id, team_id, player_id, is_starter, position, shirt_number, grid, formation. Vista current_fixture_lineups. Implementada en 0005 |
| silver.fixture_statistics | snapshot_id + row_no | fixture_id, team_id, stat_code, value numeric nullable, unit. Vista current_fixture_statistics. Implementada en 0005 |
| silver.player_statistics | snapshot_id + row_no | fixture_id, team_id, player_id, stat_code, value nullable, unit. Vista current_player_statistics. Implementada en 0005 |
| silver.preferred_fixture_detail, preferred_fixture_lineups, preferred_player_statistics (vistas) | fixture_id | Planillas y estadísticas de jugadores de un solo proveedor por partido: api_football, luego eleven_footy, luego open_matchday, pero primero quien tenga estadísticas de jugadores: una planilla sola no las oculta. Las pantallas y los totales leen estas vistas. Open Matchday sólo lista a quienes jugaron y sólo se guarda en partidos sin planilla ni estadísticas de una fuente mayor. Las estadísticas importadas usan los códigos de API-Football, más `goals.own`; sólo quienes jugaron tienen filas y un dato desconocido no tiene fila (también los conteos de un equipo sin ningún tiro ni falta, las paradas en 0 si el rival tuvo tiros a puerta sin gol y los encajados en 0 si el rival marcó). En 2022/23 a 2024/25, 11footy sólo añade su ID a partidos ya guardados (`fixture_external_ids` y `entity_links`, método `season_and_teams`) y planillas donde no hay estadísticas de API-Football. Las consultas de jugadores y plantillas aplican la misma preferencia a partir de las filas del jugador, sin recorrer estas vistas. Los goles que no cuadran con el marcador se conservan y se cuentan en el informe. Implementadas en 0017, con índices por player_id y fixture_id; el downgrade se niega si hay detalle importado |
| silver.injury_observations | snapshot_id + row_no | fixture_id, team_id, player_id, report_kind, reason, reported_at siempre nulo; no inferir que un jugador está sano. Vista current_injury_observations. Implementada en 0005 |
| silver.transfers | transfer_obs_id | player, origin, destination, transfer_date nullable, available_at |
| silver.standings | season + team + observed_at + provider | points, rank, played, goals |
| gold.team_match_metrics | fixture_id + team_id + metric_version | is_home, goals_for, goals_against y points a 90 minutos; shots y xg nullable con xg_provider; revision_no, computed_at. Implementada en 0008 |
| gold.team_ratings | team + rating_as_of + version | elo, sample_size, available_at. Aplazada: el Elo queda en cada fila de features |
| gold.match_features | fixture_id + feature_version + snapshot_no | cutoff, input_hash (SHA-256), values JSONB (nulos sin imputar), computed_at; sin etiquetas. Sólo se agrega cuando cambian cutoff, hash o valores; vigente en la vista `gold.current_match_features`. Implementada en 0009 |
| ml.model_versions | version_id texto (`modelo-hash`); unique family + evaluation_sha256; un champion por target + phase | family, target, phase pre_match/in_play (in_play desde 0014), state candidate/champion/retired, hyperparameters y fallback_hyperparameters JSONB, chosen_by_rule, feature_version, hashes de esquema, dataset, código, evaluación y artefacto, artifact_path relativo, code_revision, mlflow_run_id nullable, created_at. Implementada en 0010 |
| ml.model_metrics | version_id + split + segment + metric | value (null si n = 0), n, low, high. Implementada en 0010 |
| ml.model_promotions | promotion_id identity; sólo se agrega (trigger) | target, phase, previous_version_id nullable, version_id, kind promotion/rollback, reason no vacío, against_rule, promoted_at. Implementada en 0010 |
| ml.season_openings | opening_id identity; sólo se agrega (trigger) | season, reason no vacío, repeat_reason nullable, code_revision, setup_sha256, champion_version_id (FK), opened_at. Se confirma antes de leer la temporada. Implementada en 0011 |
| ml.season_opening_results | opening_id (PK y FK); sólo se agrega (trigger) | content_sha256 de la corrida terminada, completed_at. Implementada en 0011 |
| ml.predictions | prediction_id identity; única por fixture_id + version_id + cutoff_at; sólo se agrega (triggers; TRUNCATE sólo si está vacía) | fixture_id y version_id (FK), cutoff_at < kickoff_at, p_home/p_draw/p_away en [0,1] que suman 1 (sin calibrar), expected_home/away nullable ≥ 0, rho + score_matrix JSONB + tail (los tres o ninguno), warnings, block, params_sha256, from_registered_artifact, evaluation_sha256, published_at. Implementada en 0012 |
| ml.upcoming_predictions | prediction_id identity; única por fixture_id + version_id + computed_at; sólo se agrega (triggers; TRUNCATE sólo si está vacía) | fixture_id y version_id (FK); computed_at (reloj de la base, corte del cálculo) y kickoff_at; published_at lo pone un trigger; computed_at y published_at < kickoff_at; p_* y base_* (frecuencias de la liga, M0) en [0,1] que suman 1; expected_home/away, rho + score_matrix + tail como en ml.predictions; trained_through y trained_matches (de la liga), inputs_sha256 (resultados y equipos usados), code_revision, warnings (códigos). Cuenta, por versión, la última fila calculada para el inicio vigente. El downgrade se niega si tiene filas. Implementada en 0016 |
| ml.upcoming_cards | card_id identity; única por fixture_id + forecast_version + computed_at; sólo se agrega (triggers; TRUNCATE sólo si está vacía) | fixture_id (FK); forecast_version (`c1`), computed_at y kickoff_at; published_at por trigger, con computed_at y published_at < kickoff_at; por lado (home_/away_): expected y mean en [0,100], sheet_fixture_id (FK) y sheet_at de la planilla de los titulares probables (ambos o ninguno), starters JSONB (hasta 11 objetos player_id, probability y baseline en [0,1], sin repetidos; vacío sin planilla); red_rate, trained_matches (equipos-partido de la liga con tarjetas), trained_through, inputs_sha256, code_revision, warnings. Cuenta la última fila del inicio vigente. El downgrade se niega si tiene filas. Implementada en 0018 |
| ml.live_predictions | prediction_id identity; única por state_id + version_id; sólo se agrega (triggers; TRUNCATE sólo si está vacía) | state_id y version_id (FK), p_home/p_draw/p_away en [0,1] que suman 1, o unavailable_reason (código): exactamente una de las dos cosas; created_at. Implementada en 0014 |
| graph.graph_snapshots | graph_id | team/fixture optional, graph_type, directed, window_start/end, as_of, algorithm_version, source, input_hash, n_nodes/edges |
| graph.graph_nodes | graph_id + node_id | player_id/team_id, position coords nullable, metadata |
| graph.graph_edges | graph_id + source_node + target_node + edge_type | weight, count, definition; FK both nodes in same graph |
| graph.player_graph_metrics | graph_id + player_id + metric + version | value, unit, valid_reason |
| graph.team_graph_metrics | graph_id + metric + version | value, sample_count, coverage |
| graph.graph_embeddings | graph_id + node_id + embedding_version | vector float array / artifact ref, dimensions, seed |
| graph.graph_features | feature_snapshot + graph version | typed feature values, availability, provenance |

Los datos en vivo llegan a bronze con los nombres lógicos `fixtures/live` y `fixtures/date` (ruta HTTP `/fixtures`), para que el lector de temporadas no los tome. Las respuestas de `fixtures/date` entran en las tablas de partidos. Si el calendario se pide con un partido en juego, esas tablas guardan ese estado, para poder seguirlo; el cierre lo reemplaza con el resultado final. Las métricas y el entrenamiento sólo leen partidos terminados. Los estados de `fixtures/live` quedan en `silver.live_*` y no alimentan el entrenamiento prepartido. El downgrade de 0014 se niega si hay estados, predicciones en vivo o versiones in_play.

## Restricciones e índices
FK team home != away; probabilidades [0,1] y suma ~=1; goals >=0; event coords rango según frame; no truncar ET/penalties; fixture kickoff revisable; unique raw hash con endpoint/params en blob dedup, pero preservar intento/observación en ledger para fidelidad temporal. Index (season_id, kickoff_at) en fixture revision/current view; player/injury observed_at; fixture/event period+elapsed; feature fixture+cutoff+version; predictions fixture+phase+generated_at; graph window+team. Índices parciales champion único por target+phase+feature family. Particionar raw/eventos sólo si volumen y EXPLAIN lo justifican. No IDs de fuente en PK canónica.

## As-of
`observed_at`: primera recepción de esta revisión por el sistema, `reported_at`: publicado por fuente si existe, `available_at`: instante emulable realmente conocido (por defecto observed_at). Para históricos estáticos, separar facts de resultados etiquetados de features; reconstrucción de disponibilidad con regla documentada (por ejemplo resultado final conocido tras su fin real, si demostrado). Consultar revisión vigente con available_at <= cutoff; guardar ambas versiones cuando se corrige. NULL significa desconocido, no 0. Mantener raw y lineage según permiso; versiones de corrección no sobrescriben snapshots.
