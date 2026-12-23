# Sprint 04 — Plan de pruebas
Ejecutado el 2026-12-23 en Windows con PostgreSQL 17 local (puerto 5433), con datos sintéticos y bases `*_test`; sin llamadas al proveedor. La validación con una copia temporal de datos reales está en [REVIEW](REVIEW.md).
| Caso | Tipo de comprobación | Evidencia | Resultado |
|---|---|---|---|
| A04-01 | Zero leakage tests | `test_features.py`: canario de resultado futuro, límite exacto del cutoff y un segundo después, mismo partido, corrección tardía, anulación, DQ05. `test_match_features.py`: un resultado posterior cambia sólo su etiqueta; alineaciones, lesiones y estadísticas no cambian nada; la temporada sellada no sale del repositorio ni altera el dataset. | PASS (sintético) |
| A04-02 | Offline/inference parity | Lote, partido individual y entrada desordenada dan iguales valores y hash; la fila guardada coincide con la calculada para un solo partido; un segundo `build` no escribe; A, B, A produce tres snapshots. | PASS (sintético) |
| A04-03 | Schema feature/labels versionados | `test_feature_schema.py` (nombres, tipos, nulos, rangos), tiempo extra ignorado, folds disjuntos (`test_splits.py`), imputador sólo con train (`test_imputation.py`), migración 0009 de bajada y subida. | PASS (sintético) |
| A04-04 | Datasets suficientes o exploratorios | El manifest informa n, cobertura por feature y división, y el veredicto al 80%. | PASS; medido en la copia real |

## Checks transversales
- Ruff, Black, pytest (unit), integration cuando aplique y tests API/contratos.
- Si cambia frontend: npm run typecheck, npm test, npm run build y capturas/e2e cuando esté disponible.
- Si cambia DB: backup/restore y migración en DB de prueba; no acceder a datos personales.
- Si cambia ML: run_id, manifest, cutoff, seed, métricas con n, cobertura y CI; sin números fabricados.
- Si cambia grafos: snapshots, directed/edge weights, cutoff, graph coverage y casos toy.
- Registrar comando, fecha/entorno, resultado real y salida/resumen. Si no se puede ejecutar, marcar BLOCKED con motivo.

## Registro de comandos (2026-12-23)
| Comando | Resultado |
|---|---|
| `uv run ruff check .` | All checks passed |
| `uv run black --check .` | 118 archivos sin cambios (los notebooks se omiten: no está `black[jupyter]`) |
| `uv run mypy src/config src/application src/domain src/adapters src/pipelines src/analytics src/ml` | Success, 63 archivos |
| `uv run pytest -q` | 449 passed, 154 deselected (tras las correcciones de la revisión) |
| Cinco grupos de integración en paralelo | 41 + 42 + 40 + 15 + 15 = 153 passed |
| Los cinco grupos de integración, repetidos tras las correcciones | 154 passed (41 + 42 + 40 + 15 + 16) |
| `git diff --check` | sin observaciones |

**Orden de las pruebas:** las unitarias se ejecutaron contra stubs y fallaron antes de implementar. Las de integración sólo fallaron por módulo inexistente antes de implementar; el caso de tiempo extra se agregó después. Cuatro mutaciones temporales (goles a 90 minutos, borde del cutoff, orden de observación y filtro de temporadas abiertas) hicieron fallar sus pruebas y se revirtieron.

**Rendimiento sintético:** 3.800 partidos; `build` 1,0 s, segundo `build` 0,8 s sin escrituras, `dataset` 2,5 s. Es una sola medición en este equipo.
