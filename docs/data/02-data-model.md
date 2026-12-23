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
| metadata.quota_ledger | request_id UUID | provider, account_alias, endpoint, attempted_at, completed_at, outcome, http_status, daily_remaining, minute_remaining, blocked_until; reserva atómica antes de request; ventanas móviles sin day key (ADR 010). Implementada en 0002 |
| metadata.coverage | provider + league_ext + season_ext + capability + observed_at | available boolean/null, count, coverage_note |
| metadata.data_quality_results | result_id | run_id, rule_id, severity, expected, actual, pass, samples_ref |
| metadata.jobs | job_id | type, idempotency_key unique, status, lease, attempts, params JSONB, updated_at |
| metadata.mapping_reviews | review_id | candidate ids, score, evidence, decision, reviewed_at |
| bronze.raw_payloads | payload_id | run_id, provider, endpoint, canonical_params, observed_at, source (api/local_import), sha256 del JSON canónico, results, payload JSONB; único por contenido, sin cabeceras. Implementada en 0003 |
| bronze.quarantine | quarantine_id | payload_id, reason, parser_version, resolved_at |
| silver.countries | country_id | name, code nullable |
| silver.leagues | league_id | country_id, type, name |
| silver.seasons | season_id; unique league_id + label | start_date/end_date nullable |
| silver.teams | team_id | name, country_id nullable, aliases |
| silver.players | player_id | display_name, birth_date nullable, nationality |
| silver.venues | venue_id | name, city, country_id |
| silver.coaches | coach_id | name |
| silver.rosters | roster_id | player_id, team_id, valid_from/to, available_at, source |
| silver.external_id_mappings | unique(provider, entity_type, external_id) current mapping | canonical_id (validated by typed repository or typed mapping tables), confidence, reviewed_at, status, version history |
| silver.fixtures | fixture_id | season_id, home_team_id, away_team_id, venue_id nullable, current revision pointer |
| silver.fixture_revisions | fixture_id + revision_no | kickoff_at, status, score regulation, score extra-time, penalties separate, observed_at, available_at, payload_id |
| silver.fixture_events | event_record_id | fixture_id, provider/event key if known, team_id/player_id, receiver_id nullable, period, elapsed/minute, second nullable, event_type, start/end coords + frame, outcome, raw_payload_id, revision, is_retracted, observed_at, available_at |
| silver.lineups | fixture_id + team_id + player_id + revision | is_starter, position, jersey, announced_at nullable, available_at |
| silver.fixture_statistics | fixture + team + stat_code + observed_at + source | value numeric nullable, unit, quality_flag |
| silver.player_statistics | fixture + player + stat_code + observed_at + source | team_id, minutes, value nullable, unit |
| silver.injury_observations | injury_obs_id | player/team/fixture nullable, report_kind, label, reported_at nullable, observed_at, available_at, provider, revision; do not infer healthy |
| silver.transfers | transfer_obs_id | player, origin, destination, transfer_date nullable, available_at |
| silver.standings | season + team + observed_at + provider | points, rank, played, goals |
| gold.team_match_metrics | fixture + team + feature_version | goals, shots, xG if available, denominator and source flags |
| gold.team_ratings | team + rating_as_of + version | elo, sample_size, available_at |
| gold.match_features | feature_snapshot_id | fixture_id, as_of, horizon, phase, version, input_hash, values JSONB/typed columns, missing indicators |
| ml.model_versions | version_id UUID | family, target, phase, run_id, dataset_hash, feature_version, artifact_uri/hash, state candidate/champion/retired, code_revision |
| ml.model_metrics | version + split + metric + segment | value, n, interval, evaluated_at |
| ml.predictions | prediction_id | fixture, snapshot_id, model_version_id, generated_at, phase, cutoff_at, probabilities JSONB, expected_goals, distribution/tail, coverage, revision/supersedes |
| graph.graph_snapshots | graph_id | team/fixture optional, graph_type, directed, window_start/end, as_of, algorithm_version, source, input_hash, n_nodes/edges |
| graph.graph_nodes | graph_id + node_id | player_id/team_id, position coords nullable, metadata |
| graph.graph_edges | graph_id + source_node + target_node + edge_type | weight, count, definition; FK both nodes in same graph |
| graph.player_graph_metrics | graph_id + player_id + metric + version | value, unit, valid_reason |
| graph.team_graph_metrics | graph_id + metric + version | value, sample_count, coverage |
| graph.graph_embeddings | graph_id + node_id + embedding_version | vector float array / artifact ref, dimensions, seed |
| graph.graph_features | feature_snapshot + graph version | typed feature values, availability, provenance |

## Restricciones e índices
FK team home != away; probabilidades [0,1] y suma ~=1; goals >=0; event coords rango según frame; no truncar ET/penalties; fixture kickoff revisable; unique raw hash con endpoint/params en blob dedup, pero preservar intento/observación en ledger para fidelidad temporal. Index (season_id, kickoff_at) en fixture revision/current view; player/injury observed_at; fixture/event period+elapsed; feature fixture+cutoff+version; predictions fixture+phase+generated_at; graph window+team. Índices parciales champion único por target+phase+feature family. Particionar raw/eventos sólo si volumen y EXPLAIN lo justifican. No IDs de fuente en PK canónica.

## As-of
`observed_at`: primera recepción de esta revisión por el sistema, `reported_at`: publicado por fuente si existe, `available_at`: instante emulable realmente conocido (por defecto observed_at). Para históricos estáticos, separar facts de resultados etiquetados de features; reconstrucción de disponibilidad con regla documentada (por ejemplo resultado final conocido tras su fin real, si demostrado). Consultar revisión vigente con available_at <= cutoff; guardar ambas versiones cuando se corrige. NULL significa desconocido, no 0. Mantener raw y lineage según permiso; versiones de corrección no sobrescriben snapshots.
