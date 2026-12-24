# Sprint 06 — Plan de pruebas
Ejecutadas las de la entrega 1, con datos sintéticos y la corrida real de 2023/24, y las de las entregas 2 y 3, sólo con datos sintéticos. Usar fixtures sintéticos y test DB separada; ninguna llamada real sin autorización.
| Caso | Tipo de comprobación | Pasos / evidencia | Resultado |
|---|---|---|---|
| A06-01 | Comparación justa con baseline | Mismo fixture/split, no ajuste test, tabla con métricas/CI. | PASS en 2023/24: `tests/unit/test_boosting*.py`, integración y [corrida real](REVIEW.md); falta la evaluación final |
| A06-02 | Registry auditable | Candidate/champion/retired, sólo un champion por contexto, rollback probado. | PASS; M1 es el campeón en la base principal |
| A06-03 | Artefactos reproducibles | MLflow run/hash/manifest y prediction parity, no unsafe load. | PASS con datos sintéticos; falta la evaluación real |
| A06-04 | Model promotion justificada o rechazada | Gate definido antes de test, razón documentada; no requiere mejora artificial. | PENDING |
## Entrega 1: guardas automáticas
| Guarda | Prueba |
|---|---|
| Un resultado posterior no cambia predicciones anteriores | `test_boosting_walk.py` |
| Los hiperparámetros no dependen de 2023/24 | `test_boosting_walk.py` |
| Mismo resultado con 1 o 3 procesos | `test_boosting_walk.py` |
| Faltantes como NaN, nunca 0 | `test_boosting.py` |
| Parámetros recargados predicen igual | `test_boosting.py`, `test_boosting_walk.py` |
| M0 y M1 idénticos a S05 | `test_boosting_walk.py` |
| Ajuste rechazado, error en un proceso y arranque igual en toda plataforma | `test_boosting_parallel.py` |
| Resultados sellados no cambian el hash | `test_model_evaluation.py` |

## Entrega 2: guardas automáticas
| Guarda | Prueba |
|---|---|
| Un solo campeón, historial append-only y dos promociones a la vez | `tests/integration/test_registry_store.py` |
| Migración 0010 reversible y sin borrar historial | `tests/integration/test_registry_store.py` |
| Reglas de promoción y de vuelta atrás | `test_model_registry.py` (unit) |
| Registro: árbol sucio, hashes, sin restos si falla, idempotencia | `test_registry_pipeline.py` |
| Promoción: artefacto, esquema, dataset y reproducción bit a bit | `test_registry_pipeline.py` |
| Campeón dañado usa M0 con aviso | `test_registry_pipeline.py` |
| Sin telemetría, sin servidor remoto, idempotente por evaluación | `test_tracking.py` |
| Sólo `track` importa `mlflow` | `test_registry_pipeline.py` |
| Registrar, promover, volver atrás y predecir con PostgreSQL | `test_model_evaluation.py` |

## Entrega 3: guardas automáticas
| Guarda | Prueba |
|---|---|
| 2024/25 cerrada por defecto y temporadas no declaradas siempre | `test_opening_scope.py`, `tests/integration/test_final_command.py` |
| Un solo lugar crea la apertura | `test_opening_scope.py` |
| El ensayo no lee 2024/25 | `test_final.py` (unit) y espía de SQL en integración |
| Apertura confirmada antes de leer; una corrida fallida deja rastro | `test_final.py` (unit), `tests/integration/test_final_command.py` |
| Sin búsqueda de hiperparámetros; bloques de test ajustados con los registrados | `test_frozen_walk.py` |
| Resultados posteriores no cambian predicciones anteriores | `test_frozen_walk.py` |
| La cobertura de 2024/25 no cambia las features | `test_final.py` (unit) |
| Bloques de ajuste y comparación iguales a las evaluaciones originales | `test_final.py` (unit), `test_frozen_walk.py` |
| Árbol limpio, commit subido, versiones y reproducción | `test_final.py` (unit) |
| Motivo de repetición, mismo resultado y una sola primera apertura | `test_season_openings.py`, `test_opening_store.py` |
| Registro append-only y migración 0011 reversible | `test_opening_store.py` |
| Métricas filtradas por split y nunca sobrescritas | `test_opening_store.py`, `test_registry_pipeline.py` |
| `runs.json` dañado, carpetas ya registradas y corrida de MLflow interrumpida | `test_registry_pipeline.py`, `test_tracking.py` |

## Checks transversales
- Ruff, Black, pytest (unit), integration cuando aplique y tests API/contratos.
- Si cambia frontend: npm run typecheck, npm test, npm run build y capturas/e2e cuando esté disponible.
- Si cambia DB: backup/restore y migración en DB de prueba; no acceder a datos personales.
- Si cambia ML: run_id, manifest, cutoff, seed, métricas con n, cobertura y CI; sin números fabricados.
- Si cambia grafos: snapshots, directed/edge weights, cutoff, graph coverage y casos toy.
- Registrar comando, fecha/entorno, resultado real y salida/resumen. Si no se puede ejecutar, marcar BLOCKED con motivo.
