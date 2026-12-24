# Sprint 06 — Review
Estado: entrega 1 implementada y evaluada con datos reales de 2022/23 y 2023/24. **Se mantiene M1 Elo.** Faltan las entregas 2 a 4; 2024/25 sigue sellada.
| Criterio | Evidencia real | Resultado |
|---|---|---|
| A06-01 | Mismos partidos, bloques y métricas de S05; tabla con intervalos abajo | PASS en 2023/24; falta la evaluación final |
| A06-02 | Por registrar | PENDING |
| A06-03 | Por registrar | PENDING |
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
## Documentación y diseño
Pendiente. Enlazar los documentos que se actualizaron y verificar trazabilidad.
## Riesgos, deuda y acciones
Pendiente.
## Aceptación
Pendiente de revisión del usuario; no se autoriza el siguiente sprint automáticamente.
