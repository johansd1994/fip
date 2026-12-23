# Sprint 04 — Review
Estado: ACEPTADO por el usuario. Fecha: 2026-12-23. Validado con datos sintéticos y con una copia temporal de los datos reales de 2022/23 y 2023/24. La migración 0009 y las 3.578 filas están en la base principal, con respaldo previo y sin cambios en bronze, silver ni métricas; su dataset es idéntico al de la copia.
| Criterio | Evidencia real | Resultado |
|---|---|---|
| A04-01 | Canarios, límites del cutoff, correcciones, DQ05 y sellado ([plan de pruebas](TEST-PLAN.md)). En la copia real, cambiar un resultado movió las 113 filas posteriores de su liga y ninguna anterior, propia ni de otra liga | PASS |
| A04-02 | Un único recorrido para lote y partido individual; valores y hash iguales. Cálculo independiente sobre 250 partidos reales: 5.750 valores, 0 diferencias | PASS |
| A04-03 | [Esquema `pre_match-1`](../../../configs/features/pre_match-1.json) validado en cada fila; etiquetas aparte; folds disjuntos | PASS |
| A04-04 | 1.826 partidos de train y 1.752 de validación; 15 features aptas y 8 exploratorias (abajo) | PASS |
## Implementación y cambios
Commit `46c5399` y correcciones posteriores a la revisión. Motor en `src/domain/features.py`, migración 0009, `src/adapters/db/feature_store.py`, CLI `src/pipelines/features/cli.py` y ADR 011. El reporte EDA comparte ahora el manifest (`src/pipelines/manifest.py`) y la lista de columnas de métricas, sin cambiar su comportamiento probado.
## Pruebas y demo
Comandos y salidas en el [plan de pruebas](TEST-PLAN.md). En la copia real: 3.578 filas, segunda ejecución sin escrituras, dos datasets idénticos y rechazo cuando las métricas están desactualizadas. Once bloques walk-forward; el de junio de 2024 tiene un solo partido.

| Features | Train | Validación | Veredicto |
|---|---|---|---|
| Medias de 5 partidos | 86,6% | 98,1–98,2% | apta |
| Medias de 10 partidos y de 5 en la misma condición | 73,1–73,2% | 96,2–96,3% | exploratoria |
| `rest_days` | 94,6–94,7% | 97,3% | apta |
| Elo, `elo_diff`, `matches_known`, `matches_14d` | 100% | 100% | apta |

Para repetirlo:
1. `uv run alembic upgrade head`
2. `uv run python -m src.pipelines.transformation.cli metrics`
3. `uv run python -m src.pipelines.features.cli build`
4. `uv run python -m src.pipelines.features.cli dataset`
## Documentación y diseño
[Diseño](DESIGN.md), [backlog](BACKLOG.md), [modelo de datos](../../data/02-data-model.md), [catálogo](../../data/04-feature-catalog.md), [trazabilidad](../../quality/traceability.md), ADR, roadmap, estado y changelog.
## Riesgos, deuda y acciones
- Ver las precisiones del diseño sobre DQ05, correcciones tardías y partidos sin resultado.
- Los rangos del esquema son límites de cordura elegidos para este proyecto; un dato real fuera de ellos detiene el `build`.
- La versión inicial de un histórico puede incluir correcciones posteriores que no se pueden detectar (ADR 011).
- `gold.team_ratings` queda aplazada. El imputador no tiene consumidor hasta S05.
## Aceptación
Aceptado por el usuario el 2026-12-23. El usuario autorizó iniciar Sprint 05 por el diseño.
