# Sprint 03 — Review
Estado: ACEPTADO por el usuario. Fecha: 2026-12-23. La migración 0008 y las métricas están aplicadas a la base principal, con respaldo previo y sin cambios en bronze ni silver. El reporte generado desde ella coincide con el de la copia temporal usada para validar.
| Criterio | Evidencia real | Resultado |
|---|---|---|
| A03-01 | Dos ejecuciones sobre los 6.667 partidos: mismo hash de contenido; reporte y gráfico mensual comparados byte a byte. El manifest registra commit, SQL, payloads, cohorte y seed | PASS |
| A03-02 | Casos calculados a mano para tasas, por 90 y muestra; nulo distinto de cero; prórroga excluida | PASS |
| A03-03 | 5.330 partidos: 1.826 de entrenamiento, 1.752 de validación y 1.752 de test sellado en el código | PASS; el test no es completamente ciego (ver DESIGN) |
| A03-04 | Reporte en español con fuente, fecha de observación, tablas, cuatro gráficas y limitaciones | PASS |
## Implementación y cambios
Funciones en `src/analytics`, tabla `gold.team_match_metrics` (migración 0008), comando `reporting.cli eda`, cuaderno `notebooks/s03_eda.ipynb` sin salidas y grupo de dependencias `analysis`.
## Hallazgos (temporada regular, 2022/23 y 2023/24)
| Medida | 2022/23 | 2023/24 |
|---|---|---|
| Goles por partido | 2,77 [2,69; 2,84] | 2,88 [2,81; 2,96] |
| Gana el local | 45,7 % [43,5; 48,0] | 43,1 % [40,8; 45,4] |
| Empate | 24,3 % [22,3; 26,3] | 26,4 % [24,4; 28,5] |
| Gana el visitante | 30,0 % [28,0; 32,2] | 30,5 % [28,4; 32,7] |
| Ventaja de local, goles por partido | 0,35 [0,26; 0,44] | 0,30 [0,21; 0,39] |

- La ventaja de local existe en el conjunto de las cinco ligas, pero los intervalos entre ligas se solapan: no hay base para afirmar que una liga la tenga mayor.
- El nivel de goles cambia entre temporadas y ligas; en Premier League pasa de 2,85 [2,67; 3,04] a 3,28 [3,13; 3,44]. Un modelo de goles debe actualizarse con el tiempo.
- La varianza de los goles es cercana a la media (1,11 local y 1,07 visitante). Poisson es un punto de partida razonable; esto no valida ningún modelo.
- Referencia mínima: predecir siempre local acierta 43,1 % en validación.
## Pruebas y demo
- `uv run pytest -q`: 392 passed. Integración: 138 passed en cuatro procesos, unos 24 segundos; antes tardaba más de 60 en uno. Ruff, Black y mypy sin errores.
- Métricas con datos reales: 13.334 filas para 6.667 partidos; la segunda ejecución no escribe nada.
- El manifest se escribe al final: si falta, la ejecución quedó incompleta. Probado con un fallo de escritura.
- Calidad: 0 duplicados, 0 partidos sin marcador, 0 en cuarentena y 8 revisiones de mapeo abiertas.
## Documentación y diseño
[Reporte definitivo](../../../reports/s03-eda/report.md), con gráficas y manifest; [DESIGN](DESIGN.md), [BACKLOG](BACKLOG.md) y [modelo de datos](../../data/02-data-model.md).
## Riesgos, deuda y acciones
- Tiros y xG existen en cuatro partidos: no se analizan ni pueden ser features todavía.
- Los resultados de 2023/24 ya se miraron en este análisis: la validación sirve para elegir, no para estimar el error final.
- La comparación con StatsBomb está bloqueada hasta S10.
- Las métricas no registran una ejecución en `metadata.ingestion_runs`; se identifican por versión y `computed_at`.
- La temporada 2025/26 y la actual no están disponibles en el plan gratuito.
## Aceptación
Aceptado por el usuario el 2026-12-23. La comparación entre fuentes queda para S10. El usuario autorizó iniciar Sprint 04 por el diseño.
