# Sprint 06 — Review
Estado: entrega 1 implementada y evaluada con datos reales de 2022/23 y 2023/24. **Se mantiene M1 Elo.** Entrega 2 (registro, promoción, vuelta atrás y MLflow) implementada, probada con datos sintéticos y ensayada con una copia de los datos reales: **la base principal no está migrada a 0010 y no hay ningún campeón registrado**. Faltan las entregas 3 y 4; 2024/25 sigue sellada.
| Criterio | Evidencia real | Resultado |
|---|---|---|
| A06-01 | Mismos partidos, bloques y métricas de S05; tabla con intervalos abajo | PASS en 2023/24; falta la evaluación final |
| A06-02 | Migración 0010, promoción y vuelta atrás probadas en bases `*_test` | PASS con datos sintéticos; sin campeón real |
| A06-03 | Hashes, reproducción bit a bit, JSON/texto sin pickle y corrida de MLflow | PASS con datos sintéticos; falta la evaluación real |
| A06-04 | Por registrar | PENDING |
## Resultado de la comparación
1.752 partidos de 2023/24, sin calibrar (menor es mejor):

| Modelo | LogLoss [IC 95 %] | Diferencia con M1 [IC 95 %] |
|---|---|---|
| M0 Frecuencias | 1,0772 [1,0641; 1,0885] | — |
| **M1 Elo** | **0,9829 [0,9595; 1,0050]** | — |
| M5 XGBoost | 0,9947 [0,9742; 1,0139] | 0,0118 [0,0030; 0,0210] |
| M6 LightGBM | 0,9924 [0,9712; 1,0123] | 0,0096 [0,0009; 0,0185] |

- Ambos superan a M0, pero son peores que M1 y el intervalo excluye el cero. Ninguno se promueve.
- **Ablación:** sólo con Elo rinden casi igual que con 15 features: forma, descanso y congestión no aportan una mejora medible. Con las 23, XGBoost mejora 0,0028 [0,0002; 0,0055], sin alcanzar a M1.
- **Bordes:** los dos eligieron 100 árboles, el mínimo de la grilla. Como control posterior, no usado para decidir, se probó con 25 a 100 árboles y con el Elo ajustado de M1 como feature: M5 quedó entre 0,9936 y 0,9958 y M6 entre 0,9983 y 0,9996, siempre peores que M1.

## Implementación y cambios
Entrega 1, sin commit: `src/ml/boosting/`, `walk_forward` en `src/ml/evaluation/walk.py`, `models evaluate-boosting` y el aviso de versión de `predict`. Sin ADR ni cambios de dependencias. Detalles en «Precisiones de implementación» del [diseño](DESIGN.md).
## Pruebas y demo
Entrega 1, 2026-12-23, Windows 11, datos sintéticos:
- `report.md`, parámetros y `predictions.csv` de `evaluate` (S05): mismo hash antes y después del cambio en un mundo sintético.
- `evaluate-boosting` con las grillas completas en 3.520 partidos sintéticos (1.760 de comparación): 57,7 s.
- Fallas inyectadas a propósito (fuga de resultados, faltantes como 0, orden de resultados, aviso de LightGBM): las pruebas las detectaron.
- Corrida real: 62 s, sin reemplazos por M0. La segunda ejecución dio los mismos reportes y artefactos.
- M5 y M6 reajustados con un programa aparte, desde el dataset de S04, en los 1.752 partidos: diferencia máxima de probabilidad 7,4e-8 y 0.
- `evaluate` de S05 con datos reales: reporte, parámetros y predicciones sin cambios.
- No ejecutado: frontend (sin cambios) y CI.
## Entrega 2
Sin commit: migración `0010_ml_model_registry`, `src/application/model_registry.py`, `src/adapters/db/model_registry.py`, `src/adapters/tracking/`, `src/pipelines/models/{bundle,registry,tracking}.py` y los comandos `register`, `promote`, `rollback`, `list` y `track`. Sin ADR ni cambios de dependencias.

Fallas inyectadas a propósito, todas detectadas: sin índice de campeón único, sin trigger, sin candado, sin verificación de hashes de archivos, de manifest y de la evaluación, sin cancelación de ajustes pendientes y con la telemetría activada (con el proxy apuntando a un puerto cerrado).

`report.md`, parámetros y `predictions.csv` de `evaluate` y `evaluate-boosting`: mismos hashes que el código anterior en un mundo sintético.

Ensayo con datos reales, 2026-12-24, en una copia de la base y del proyecto (ya borrada la base): migración 0010, las dos evaluaciones (reportes, parámetros y predicciones iguales a los anteriores), `track`, `register` (9 versiones; repetirlo no duplica), promoción de M1, rechazo de M5 sin `--against-rule`, vuelta atrás, y un archivo dañado que activó M0 con aviso y se reparó al registrar de nuevo. El campeón devolvió la misma probabilidad que la evaluación.

No ejecutado: cambios en la base principal, `mlflow ui`, frontend y CI.

Pasos pendientes, con autorización del usuario y el árbol con commit:
1. `uv run alembic upgrade head` en la base principal (antes, respaldo).
2. Repetir `evaluate` y `evaluate-boosting` (las corridas anteriores no guardan métricas).
3. `models track`, `models register` y `models promote` de M1.

## Documentación y diseño
[Diseño](DESIGN.md), [backlog](BACKLOG.md), [plan de pruebas](TEST-PLAN.md), [modelo de datos](../../data/02-data-model.md), [trazabilidad](../../quality/traceability.md), [instalación](../../operations/01-local-setup.md), README y changelog.
## Riesgos, deuda y acciones
Pendiente.
## Aceptación
Pendiente de revisión del usuario; no se autoriza el siguiente sprint automáticamente.
