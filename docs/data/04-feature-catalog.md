# Catálogo de características

## Versión implementada: `pre_match-1` (Sprint 04)
La definición vigente y legible por máquina es [`configs/features/pre_match-1.json`](../../configs/features/pre_match-1.json). Contiene, para local y visitante: goles a favor y en contra y puntos promedio (5 y 10), puntos por condición (5), partidos conocidos, Elo, días de descanso y partidos en 14 días; además `elo_diff`. Las etiquetas son `result_90`, `goals_home_90` y `goals_away_90`. Lesiones, alineaciones, tiros/posesión/xG, tabla y enfrentamientos directos quedan excluidos con su motivo. Reglas: [diseño del sprint](../sprints/04-feature-engineering/DESIGN.md) y [ADR 011](../adr/011-historical-availability.md).

## Catálogo previsto
La tabla siguiente es la planificación general; lo que no aparece en `pre_match-1` no está implementado.

Objetivo: cada feature tiene definición, alcance, ventana, timestamp disponible, fuente y regla de missing. Pre-match cutoff por defecto T-60 min, modelo separado para T-0/lineups si validado. Rolling usa sólo partidos efectivamente conocidos antes de corte, normaliza local/visita y evita solapamiento de etiquetas.

| Feature / grupo | Definición y ventana | Disponibilidad / fuente |
|---|---|---|
| goals_for_avg_5/10/15 | media goles regulación previos finalizados | API/StatsBomb resultados previos disponibles |
| goals_against_avg_* | media recibidos | idem |
| form_points_* | (3W + D)/N previos | resultados conocidos |
| elo_home, elo_away, elo_diff | Elo secuencial, update después de resultado | puntaje estrictamente previo |
| home_advantage | flag local; estadio neutral tratado explícito | fixture revision |
| rest_days | diferencia kickoff vs fin previo conocido | si ambos timestamps válidos |
| congestion_14d | partidos jugados últimos 14 días | calendario histórico revisado |
| table_rank, pts_per_game | snapshot as-of o reconstrucción liga con reglas | standings disponibles |
| shots_for/against, possession | rolling por unidad y fuente | cobertura stats; null si ausente |
| xg_for/against | media xG de una sola fuente/modelo por comparación | StatsBomb, opcional si fuente comparable |
| h2h_goal_diff | últimos N enfrentamientos anteriores | mínimo N configurado |
| missing_players_count | observaciones de ausencia vigentes, no todos los no reportados | injuries coverage/as-of |
| missing_minutes_share | minutos previos de ausentes / minutos totales | injuries + player stats |
| lineup_continuity | intersección titulares actuales anunciados vs previos | sólo si disponible al corte |
| graph_density, graph_clustering | métricas ventana de grafos previos | StatsBomb; cohort compatible |
| missing_centrality | suma centralidad normalizada de ausentes observados | join mapping + ventana anterior |
| graph_embedding_* | agregación de vectores entrenados sólo en train | S11; OOV policy |
| live_score_diff, minute, red_cards | estado vigente a observación | live API; no final score |
| live_shots_delta, xg | stats observables y fuente | opcional, no interpolar futuro |

Targets independientes: result_90 (H/D/A con 90 + añadido, sin ET/pen), goals_home_90/away_90, total_goals, both_score. Un partido abandonado/postergado/no completo no etiqueta target sin regla. Live target = resultado de regulación al final, condición de estado real hasta t. Derivadas de distribución de marcadores (total/ambos) coherentes con joint distribution.

Ejemplo de SQL conceptual:
```sql
SELECT * FROM silver.fixture_revisions
WHERE fixture_id = :fixture_id AND available_at <= :cutoff
ORDER BY available_at DESC, revision_no DESC LIMIT 1;
```
Fit imputadores/scalers sólo train; flags + coverage; fallback baseline cuando features obligatorias no existen. Formalizar nombres, dtypes, units, nullable, default, SQL/test y owner en machine-readable feature schema en S04.
