# Sprint 05 — Plan de pruebas
Estado: EN REVISIÓN. Ejecutado el 2026-12-23 en Windows 11, 16 hilos, con datos sintéticos; la evaluación real sólo leyó la base principal. No hubo llamadas al proveedor.

| Caso | Comprobación | Evidencia | Resultado |
|---|---|---|---|
| A05-01 | Probabilidades finitas y coherentes | `test_score_matrix.py`: intensidades 0,01 y 8, rho en los límites, masa omitida < 1e-6, suma 1 con tolerancia 1e-9. `test_walk.py`: las cinco salidas de cada partido | PASS (sintético) |
| A05-02 | Validación temporal | `test_walk.py`: canario de fuga para los cinco modelos, parámetros de bloque sin resultados del bloque, fuerzas que sí usan lo conocido, hiperparámetros sin 2023/24, temperatura sólo con lo anterior. Regla de decisión y bootstrap pareado en `test_evaluation.py` | PASS (sintético) |
| A05-03 | Reproducible y con fallback | `test_model_pipeline.py`: dos ejecuciones con los mismos bytes y hash, `predict` igual a `evaluate`, hashes alterados, ejecución interrumpida sin manifest. Fallbacks por bloque, liga, fecha y predicción inválida en `test_baselines.py` y `test_walk.py` | PASS (sintético) |
| A05-04 | Model card por modelo | Cinco cards con métricas, n, origen y limitaciones, sin filas por partido | PASS; cinco cards con métricas reales |
| Sellado | 2024/25 | `assemble` rechaza la temporada; en PostgreSQL, cambiar sus resultados no cambia manifest ni predicciones y `predict` la rechaza | PASS |
| S04 | Límite de 90 minutos | Un resultado observado antes del inicio se conoce a inicio + 90 minutos | PASS |
| Paridad | `pre_match-1` y dataset sin cambios | Valores, hashes y SHA-256 del CSV congelados antes del cambio | PASS |

Las pruebas nuevas de modelos, métricas y pipeline se escribieron antes que el código y fallaron al importar. Las de regresión fijan comportamiento que ya existía. Para comprobar que las guardas detectan fallos se inyectaron temporalmente cuatro errores (ajustes con resultados no conocidos, fuerzas con resultados futuros, temperatura ajustada con su propio bloque y fallbacks sin registrar); las pruebas fallaron en los cuatro.

## Comandos y resultados
| Comando | Resultado |
|---|---|
| `uv lock --check` | Lock al día |
| `uv run ruff check .` | Sin hallazgos |
| `uv run black --check .` | 149 archivos sin cambios |
| `uv run mypy src/config src/application src/domain src/adapters src/pipelines src/analytics src/ml` | Sin errores en 87 archivos |
| `uv run pytest -q` | 562 superadas, 158 excluidas (57 s; entre 36 y 60 s según la carga) |
| Seis grupos de integración en paralelo, una base `*_test` por proceso | 158 superadas: 41, 42, 40, 15, 17 y 3 |
| `git diff --check` | Sin errores |

Rendimiento: `evaluate` sobre 4.400 partidos sintéticos (5 ligas, 20 equipos, 2 temporadas) con las grillas completas tardó 37,5 s, más 2,0 s para construir las features; no incluye la lectura de PostgreSQL. El objetivo era unos 2 minutos.

## Evaluación con datos reales
| Comprobación | Resultado |
|---|---|
| `build` antes de evaluar | 0 snapshots nuevos |
| `evaluate` | 1.067 partidos de ajuste, 1.752 de comparación, 0 fallbacks, 38 s |
| Recalcular M0 y M1 en los 1.752 partidos con un programa aparte | Diferencia máxima 1,1e-16 |
| Recalcular M2 en 25 partidos al azar con otro optimizador | Diferencia máxima 2,2e-7 |
| LogLoss de los cinco modelos desde `predictions.csv` | Igual al reporte |
| Segunda ejecución | Mismo hash de contenido y mismos artefactos |
| Grillas ampliadas (control posterior) | Se mantiene M1 |

Las métricas de los cinco modelos (generales, calibradas, por liga, equipos nuevos y goles) se recalcularon desde `predictions.csv` y coinciden con el reporte. Las probabilidades de M3 y M4, los intervalos y los tramos de calibración no se recalcularon por separado.

## No probado
- CI en GitHub Actions y ejecución en Linux (los valores congelados dependen de la aritmética de coma flotante).
- Los límites inferiores de las versiones de `models`: sólo se probó NumPy 2.5.5, SciPy 1.18.1 y scikit-learn 1.10.0.
