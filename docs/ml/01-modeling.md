# Diseño de Machine Learning y protocolo experimental

## Problemas
1. H/D/A (regulación). Probabilidades calibradas, no promesa de ganar.
2. Goles: dos intensidades y matriz conjunta con tail explícita; distribución Poisson/Dixon-Coles y comparación contra MAE/RMSE de regresores.
3. Live: P(H/D/A | eventos observados hasta t), clips por fase; baseline de tiempo restante y marcador.
4. Investigación: mejora marginal de grafos frente a idénticas muestras y features tabulares.

## Baselines
- Frecuencias H/D/A por liga/season previas, suavizadas; baseline global si liga escasa.
- Elo secuencial: actualizar en orden de disponibilidad, K y ventaja local ajustados en bloques mensuales de enero a junio de 2023 (train), sin mirar 2023/24.
- Poisson log-link ataque/defensa y ventaja local (regularización y cold-start). Dixon-Coles ajusta dependencia de bajos marcadores, verificar positividad y normalizar. Sumar matriz para H/D/A/BTS/over, conservar tail (aumentar rango hasta masa residual <1e-6 o reportar).
- Logistic Regression multinomial; luego XGBoost/LightGBM. CatBoost y RF opcionales sólo si aportan.
- Monte Carlo para simulación, seed y error Monte Carlo; no reemplaza calibración.

S05 implementa M0 a M4 (frecuencias, Elo, Poisson, Dixon-Coles en dos pasos y regresión logística) sobre los mismos partidos; los detalles están en el [diseño del sprint](../sprints/05-statistical-models/DESIGN.md). Calibración por temperatura con predicciones anteriores; la comparación oficial usa probabilidades sin calibrar. BTS, over y Monte Carlo no se implementaron.

S06 añade M5 (XGBoost) y M6 (LightGBM) con el mismo protocolo, comparados en orden M1 → M5 → M6, y una ablación informativa; ver el [diseño del sprint](../sprints/06-machine-learning/DESIGN.md). En 2023/24 ninguno superó a M1 ([resultados](../sprints/06-machine-learning/REVIEW.md)).

## Protocolo de entrenamiento
1. Congelar manifest, cohorte, cutoff, target y version de features. Persistir hashes y seed (42 propuesto). Agrupar por fixture, no dividir revisiones o estados live del mismo partido entre splits.
2. Orden cronológico: train anterior, validación walk-forward (mín. tres bloques si cobertura), test temporal final sellado. Para ligas múltiples verificar disponibilidad entre todas; no random kfold. Fit transformaciones/hyperparams en train; calibración en validación separada o predicciones out-of-fold temporales. Test nunca en selección de hiperparámetros.
3. Features externas reconstruibles as-of; si histórico no prueba lesiones/lineup disponibles, excluir esa familia en backtest. Registrar cohort y missing. Evitar xG histórico granular en modelo que no lo tendrá en live.
4. Comparar mismos fixtures/modelos base vs grafos; medir por liga, season, localía, low-data y horizonte (live). Selección por LogLoss (clasificación), Brier multiclase, calibration plots, Accuracy/F1 secundarios; goles MAE/RMSE/Poisson deviance. Rango de confianza bootstrap por bloques de partidos/fechas, no eventos independientes.
5. Reportar score, baseline, n, coverage, missing, CI, time/CPU y limitaciones; model card. Hipótesis falsable: graph features disminuyen LogLoss relativo >=1% en validación con incertidumbre y sin peor calibración significativa; umbral provisional, aprobar antes de abrir test. Si no mejora → no promocionar; reportar negativo. Mínimos 300 train/100 test propuestos; si no hay, resultado exploratorio.
6. Promoción manual: versionado y checks de inputs, schema hash, hash artefacto, prueba carga/inferencia, fallback y rollback. Registrar MLflow run URI + tablas ml. No usar pickle/joblib de terceros no confiables. En S05 los parámetros son JSON con hashes; MLflow y las tablas ml llegan en S06. Modelo campeón por phase/target/context; aliases explícitos.
7. Drift: distribución features, cobertura, latencia y LogLoss cuando llegan labels; alertas no auto-promoción. Reentrenamiento manual por nuevos datos.

## In-play
Primera versión baseline sin ML complejo: intensidades restantes condicionadas al tiempo, estado actual, localía; no reinicializar goles a cero. Entrenar finalmente con snapshots históricos reconstruibles (no datos finales). Red cards/estado final y correcciones obligatorios. Minuto desconocido o evento tardío → marcar degraded/no predicción. Al terminar la regulación, probabilidades degeneradas por resultado real; fase ET separada excluida. Recalcular sólo al cambio relevante y conservar revisión; evaluar por bins de minuto y fixture; no usar precisión medida durante partido como garantía.

Model cards en models/<familia>/ con el template; informes en reports/ con run_id. Toda métrica sigue siendo pendiente hasta que el modelo se entrene realmente.
