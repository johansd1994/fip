# Boosting frente a Elo (Sprint 06)

Modelo elegido por la regla de decisión: **M1 Elo**.

## Datos y protocolo

Ajuste de hiperparámetros: n = 1067 partidos (enero a junio de 2023). Comparación: n = 1752 partidos de 2023/24 en bloques mensuales. Todos los modelos predicen los mismos partidos. Intervalos del 95 % por remuestreo de fechas (1000 réplicas, semilla 42); se omiten con menos de 10 fechas.

| Bloque | n |
| --- | --- |
| tuning-2023-01 | 190 |
| tuning-2023-02 | 208 |
| tuning-2023-03 | 151 |
| tuning-2023-04 | 260 |
| tuning-2023-05 | 228 |
| tuning-2023-06 | 30 |
| comparison-2023-08 | 124 |
| comparison-2023-09 | 189 |
| comparison-2023-10 | 165 |
| comparison-2023-11 | 144 |
| comparison-2023-12 | 230 |
| comparison-2024-01 | 140 |
| comparison-2024-02 | 199 |
| comparison-2024-03 | 180 |
| comparison-2024-04 | 202 |
| comparison-2024-05 | 178 |
| comparison-2024-06 | 1 |

## Comparación

La comparación oficial usa las probabilidades sin calibrar. M0 es la referencia y el fallback; la regla compara M1, M5 y M6 en ese orden.

| Modelo | n | LogLoss | Brier | LogLoss calibrado | Brier calibrado |
| --- | --- | --- | --- | --- | --- |
| M0 Frecuencias | 1752 | 1.0772 [1.0641; 1.0885] | 0.6520 [0.6428; 0.6599] | 1.0775 [1.0643; 1.0890] | 0.6522 [0.6429; 0.6602] |
| M1 Elo | 1752 | 0.9829 [0.9595; 1.0050] | 0.5871 [0.5705; 0.6033] | 0.9840 [0.9640; 1.0028] | 0.5876 [0.5733; 0.6010] |
| M5 XGBoost | 1752 | 0.9947 [0.9742; 1.0139] | 0.5931 [0.5784; 0.6068] | 0.9957 [0.9769; 1.0131] | 0.5940 [0.5804; 0.6067] |
| M6 LightGBM | 1752 | 0.9924 [0.9712; 1.0123] | 0.5918 [0.5766; 0.6061] | 0.9933 [0.9735; 1.0116] | 0.5925 [0.5787; 0.6057] |

![LogLoss](log_loss.png)

## Regla de decisión

Un modelo reemplaza al elegido sólo si su LogLoss es menor y el intervalo de la diferencia, partido a partido, excluye el cero.

| Candidato | Frente a | Diferencia de LogLoss [IC 95 %] | Decisión |
| --- | --- | --- | --- |
| M5 XGBoost | M1 Elo | 0.0118 [0.0030; 0.0210] | no mejora el LogLoss |
| M6 LightGBM | M1 Elo | 0.0096 [0.0009; 0.0185] | no mejora el LogLoss |

## Por liga y equipos nuevos

### M0 Frecuencias

| Grupo | n | LogLoss [IC 95 %] | Brier [IC 95 %] |
| --- | --- | --- | --- |
| Todas | 1752 | 1.0772 [1.0641; 1.0885] | 0.6520 [0.6428; 0.6599] |
| Serie A | 380 | 1.0861 [1.0669; 1.1081] | 0.6578 [0.6444; 0.6728] |
| La Liga | 380 | 1.0792 [1.0523; 1.1085] | 0.6527 [0.6333; 0.6739] |
| Premier League | 380 | 1.0558 [1.0276; 1.0844] | 0.6381 [0.6187; 0.6577] |
| Ligue 1 | 306 | 1.0911 [1.0677; 1.1155] | 0.6619 [0.6460; 0.6783] |
| Bundesliga | 306 | 1.0763 [1.0409; 1.1115] | 0.6512 [0.6265; 0.6761] |
| Con equipo nuevo en la liga | 456 | 1.0781 [1.0546; 1.1019] | 0.6528 [0.6362; 0.6695] |

### M1 Elo

| Grupo | n | LogLoss [IC 95 %] | Brier [IC 95 %] |
| --- | --- | --- | --- |
| Todas | 1752 | 0.9829 [0.9595; 1.0050] | 0.5871 [0.5705; 0.6033] |
| Serie A | 380 | 0.9947 [0.9476; 1.0461] | 0.5959 [0.5627; 0.6327] |
| La Liga | 380 | 0.9644 [0.9185; 1.0103] | 0.5754 [0.5423; 0.6084] |
| Premier League | 380 | 0.9377 [0.8853; 0.9950] | 0.5533 [0.5168; 0.5919] |
| Ligue 1 | 306 | 1.0533 [0.9967; 1.1153] | 0.6355 [0.5953; 0.6779] |
| Bundesliga | 306 | 0.9767 [0.9215; 1.0367] | 0.5841 [0.5441; 0.6264] |
| Con equipo nuevo en la liga | 456 | 0.9340 [0.8842; 0.9867] | 0.5575 [0.5223; 0.5966] |

### M5 XGBoost

| Grupo | n | LogLoss [IC 95 %] | Brier [IC 95 %] |
| --- | --- | --- | --- |
| Todas | 1752 | 0.9947 [0.9742; 1.0139] | 0.5931 [0.5784; 0.6068] |
| Serie A | 380 | 1.0012 [0.9630; 1.0427] | 0.5977 [0.5710; 0.6272] |
| La Liga | 380 | 0.9716 [0.9337; 1.0125] | 0.5776 [0.5497; 0.6066] |
| Premier League | 380 | 0.9724 [0.9250; 1.0231] | 0.5754 [0.5431; 0.6092] |
| Ligue 1 | 306 | 1.0500 [1.0023; 1.1035] | 0.6306 [0.5971; 0.6658] |
| Bundesliga | 306 | 0.9877 [0.9379; 1.0395] | 0.5909 [0.5550; 0.6289] |
| Con equipo nuevo en la liga | 456 | 0.9603 [0.9180; 1.0036] | 0.5718 [0.5426; 0.6023] |

### M6 LightGBM

| Grupo | n | LogLoss [IC 95 %] | Brier [IC 95 %] |
| --- | --- | --- | --- |
| Todas | 1752 | 0.9924 [0.9712; 1.0123] | 0.5918 [0.5766; 0.6061] |
| Serie A | 380 | 0.9988 [0.9587; 1.0419] | 0.5972 [0.5697; 0.6274] |
| La Liga | 380 | 0.9681 [0.9296; 1.0103] | 0.5751 [0.5477; 0.6052] |
| Premier League | 380 | 0.9698 [0.9220; 1.0218] | 0.5740 [0.5409; 0.6100] |
| Ligue 1 | 306 | 1.0478 [0.9976; 1.1028] | 0.6296 [0.5940; 0.6666] |
| Bundesliga | 306 | 0.9873 [0.9372; 1.0405] | 0.5901 [0.5541; 0.6291] |
| Con equipo nuevo en la liga | 456 | 0.9550 [0.9128; 0.9992] | 0.5688 [0.5390; 0.6005] |

## Ablación

Es sólo informativa: no interviene en la decisión. Cada candidato conserva sus hiperparámetros con sólo Elo, 15 features (la referencia) y las 23 activas. Una diferencia positiva es peor que la referencia.

| Modelo | n | LogLoss [IC 95 %] | Diferencia con 15 features [IC 95 %] |
| --- | --- | --- | --- |
| M5 XGBoost, sólo Elo | 1752 | 0.9944 [0.9713; 1.0160] | -0.0003 [-0.0066; 0.0053] |
| M5 XGBoost | 1752 | 0.9947 [0.9742; 1.0139] | referencia |
| M5 XGBoost, todas las activas | 1752 | 0.9919 [0.9713; 1.0106] | -0.0028 [-0.0055; -0.0002] |
| M6 LightGBM, sólo Elo | 1752 | 0.9934 [0.9702; 1.0153] | 0.0010 [-0.0046; 0.0064] |
| M6 LightGBM | 1752 | 0.9924 [0.9712; 1.0123] | referencia |
| M6 LightGBM, todas las activas | 1752 | 0.9900 [0.9692; 1.0096] | -0.0024 [-0.0052; 0.0003] |

## Calibración

![Curvas de calibración](calibration.png)

### M0 Frecuencias

| Resultado | Tramo | n | Predicha | Observada |
| --- | --- | --- | --- | --- |
| Local | 0.4-0.5 | 1752 | 0.453 | 0.431 |
| Empate | 0.2-0.3 | 1752 | 0.248 | 0.264 |
| Visitante | 0.2-0.3 | 866 | 0.291 | 0.314 |
| Visitante | 0.3-0.4 | 886 | 0.307 | 0.296 |

### M1 Elo

| Resultado | Tramo | n | Predicha | Observada |
| --- | --- | --- | --- | --- |
| Local | 0.0-0.1 | 37 | 0.077 | 0.054 |
| Local | 0.1-0.2 | 166 | 0.158 | 0.187 |
| Local | 0.2-0.3 | 227 | 0.250 | 0.220 |
| Local | 0.3-0.4 | 293 | 0.352 | 0.348 |
| Local | 0.4-0.5 | 298 | 0.449 | 0.419 |
| Local | 0.5-0.6 | 293 | 0.550 | 0.491 |
| Local | 0.6-0.7 | 237 | 0.650 | 0.646 |
| Local | 0.7-0.8 | 151 | 0.746 | 0.715 |
| Local | 0.8-0.9 | 50 | 0.838 | 0.800 |
| Empate | 0.0-0.1 | 4 | 0.093 | 0.000 |
| Empate | 0.1-0.2 | 255 | 0.168 | 0.184 |
| Empate | 0.2-0.3 | 1493 | 0.252 | 0.279 |
| Visitante | 0.0-0.1 | 185 | 0.067 | 0.076 |
| Visitante | 0.1-0.2 | 375 | 0.151 | 0.136 |
| Visitante | 0.2-0.3 | 364 | 0.248 | 0.217 |
| Visitante | 0.3-0.4 | 322 | 0.347 | 0.370 |
| Visitante | 0.4-0.5 | 220 | 0.448 | 0.486 |
| Visitante | 0.5-0.6 | 166 | 0.548 | 0.494 |
| Visitante | 0.6-0.7 | 86 | 0.638 | 0.674 |
| Visitante | 0.7-0.8 | 32 | 0.733 | 0.719 |
| Visitante | 0.8-0.9 | 2 | 0.833 | 0.500 |

### M5 XGBoost

| Resultado | Tramo | n | Predicha | Observada |
| --- | --- | --- | --- | --- |
| Local | 0.1-0.2 | 39 | 0.179 | 0.179 |
| Local | 0.2-0.3 | 440 | 0.253 | 0.223 |
| Local | 0.3-0.4 | 245 | 0.344 | 0.331 |
| Local | 0.4-0.5 | 344 | 0.454 | 0.416 |
| Local | 0.5-0.6 | 284 | 0.550 | 0.504 |
| Local | 0.6-0.7 | 235 | 0.652 | 0.668 |
| Local | 0.7-0.8 | 162 | 0.731 | 0.772 |
| Local | 0.8-0.9 | 3 | 0.802 | 0.333 |
| Empate | 0.1-0.2 | 333 | 0.173 | 0.219 |
| Empate | 0.2-0.3 | 1052 | 0.254 | 0.267 |
| Empate | 0.3-0.4 | 364 | 0.321 | 0.297 |
| Empate | 0.4-0.5 | 3 | 0.409 | 0.333 |
| Visitante | 0.0-0.1 | 98 | 0.082 | 0.102 |
| Visitante | 0.1-0.2 | 437 | 0.150 | 0.114 |
| Visitante | 0.2-0.3 | 451 | 0.244 | 0.248 |
| Visitante | 0.3-0.4 | 178 | 0.352 | 0.320 |
| Visitante | 0.4-0.5 | 465 | 0.450 | 0.508 |
| Visitante | 0.5-0.6 | 120 | 0.524 | 0.558 |
| Visitante | 0.6-0.7 | 3 | 0.610 | 0.667 |

### M6 LightGBM

| Resultado | Tramo | n | Predicha | Observada |
| --- | --- | --- | --- | --- |
| Local | 0.1-0.2 | 45 | 0.185 | 0.178 |
| Local | 0.2-0.3 | 440 | 0.251 | 0.227 |
| Local | 0.3-0.4 | 258 | 0.343 | 0.322 |
| Local | 0.4-0.5 | 324 | 0.453 | 0.432 |
| Local | 0.5-0.6 | 265 | 0.552 | 0.502 |
| Local | 0.6-0.7 | 233 | 0.650 | 0.639 |
| Local | 0.7-0.8 | 187 | 0.729 | 0.759 |
| Empate | 0.1-0.2 | 361 | 0.174 | 0.227 |
| Empate | 0.2-0.3 | 987 | 0.251 | 0.260 |
| Empate | 0.3-0.4 | 404 | 0.326 | 0.307 |
| Visitante | 0.0-0.1 | 100 | 0.090 | 0.120 |
| Visitante | 0.1-0.2 | 482 | 0.152 | 0.120 |
| Visitante | 0.2-0.3 | 411 | 0.245 | 0.260 |
| Visitante | 0.3-0.4 | 157 | 0.356 | 0.274 |
| Visitante | 0.4-0.5 | 451 | 0.452 | 0.519 |
| Visitante | 0.5-0.6 | 151 | 0.527 | 0.530 |

## Hiperparámetros y sensibilidad

Elegidos sólo con el LogLoss de los bloques de ajuste.

Quedaron en el borde de su grilla: M0 Frecuencias (strength); M1 Elo (k, home_advantage); M5 XGBoost (trees, depth, min_leaf); M6 LightGBM (trees, depth, min_leaf). El mejor valor podría estar fuera del rango declarado; la grilla no se amplió después de ver los resultados.

En M5 y M6, la profundidad y el mínimo por hoja sólo tienen dos valores: cualquiera que se elija queda en un borde.

### M0 Frecuencias: strength=300

| Hiperparámetros | n | LogLoss de ajuste | Predichos con M0 |
| --- | --- | --- | --- |
| strength=300 | 1067 | 1.06119 | 0 |
| strength=100 | 1067 | 1.06130 | 0 |
| strength=30 | 1067 | 1.06149 | 0 |
| strength=10 | 1067 | 1.06159 | 0 |
| strength=1 | 1067 | 1.06164 | 0 |

### M1 Elo: k=40, home_advantage=100

| Hiperparámetros | n | LogLoss de ajuste | Predichos con M0 |
| --- | --- | --- | --- |
| k=10, home_advantage=0 | 1067 | 1.02564 | 0 |
| k=10, home_advantage=40 | 1067 | 1.02573 | 0 |
| k=10, home_advantage=60 | 1067 | 1.02580 | 0 |
| k=10, home_advantage=80 | 1067 | 1.02589 | 0 |
| k=10, home_advantage=100 | 1067 | 1.02599 | 0 |
| k=20, home_advantage=0 | 1067 | 1.02227 | 0 |
| k=20, home_advantage=40 | 1067 | 1.02229 | 0 |
| k=20, home_advantage=60 | 1067 | 1.02234 | 0 |
| k=20, home_advantage=80 | 1067 | 1.02242 | 0 |
| k=20, home_advantage=100 | 1067 | 1.02252 | 0 |
| k=30, home_advantage=0 | 1067 | 1.02044 | 0 |
| k=30, home_advantage=40 | 1067 | 1.02039 | 0 |
| k=30, home_advantage=60 | 1067 | 1.02040 | 0 |
| k=30, home_advantage=80 | 1067 | 1.02043 | 0 |
| k=30, home_advantage=100 | 1067 | 1.02048 | 0 |
| k=40, home_advantage=0 | 1067 | 1.01968 | 0 |
| k=40, home_advantage=40 | 1067 | 1.01955 | 0 |
| k=40, home_advantage=60 | 1067 | 1.01950 | 0 |
| k=40, home_advantage=80 | 1067 | 1.01947 | 0 |
| k=40, home_advantage=100 | 1067 | 1.01945 | 0 |

### M5 XGBoost: trees=100, depth=2, min_leaf=20

| Hiperparámetros | n | LogLoss de ajuste | Predichos con M0 |
| --- | --- | --- | --- |
| trees=100, depth=2, min_leaf=60 | 1067 | 1.01795 | 0 |
| trees=100, depth=2, min_leaf=20 | 1067 | 1.01609 | 0 |
| trees=100, depth=3, min_leaf=60 | 1067 | 1.02012 | 0 |
| trees=100, depth=3, min_leaf=20 | 1067 | 1.01805 | 0 |
| trees=200, depth=2, min_leaf=60 | 1067 | 1.02681 | 0 |
| trees=200, depth=2, min_leaf=20 | 1067 | 1.03287 | 0 |
| trees=200, depth=3, min_leaf=60 | 1067 | 1.03031 | 0 |
| trees=200, depth=3, min_leaf=20 | 1067 | 1.04066 | 0 |
| trees=400, depth=2, min_leaf=60 | 1067 | 1.04009 | 0 |
| trees=400, depth=2, min_leaf=20 | 1067 | 1.05176 | 0 |
| trees=400, depth=3, min_leaf=60 | 1067 | 1.04630 | 0 |
| trees=400, depth=3, min_leaf=20 | 1067 | 1.07358 | 0 |

### M6 LightGBM: trees=100, depth=2, min_leaf=60

| Hiperparámetros | n | LogLoss de ajuste | Predichos con M0 |
| --- | --- | --- | --- |
| trees=100, depth=2, min_leaf=60 | 1067 | 1.01696 | 0 |
| trees=100, depth=2, min_leaf=20 | 1067 | 1.01704 | 0 |
| trees=100, depth=3, min_leaf=60 | 1067 | 1.02533 | 0 |
| trees=100, depth=3, min_leaf=20 | 1067 | 1.02804 | 0 |
| trees=200, depth=2, min_leaf=60 | 1067 | 1.02594 | 0 |
| trees=200, depth=2, min_leaf=20 | 1067 | 1.03337 | 0 |
| trees=200, depth=3, min_leaf=60 | 1067 | 1.04048 | 0 |
| trees=200, depth=3, min_leaf=20 | 1067 | 1.06073 | 0 |
| trees=400, depth=2, min_leaf=60 | 1067 | 1.03731 | 0 |
| trees=400, depth=2, min_leaf=20 | 1067 | 1.05764 | 0 |
| trees=400, depth=3, min_leaf=60 | 1067 | 1.06349 | 0 |
| trees=400, depth=3, min_leaf=20 | 1067 | 1.11957 | 0 |

## Avisos y fallbacks

| Modelo | Aviso | Partidos |
| --- | --- | --- |
| M5 XGBoost | missing_features | 100 |
| M6 LightGBM | missing_features | 100 |

Ningún ajuste necesitó usar M0.

## Tiempos

Los tiempos de ajuste por modelo están en [runtime.md](runtime.md), fuera del contenido con hash.

## Limitaciones

- Hay pocos partidos de entrenamiento para boosting: puede sobreajustar.
- Los hiperparámetros se eligieron con medio año (enero a junio de 2023): pueden ser inestables.
- 2023/24 ya se usó para elegir M1; volver a comparar allí favorece un poco al ganador.
- La temporada 2024/25 sigue sellada y no se evaluó.
- La comparación oficial usa probabilidades sin calibrar.
- El mínimo por hoja de XGBoost es una suma de hessianos equivalente a 20 o 60 filas al inicio del boosting, no un conteo de filas.
- La ablación es sólo informativa. «Sólo Elo» usa la `elo_diff` guardada en las features, no el K ni la ventaja local ajustados para M1.
- No es asesoramiento de apuestas.
