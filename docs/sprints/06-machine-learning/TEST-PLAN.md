# Sprint 06 — Plan de pruebas
Ejecutadas las de la entrega 1, con datos sintéticos y la corrida real de 2023/24. Usar fixtures sintéticos y test DB separada; ninguna llamada real sin autorización.
| Caso | Tipo de comprobación | Pasos / evidencia | Resultado |
|---|---|---|---|
| A06-01 | Comparación justa con baseline | Mismo fixture/split, no ajuste test, tabla con métricas/CI. | PASS en 2023/24: `tests/unit/test_boosting*.py`, integración y [corrida real](REVIEW.md); falta la evaluación final |
| A06-02 | Registry auditable | Candidate/champion/retired, sólo un champion por contexto, rollback probado. | PENDING |
| A06-03 | Artefactos reproducibles | MLflow run/hash/manifest y prediction parity, no unsafe load. | PENDING |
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

## Checks transversales
- Ruff, Black, pytest (unit), integration cuando aplique y tests API/contratos.
- Si cambia frontend: npm run typecheck, npm test, npm run build y capturas/e2e cuando esté disponible.
- Si cambia DB: backup/restore y migración en DB de prueba; no acceder a datos personales.
- Si cambia ML: run_id, manifest, cutoff, seed, métricas con n, cobertura y CI; sin números fabricados.
- Si cambia grafos: snapshots, directed/edge weights, cutoff, graph coverage y casos toy.
- Registrar comando, fecha/entorno, resultado real y salida/resumen. Si no se puede ejecutar, marcar BLOCKED con motivo.
