# Sprint 05 — Diseño técnico y visual
Estado: aprobado por el usuario el 2026-12-23.

## Qué se construye
Modelos que dan, antes de cada partido, la probabilidad de local, empate y visitante en 90 minutos. Los de goles dan además la probabilidad de cada marcador. Todos se comparan sobre los mismos partidos.

| Orden | Modelo | Idea |
|---|---|---|
| M0 | Frecuencias por liga | Proporción previa de cada resultado, suavizada hacia el promedio general |
| M1 | Elo | Probabilidades a partir de `elo_diff` |
| M2 | Poisson | Fuerza de ataque y defensa por equipo, más ventaja local |
| M3 | Dixon-Coles | M2 con ajuste de marcadores bajos |
| M4 | Regresión logística | Las 15 features con cobertura suficiente |

M0 es la referencia: un modelo que no la supera no aporta.

## Datos y evaluación
| Paso | Partidos | Uso |
|---|---|---|
| Ajuste de hiperparámetros | 2022/23, bloques mensuales de enero a junio de 2023 | Elegir K, ventaja local, regularización y olvido temporal |
| Comparación de modelos | 2023/24, 1.752 partidos en 11 bloques mensuales | Métricas publicadas y elección |
| Evaluación final | 2024/25 | **Sigue sellada.** Se abre una vez, después de S06 |

- Los hiperparámetros se eligen sin mirar 2023/24. Los parámetros se reajustan al comienzo de cada bloque con todo lo conocido hasta entonces.
- Las fuerzas de equipo de M2 y M3 se actualizan en cada fecha con los resultados conocidos, igual que Elo y las features. Así todos usan información equivalente.
- Un equipo sin historial recibe una fuerza neutra regularizada. Si una feature falta, se imputa con el ajuste de train y se marca.
- Calibración por temperatura con predicciones de bloques anteriores. Se informa con y sin ella.

## Métricas y regla de decisión
- Principal: LogLoss. Secundarias: Brier multiclase, curva de calibración y, para goles, MAE, RMSE y desviación de Poisson.
- Siempre con n, desglose por liga e intervalo del 95% por bootstrap de fechas (semilla 42).
- Un modelo más complejo se elige sólo si mejora el LogLoss del más simple y el intervalo de la diferencia, partido a partido, excluye el cero. Si no, se conserva el simple y se informa el resultado negativo.
- Elegir entre cinco modelos con la misma temporada favorece un poco al ganador. Por eso el número definitivo será el de 2024/25.

### Fijado antes de ver resultados
- La comparación oficial usa las probabilidades sin calibrar; la versión calibrada se informa como secundaria.
- Orden de comparación: M0, M1, M2, M3, M4. Cada modelo se enfrenta al último elegido.
- La temperatura de cada bloque se ajusta con todas las predicciones fuera de muestra anteriores, incluidas las de enero a junio de 2023.
- Equipos sin historial: los que no jugaron esa liga en la temporada anterior de la cohorte. Sus partidos de 2023/24 se informan aparte.

## Reglas de los modelos de goles
- Matriz de marcadores ampliada hasta que la masa restante sea menor que 1e-6; esa masa se informa.
- Probabilidades finitas, no negativas y que sumen 1 con tolerancia 1e-9. Dixon-Coles se limita a valores que mantienen toda la matriz positiva.
- Si un ajuste no converge, se registra y se usa M0 para ese bloque; nunca se inventa un valor.

## Implementación
| Pieza | Responsabilidad |
|---|---|
| `src/ml/baselines/` | Los cinco modelos, con un contrato común: ajustar y predecir |
| `src/ml/evaluation/` | Métricas, bootstrap pareado y calibración |
| `src/pipelines/models/cli.py` | `evaluate` y `predict` para un partido |
| `models/statistical/` | Model card con métricas, n, origen y limitaciones |

- Parámetros guardados en JSON con hashes, no en pickle. Predicciones y métricas en `artifacts/`, con manifest; las tablas `ml` y MLflow llegan en S06.
- Dependencias: grupo nuevo `models` con NumPy, SciPy y scikit-learn. El grupo `ml` existente también trae XGBoost, LightGBM y MLflow, que no hacen falta hasta S06.
- Sin interfaz, migraciones ni llamadas al proveedor. El resultado visible es un reporte con tabla comparativa y curvas de calibración, como el de S03.
- Si otro K o ventaja local mejora el Elo, se propone una versión nueva de las features; `pre_match-1` no se modifica.
- Se agrega la prueba pendiente de S04 sobre el límite de 90 minutos.

## Precisiones de implementación (2026-12-23)
- **Grillas declaradas:** M0 suavizado {300, 100, 30, 10, 1}; M1 K {10, 20, 30, 40} y ventaja local {0, 40, 60, 80, 100}; M2 ridge {10, 3, 1} y vida media {730, 365, 180, 90} días; M4 C {0,001; 0,01; 0,1; 1; 10}. M3 usa los de M2.
- **M2 dentro del bloque:** intercepto y ventaja local se ajustan al comienzo del bloque y quedan fijos; cada fecha sólo reajusta ataque y defensa, con lo conocido al corte más temprano de esa liga y fecha.
- **Rho de M3:** se estima en dos pasos con las intensidades del comienzo del bloque. Los límites salen de esas intensidades; si un partido predicho exige un límite más estrecho, se recorta para ese partido y se marca `rho_clipped`. Calcular el límite con todo el bloque haría depender predicciones tempranas de resultados posteriores.
- **Fallbacks:** M2 y M3 pueden caer a M0 por liga o por fecha, además de por bloque. M0 sin historial da un tercio a cada resultado y lo marca.
- **Archivos:** reporte, gráficas, model cards (`model_card_<modelo>.md`) y manifest en `--out`; predicciones y parámetros en `artifacts/models`. Las versiones definitivas se publican en `reports/s05-models/` y `models/statistical/`.
- **Bootstrap:** `src/ml/evaluation/bootstrap.py` repite el método de S03 (fechas, semilla 42, 1.000 réplicas) vectorizado con NumPy; los sorteos no son los mismos que los de `stats.py`.
- **Gráfica de calibración:** omite tramos con menos de 10 partidos; el reporte los lista todos con su n.
- **Determinismo:** se limita BLAS a un hilo con `threadpoolctl`, declarado en el grupo `models`.
- **Piezas compartidas:** la lectura y los controles de `dataset` pasaron a `src/pipelines/features/load.py` y la regla de cobertura a `src/ml/sufficiency.py`; el CSV del dataset no cambió. El motor de Elo acepta parámetros, y los valores por defecto conservan valores y hashes de `pre_match-1`.

## Resultado y sensibilidad posterior (2026-12-23)
La regla eligió **M1 Elo** (LogLoss 0,9829 en 1.752 partidos). Cuatro grillas dejaron su elección en un borde: M0 (300), M1 (K 40 y ventaja 100), M2 (ridge 10) y M4 (C 0,001). El resultado oficial conserva las grillas declaradas. Como control posterior, no usado para decidir, se repitió la evaluación con rangos más amplios: M0, M2 y M4 eligieron los mismos valores; M1 pasó a K 60 y ventaja 140 con LogLoss 0,9855, peor en la comparación, y siguió siendo el elegido. No se propone una versión nueva de las features por este resultado.

## Riesgos
- Una sola temporada para ajustar: los hiperparámetros pueden quedar inestables. Se informa la sensibilidad.
- Las diferencias entre modelos simples suelen ser pequeñas; es posible que ninguna sea concluyente.
- Los ascendidos no tienen historial y sus primeras predicciones son menos fiables. Se informan aparte.
