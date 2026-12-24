# Sprint 05 — Review
Estado: ACEPTADO por el usuario. Fecha: 2026-12-23. Implementado, probado y evaluado con datos reales de 2022/23 y 2023/24. **Modelo elegido: M1 Elo.** 2024/25 sigue sellada.

| Criterio | Evidencia | Resultado |
|---|---|---|
| A05-01 | [Plan de pruebas](TEST-PLAN.md): matriz, sumas, positividad y extremos | PASS con datos sintéticos y reales |
| A05-02 | Canarios de fuga, ajuste y calibración sin información posterior, comparación contra M0 | PASS; con datos reales M1 mejora a M0 de forma concluyente |
| A05-03 | Parámetros JSON con hashes, mismo hash en dos ejecuciones, `predict` igual a `evaluate`, fallbacks registrados | PASS con datos sintéticos y reales |
| A05-04 | Model cards generadas por `evaluate` | PASS: [cinco fichas](../../../models/statistical/model_card_m1.md) |

## Resultado real
[Reporte definitivo](../../../reports/s05-models/report.md), generado desde el commit `c630b75` sin cambios pendientes.

Comparación sobre los mismos 1.752 partidos de 2023/24, sin calibrar (menor es mejor):

| Modelo | LogLoss [IC 95 %] | Brier |
|---|---|---|
| M0 Frecuencias | 1,0772 [1,0641; 1,0885] | 0,6520 |
| **M1 Elo** | **0,9829 [0,9595; 1,0050]** | **0,5871** |
| M2 Poisson | 0,9880 [0,9680; 1,0068] | 0,5890 |
| M3 Dixon-Coles | 0,9870 [0,9676; 1,0055] | 0,5887 |
| M4 Logística | 0,9865 [0,9669; 1,0048] | 0,5886 |

M1 mejora a M0 en 0,0943 [0,0754; 0,1132]. M2, M3 y M4 no mejoran a M1, y sus diferencias incluyen el cero: los cuatro rinden parecido y se conserva el más simple. Para goles y marcadores, M1 no da matriz; sólo M2 y M3 la ofrecen (MAE 0,918 frente a 0,994 de M0). Ligue 1 fue la liga más difícil. La calibración no mejoró a M1.

## Implementación y cambios
`src/ml/baselines/`, `src/ml/evaluation/`, `src/ml/sufficiency.py`, `src/pipelines/models/`, `src/pipelines/features/load.py`, parámetros de Elo en `src/domain/features.py`, meses elegibles en `src/ml/splits.py` y grupo `models` en `pyproject.toml`. Sin migraciones ni ADR nuevos. Commits `f5050dd` y `c630b75`.

## Cómo ejecutar la evaluación
```bash
uv sync --group dev --group analysis --group models
uv run python -m src.pipelines.transformation.cli metrics
uv run python -m src.pipelines.features.cli build
uv run python -m src.pipelines.models.cli evaluate
uv run python -m src.pipelines.models.cli predict --fixture-id N
```
Salidas en `reports/generated/models` y `artifacts/models`, ambas ignoradas por Git. `manifest.json` se escribe al final: sin él, la ejecución está incompleta.

## Documentación y diseño
[Diseño](DESIGN.md) (precisiones de implementación), [backlog](BACKLOG.md), [protocolo ML](../../ml/01-modeling.md), [trazabilidad](../../quality/traceability.md), roadmap, estado, README y changelog.

## Revisión del código
Tres revisiones aprobadas, sin hallazgos graves. Las observaciones menores se corrigieron: meses y fechas en UTC, elección independiente del texto del mensaje, resultados sin `known_at` rechazados, conteo de reemplazos, manifest dañado, aviso de versión distinta en `predict` y pruebas de las métricas publicadas.

## Riesgos, deuda y acciones
- Cuatro grillas dejaron su elección en un borde; ampliarlas no cambió el modelo elegido ([diseño](DESIGN.md)).
- Los hiperparámetros salen de medio año, y la temperatura usa también esas predicciones: la versión calibrada es algo optimista.
- Elegir entre cinco modelos con la misma temporada favorece un poco al ganador.
- Para S06: el aviso de versión de `predict` aparece con cualquier commit; debería comparar sólo el código de los modelos.
- Sincronizar sin `--group models` desinstala las librerías de los modelos.

## Aceptación
Aceptado por el usuario el 2026-12-23. El usuario autorizó iniciar Sprint 06 por el diseño.
