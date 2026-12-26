# Evaluación final con 2024/25 (Sprint 06)

Este reporte mide y no elige: el campeón, los hiperparámetros y las features se congelaron antes de abrir la temporada. Si otro modelo resulta mejor aquí, sólo se informa.

## Regla de retiro

El campeón (M1 Elo) mejora a M0 con un intervalo que excluye el cero: se mantiene.

## Datos y protocolo

Test: n = 1752 partidos de liga de 2024/25 en bloques mensuales, reajustados con lo conocido a cada corte; los mismos para todos los modelos. Sin resultado y sin puntuar: 0. Intervalos del 95 % por remuestreo de fechas.

| Bloque | n |
| --- | --- |
| test-2024-08 | 125 |
| test-2024-09 | 174 |
| test-2024-10 | 153 |
| test-2024-11 | 167 |
| test-2024-12 | 199 |
| test-2025-01 | 185 |
| test-2025-02 | 196 |
| test-2025-03 | 165 |
| test-2025-04 | 203 |
| test-2025-05 | 185 |

| Modelo | Versión | Hiperparámetros |
| --- | --- | --- |
| M0 Frecuencias | m0-51a3e9a9f730 | strength=300 |
| M1 Elo | m1-51a3e9a9f730 | k=40, home_advantage=100 |
| M2 Poisson | m2-51a3e9a9f730 | ridge=10, half_life=180 |
| M3 Dixon-Coles | m3-51a3e9a9f730 | ridge=10, half_life=180 |
| M4 Logística | m4-51a3e9a9f730 | c=0.001 |
| M5 XGBoost | m5-eaa25d1aef8d | depth=2, trees=100, min_leaf=20 |
| M6 LightGBM | m6-eaa25d1aef8d | depth=2, trees=100, min_leaf=60 |

Configuración congelada: 3d21f39c486189dccb544d46f7ba368535f25aefeaa2757bc2962142d4488324.

## Comparación

La comparación oficial usa las probabilidades sin calibrar; la calibrada es secundaria.

| Modelo | n | LogLoss | Brier | LogLoss calibrado | Brier calibrado |
| --- | --- | --- | --- | --- | --- |
| M0 Frecuencias | 1752 | 1.0785 [1.0675; 1.0889] | 0.6535 [0.6458; 0.6609] | 1.0781 [1.0680; 1.0875] | 0.6531 [0.6461; 0.6597] |
| M1 Elo | 1752 | 0.9879 [0.9656; 1.0102] | 0.5890 [0.5731; 0.6043] | 0.9861 [0.9663; 1.0056] | 0.5881 [0.5746; 0.6014] |
| M2 Poisson | 1752 | 0.9902 [0.9718; 1.0090] | 0.5902 [0.5773; 0.6034] | 0.9893 [0.9696; 1.0098] | 0.5897 [0.5759; 0.6038] |
| M3 Dixon-Coles | 1752 | 0.9903 [0.9724; 1.0081] | 0.5906 [0.5780; 0.6030] | 0.9889 [0.9696; 1.0085] | 0.5897 [0.5761; 0.6034] |
| M4 Logística | 1752 | 0.9886 [0.9689; 1.0085] | 0.5896 [0.5757; 0.6033] | 0.9888 [0.9666; 1.0112] | 0.5895 [0.5739; 0.6047] |
| M5 XGBoost | 1752 | 0.9901 [0.9687; 1.0112] | 0.5907 [0.5757; 0.6052] | 0.9906 [0.9701; 1.0109] | 0.5910 [0.5765; 0.6050] |
| M6 LightGBM | 1752 | 0.9904 [0.9684; 1.0116] | 0.5907 [0.5756; 0.6053] | 0.9906 [0.9697; 1.0109] | 0.5909 [0.5763; 0.6050] |

![LogLoss](log_loss.png)

## Diferencias pareadas

Partido a partido; un valor negativo es mejor que la referencia.

| Modelo | n | Diferencia de LogLoss con M1 [IC 95 %] |
| --- | --- | --- |
| M0 Frecuencias | 1752 | 0.0907 [0.0712; 0.1081] |
| M2 Poisson | 1752 | 0.0023 [-0.0068; 0.0107] |
| M3 Dixon-Coles | 1752 | 0.0025 [-0.0067; 0.0114] |
| M4 Logística | 1752 | 0.0007 [-0.0051; 0.0068] |
| M5 XGBoost | 1752 | 0.0023 [-0.0048; 0.0095] |
| M6 LightGBM | 1752 | 0.0026 [-0.0045; 0.0096] |

### Campeón frente a M0: -0.0907 [-0.1081; -0.0712] (n = 1752)

## Por liga y equipos nuevos

### M0 Frecuencias

| Grupo | n | LogLoss [IC 95 %] | Brier [IC 95 %] |
| --- | --- | --- | --- |
| Todas | 1752 | 1.0785 [1.0675; 1.0889] | 0.6535 [0.6458; 0.6609] |
| Serie A | 380 | 1.0908 [1.0720; 1.1095] | 0.6614 [0.6486; 0.6747] |
| La Liga | 380 | 1.0709 [1.0474; 1.0952] | 0.6476 [0.6306; 0.6648] |
| Premier League | 380 | 1.0834 [1.0579; 1.1088] | 0.6574 [0.6400; 0.6752] |
| Ligue 1 | 306 | 1.0515 [1.0294; 1.0739] | 0.6355 [0.6204; 0.6503] |
| Bundesliga | 306 | 1.0937 [1.0636; 1.1206] | 0.6644 [0.6438; 0.6841] |
| Con equipo nuevo en la liga | 486 | 1.0696 [1.0515; 1.0885] | 0.6478 [0.6352; 0.6605] |

### M1 Elo

| Grupo | n | LogLoss [IC 95 %] | Brier [IC 95 %] |
| --- | --- | --- | --- |
| Todas | 1752 | 0.9879 [0.9656; 1.0102] | 0.5890 [0.5731; 0.6043] |
| Serie A | 380 | 0.9821 [0.9298; 1.0338] | 0.5886 [0.5514; 0.6233] |
| La Liga | 380 | 0.9783 [0.9264; 1.0318] | 0.5809 [0.5452; 0.6179] |
| Premier League | 380 | 0.9808 [0.9219; 1.0334] | 0.5850 [0.5442; 0.6218] |
| Ligue 1 | 306 | 0.9780 [0.9206; 1.0294] | 0.5796 [0.5399; 0.6155] |
| Bundesliga | 306 | 1.0254 [0.9567; 1.0925] | 0.6139 [0.5704; 0.6543] |
| Con equipo nuevo en la liga | 486 | 0.9374 [0.8911; 0.9889] | 0.5553 [0.5233; 0.5904] |

### M2 Poisson

| Grupo | n | LogLoss [IC 95 %] | Brier [IC 95 %] |
| --- | --- | --- | --- |
| Todas | 1752 | 0.9902 [0.9718; 1.0090] | 0.5902 [0.5773; 0.6034] |
| Serie A | 380 | 0.9875 [0.9479; 1.0268] | 0.5892 [0.5608; 0.6168] |
| La Liga | 380 | 0.9795 [0.9394; 1.0235] | 0.5816 [0.5537; 0.6114] |
| Premier League | 380 | 0.9865 [0.9434; 1.0267] | 0.5887 [0.5579; 0.6175] |
| Ligue 1 | 306 | 0.9718 [0.9267; 1.0096] | 0.5774 [0.5448; 0.6055] |
| Bundesliga | 306 | 1.0295 [0.9694; 1.0866] | 0.6170 [0.5766; 0.6542] |
| Con equipo nuevo en la liga | 486 | 0.9464 [0.9100; 0.9820] | 0.5598 [0.5347; 0.5854] |

### M3 Dixon-Coles

| Grupo | n | LogLoss [IC 95 %] | Brier [IC 95 %] |
| --- | --- | --- | --- |
| Todas | 1752 | 0.9903 [0.9724; 1.0081] | 0.5906 [0.5780; 0.6030] |
| Serie A | 380 | 0.9842 [0.9480; 1.0210] | 0.5881 [0.5619; 0.6143] |
| La Liga | 380 | 0.9801 [0.9396; 1.0241] | 0.5819 [0.5541; 0.6117] |
| Premier League | 380 | 0.9861 [0.9441; 1.0252] | 0.5886 [0.5585; 0.6165] |
| Ligue 1 | 306 | 0.9767 [0.9332; 1.0136] | 0.5805 [0.5492; 0.6073] |
| Bundesliga | 306 | 1.0297 [0.9734; 1.0836] | 0.6172 [0.5800; 0.6519] |
| Con equipo nuevo en la liga | 486 | 0.9479 [0.9129; 0.9833] | 0.5609 [0.5364; 0.5860] |

### M4 Logística

| Grupo | n | LogLoss [IC 95 %] | Brier [IC 95 %] |
| --- | --- | --- | --- |
| Todas | 1752 | 0.9886 [0.9689; 1.0085] | 0.5896 [0.5757; 0.6033] |
| Serie A | 380 | 0.9807 [0.9376; 1.0222] | 0.5866 [0.5550; 0.6161] |
| La Liga | 380 | 0.9770 [0.9343; 1.0241] | 0.5802 [0.5512; 0.6119] |
| Premier League | 380 | 0.9905 [0.9401; 1.0354] | 0.5925 [0.5578; 0.6236] |
| Ligue 1 | 306 | 0.9796 [0.9319; 1.0218] | 0.5815 [0.5473; 0.6112] |
| Bundesliga | 306 | 1.0193 [0.9637; 1.0751] | 0.6094 [0.5736; 0.6439] |
| Con equipo nuevo en la liga | 486 | 0.9410 [0.8995; 0.9845] | 0.5581 [0.5289; 0.5879] |

### M5 XGBoost

| Grupo | n | LogLoss [IC 95 %] | Brier [IC 95 %] |
| --- | --- | --- | --- |
| Todas | 1752 | 0.9901 [0.9687; 1.0112] | 0.5907 [0.5757; 0.6052] |
| Serie A | 380 | 0.9851 [0.9381; 1.0277] | 0.5896 [0.5564; 0.6187] |
| La Liga | 380 | 0.9797 [0.9342; 1.0273] | 0.5820 [0.5503; 0.6162] |
| Premier League | 380 | 0.9974 [0.9475; 1.0408] | 0.5960 [0.5614; 0.6266] |
| Ligue 1 | 306 | 0.9736 [0.9230; 1.0178] | 0.5777 [0.5424; 0.6085] |
| Bundesliga | 306 | 1.0169 [0.9619; 1.0680] | 0.6094 [0.5724; 0.6437] |
| Con equipo nuevo en la liga | 486 | 0.9501 [0.9145; 0.9885] | 0.5644 [0.5378; 0.5916] |

### M6 LightGBM

| Grupo | n | LogLoss [IC 95 %] | Brier [IC 95 %] |
| --- | --- | --- | --- |
| Todas | 1752 | 0.9904 [0.9684; 1.0116] | 0.5907 [0.5756; 0.6053] |
| Serie A | 380 | 0.9862 [0.9384; 1.0294] | 0.5903 [0.5559; 0.6209] |
| La Liga | 380 | 0.9782 [0.9318; 1.0272] | 0.5811 [0.5487; 0.6162] |
| Premier League | 380 | 0.9982 [0.9492; 1.0422] | 0.5967 [0.5624; 0.6287] |
| Ligue 1 | 306 | 0.9707 [0.9191; 1.0170] | 0.5751 [0.5391; 0.6074] |
| Bundesliga | 306 | 1.0209 [0.9640; 1.0742] | 0.6115 [0.5745; 0.6471] |
| Con equipo nuevo en la liga | 486 | 0.9478 [0.9098; 0.9868] | 0.5624 [0.5349; 0.5909] |

## Goles

| Modelo | n (goles de un equipo) | MAE | RMSE | Desviación de Poisson |
| --- | --- | --- | --- | --- |
| M0 Frecuencias | 3504 | 0.9813 [0.9569; 1.0074] | 1.2278 [1.1935; 1.2647] | 1.2092 [1.1636; 1.2571] |
| M2 Poisson | 3504 | 0.9096 [0.8851; 0.9337] | 1.1517 [1.1192; 1.1835] | 1.0877 [1.0462; 1.1281] |
| M3 Dixon-Coles | 3504 | 0.9096 [0.8851; 0.9337] | 1.1517 [1.1192; 1.1835] | 1.0877 [1.0462; 1.1281] |

## Frente a 2023/24

Las cifras de 2023/24 salen de los mismos bloques de las evaluaciones originales.

| Modelo | n 2023/24 | LogLoss 2023/24 | n 2024/25 | LogLoss | Cambio |
| --- | --- | --- | --- | --- | --- |
| M0 Frecuencias | 1752 | 1.0772 [1.0641; 1.0885] | 1752 | 1.0785 [1.0675; 1.0889] | +0.0013 |
| M1 Elo | 1752 | 0.9829 [0.9595; 1.0050] | 1752 | 0.9879 [0.9656; 1.0102] | +0.0050 |
| M2 Poisson | 1752 | 0.9880 [0.9680; 1.0068] | 1752 | 0.9902 [0.9718; 1.0090] | +0.0022 |
| M3 Dixon-Coles | 1752 | 0.9870 [0.9676; 1.0055] | 1752 | 0.9903 [0.9724; 1.0081] | +0.0033 |
| M4 Logística | 1752 | 0.9865 [0.9669; 1.0048] | 1752 | 0.9886 [0.9689; 1.0085] | +0.0021 |
| M5 XGBoost | 1752 | 0.9947 [0.9742; 1.0139] | 1752 | 0.9901 [0.9687; 1.0112] | -0.0045 |
| M6 LightGBM | 1752 | 0.9924 [0.9712; 1.0123] | 1752 | 0.9904 [0.9684; 1.0116] | -0.0020 |

## Calibración

![Curvas de calibración](calibration.png)

### M0 Frecuencias

| Resultado | Tramo | n | Predicha | Observada |
| --- | --- | --- | --- | --- |
| Local | 0.4-0.5 | 1752 | 0.442 | 0.420 |
| Empate | 0.2-0.3 | 1752 | 0.254 | 0.250 |
| Visitante | 0.2-0.3 | 730 | 0.292 | 0.318 |
| Visitante | 0.3-0.4 | 1022 | 0.312 | 0.339 |

### M1 Elo

| Resultado | Tramo | n | Predicha | Observada |
| --- | --- | --- | --- | --- |
| Local | 0.0-0.1 | 53 | 0.073 | 0.094 |
| Local | 0.1-0.2 | 172 | 0.157 | 0.174 |
| Local | 0.2-0.3 | 260 | 0.247 | 0.219 |
| Local | 0.3-0.4 | 267 | 0.350 | 0.356 |
| Local | 0.4-0.5 | 284 | 0.451 | 0.426 |
| Local | 0.5-0.6 | 277 | 0.547 | 0.491 |
| Local | 0.6-0.7 | 241 | 0.648 | 0.622 |
| Local | 0.7-0.8 | 160 | 0.744 | 0.694 |
| Local | 0.8-0.9 | 36 | 0.835 | 0.806 |
| Local | 0.9-1.0 | 2 | 0.908 | 1.000 |
| Empate | 0.0-0.1 | 4 | 0.087 | 0.000 |
| Empate | 0.1-0.2 | 222 | 0.172 | 0.198 |
| Empate | 0.2-0.3 | 1526 | 0.256 | 0.258 |
| Visitante | 0.0-0.1 | 230 | 0.066 | 0.091 |
| Visitante | 0.1-0.2 | 366 | 0.149 | 0.164 |
| Visitante | 0.2-0.3 | 337 | 0.247 | 0.297 |
| Visitante | 0.3-0.4 | 267 | 0.349 | 0.341 |
| Visitante | 0.4-0.5 | 207 | 0.447 | 0.473 |
| Visitante | 0.5-0.6 | 193 | 0.547 | 0.585 |
| Visitante | 0.6-0.7 | 95 | 0.643 | 0.600 |
| Visitante | 0.7-0.8 | 45 | 0.743 | 0.622 |
| Visitante | 0.8-0.9 | 12 | 0.822 | 0.833 |

### M2 Poisson

| Resultado | Tramo | n | Predicha | Observada |
| --- | --- | --- | --- | --- |
| Local | 0.0-0.1 | 8 | 0.082 | 0.000 |
| Local | 0.1-0.2 | 73 | 0.166 | 0.096 |
| Local | 0.2-0.3 | 286 | 0.254 | 0.220 |
| Local | 0.3-0.4 | 376 | 0.352 | 0.285 |
| Local | 0.4-0.5 | 444 | 0.448 | 0.475 |
| Local | 0.5-0.6 | 290 | 0.546 | 0.507 |
| Local | 0.6-0.7 | 185 | 0.643 | 0.686 |
| Local | 0.7-0.8 | 76 | 0.743 | 0.842 |
| Local | 0.8-0.9 | 14 | 0.841 | 0.714 |
| Empate | 0.0-0.1 | 8 | 0.089 | 0.125 |
| Empate | 0.1-0.2 | 241 | 0.172 | 0.162 |
| Empate | 0.2-0.3 | 1449 | 0.246 | 0.264 |
| Empate | 0.3-0.4 | 54 | 0.312 | 0.296 |
| Visitante | 0.0-0.1 | 47 | 0.078 | 0.085 |
| Visitante | 0.1-0.2 | 289 | 0.157 | 0.118 |
| Visitante | 0.2-0.3 | 487 | 0.252 | 0.232 |
| Visitante | 0.3-0.4 | 418 | 0.345 | 0.349 |
| Visitante | 0.4-0.5 | 281 | 0.447 | 0.491 |
| Visitante | 0.5-0.6 | 170 | 0.543 | 0.571 |
| Visitante | 0.6-0.7 | 44 | 0.644 | 0.750 |
| Visitante | 0.7-0.8 | 15 | 0.747 | 0.800 |
| Visitante | 0.8-0.9 | 1 | 0.851 | 1.000 |

### M3 Dixon-Coles

| Resultado | Tramo | n | Predicha | Observada |
| --- | --- | --- | --- | --- |
| Local | 0.0-0.1 | 8 | 0.080 | 0.000 |
| Local | 0.1-0.2 | 92 | 0.166 | 0.087 |
| Local | 0.2-0.3 | 301 | 0.254 | 0.236 |
| Local | 0.3-0.4 | 381 | 0.353 | 0.310 |
| Local | 0.4-0.5 | 434 | 0.447 | 0.468 |
| Local | 0.5-0.6 | 276 | 0.545 | 0.529 |
| Local | 0.6-0.7 | 173 | 0.641 | 0.676 |
| Local | 0.7-0.8 | 75 | 0.742 | 0.853 |
| Local | 0.8-0.9 | 12 | 0.845 | 0.750 |
| Empate | 0.0-0.1 | 6 | 0.092 | 0.167 |
| Empate | 0.1-0.2 | 162 | 0.170 | 0.148 |
| Empate | 0.2-0.3 | 1385 | 0.254 | 0.258 |
| Empate | 0.3-0.4 | 199 | 0.314 | 0.276 |
| Visitante | 0.0-0.1 | 55 | 0.078 | 0.091 |
| Visitante | 0.1-0.2 | 319 | 0.157 | 0.122 |
| Visitante | 0.2-0.3 | 491 | 0.252 | 0.248 |
| Visitante | 0.3-0.4 | 401 | 0.345 | 0.364 |
| Visitante | 0.4-0.5 | 274 | 0.446 | 0.489 |
| Visitante | 0.5-0.6 | 154 | 0.540 | 0.571 |
| Visitante | 0.6-0.7 | 42 | 0.639 | 0.738 |
| Visitante | 0.7-0.8 | 15 | 0.744 | 0.800 |
| Visitante | 0.8-0.9 | 1 | 0.853 | 1.000 |

### M4 Logística

| Resultado | Tramo | n | Predicha | Observada |
| --- | --- | --- | --- | --- |
| Local | 0.0-0.1 | 16 | 0.086 | 0.000 |
| Local | 0.1-0.2 | 131 | 0.158 | 0.145 |
| Local | 0.2-0.3 | 319 | 0.251 | 0.223 |
| Local | 0.3-0.4 | 351 | 0.353 | 0.368 |
| Local | 0.4-0.5 | 345 | 0.449 | 0.429 |
| Local | 0.5-0.6 | 267 | 0.547 | 0.528 |
| Local | 0.6-0.7 | 214 | 0.648 | 0.682 |
| Local | 0.7-0.8 | 92 | 0.735 | 0.739 |
| Local | 0.8-0.9 | 17 | 0.836 | 0.824 |
| Empate | 0.1-0.2 | 134 | 0.174 | 0.164 |
| Empate | 0.2-0.3 | 1360 | 0.262 | 0.249 |
| Empate | 0.3-0.4 | 258 | 0.313 | 0.298 |
| Visitante | 0.0-0.1 | 119 | 0.075 | 0.118 |
| Visitante | 0.1-0.2 | 380 | 0.149 | 0.129 |
| Visitante | 0.2-0.3 | 414 | 0.251 | 0.287 |
| Visitante | 0.3-0.4 | 326 | 0.344 | 0.325 |
| Visitante | 0.4-0.5 | 269 | 0.448 | 0.528 |
| Visitante | 0.5-0.6 | 161 | 0.540 | 0.584 |
| Visitante | 0.6-0.7 | 64 | 0.648 | 0.609 |
| Visitante | 0.7-0.8 | 19 | 0.730 | 0.789 |

### M5 XGBoost

| Resultado | Tramo | n | Predicha | Observada |
| --- | --- | --- | --- | --- |
| Local | 0.1-0.2 | 115 | 0.177 | 0.113 |
| Local | 0.2-0.3 | 406 | 0.247 | 0.222 |
| Local | 0.3-0.4 | 253 | 0.346 | 0.375 |
| Local | 0.4-0.5 | 315 | 0.454 | 0.413 |
| Local | 0.5-0.6 | 271 | 0.545 | 0.520 |
| Local | 0.6-0.7 | 310 | 0.659 | 0.665 |
| Local | 0.7-0.8 | 82 | 0.719 | 0.744 |
| Empate | 0.1-0.2 | 109 | 0.184 | 0.202 |
| Empate | 0.2-0.3 | 1460 | 0.254 | 0.251 |
| Empate | 0.3-0.4 | 183 | 0.314 | 0.273 |
| Visitante | 0.0-0.1 | 85 | 0.092 | 0.047 |
| Visitante | 0.1-0.2 | 456 | 0.135 | 0.156 |
| Visitante | 0.2-0.3 | 385 | 0.243 | 0.286 |
| Visitante | 0.3-0.4 | 197 | 0.343 | 0.305 |
| Visitante | 0.4-0.5 | 347 | 0.453 | 0.481 |
| Visitante | 0.5-0.6 | 264 | 0.538 | 0.580 |
| Visitante | 0.6-0.7 | 18 | 0.620 | 0.722 |

### M6 LightGBM

| Resultado | Tramo | n | Predicha | Observada |
| --- | --- | --- | --- | --- |
| Local | 0.1-0.2 | 116 | 0.182 | 0.112 |
| Local | 0.2-0.3 | 425 | 0.243 | 0.231 |
| Local | 0.3-0.4 | 251 | 0.345 | 0.367 |
| Local | 0.4-0.5 | 306 | 0.455 | 0.428 |
| Local | 0.5-0.6 | 245 | 0.549 | 0.510 |
| Local | 0.6-0.7 | 304 | 0.665 | 0.658 |
| Local | 0.7-0.8 | 105 | 0.716 | 0.733 |
| Empate | 0.1-0.2 | 144 | 0.188 | 0.229 |
| Empate | 0.2-0.3 | 1411 | 0.254 | 0.248 |
| Empate | 0.3-0.4 | 197 | 0.318 | 0.279 |
| Visitante | 0.0-0.1 | 142 | 0.094 | 0.120 |
| Visitante | 0.1-0.2 | 428 | 0.139 | 0.145 |
| Visitante | 0.2-0.3 | 359 | 0.244 | 0.298 |
| Visitante | 0.3-0.4 | 185 | 0.345 | 0.286 |
| Visitante | 0.4-0.5 | 318 | 0.450 | 0.465 |
| Visitante | 0.5-0.6 | 305 | 0.544 | 0.587 |
| Visitante | 0.6-0.7 | 15 | 0.616 | 0.800 |

## Cobertura de features

Partidos con resultado y valor presente. La lista de features es la de las temporadas abiertas: 2024/25 no la cambia.

| Feature | En los modelos | 2022/23 | 2023/24 | 2024/25 |
| --- | --- | --- | --- | --- |
| home_goals_for_avg_5 | sí | 86.6% | 98.2% | 99.0% |
| home_goals_for_avg_10 | no | 73.1% | 96.3% | 97.9% |
| home_goals_against_avg_5 | sí | 86.6% | 98.2% | 99.0% |
| home_goals_against_avg_10 | no | 73.1% | 96.3% | 97.9% |
| home_points_avg_5 | sí | 86.6% | 98.2% | 99.0% |
| home_points_avg_10 | no | 73.1% | 96.3% | 97.9% |
| home_venue_points_avg_5 | no | 73.2% | 96.3% | 97.7% |
| home_matches_known | sí | 100.0% | 100.0% | 100.0% |
| home_elo | sí | 100.0% | 100.0% | 100.0% |
| home_rest_days | sí | 94.6% | 97.3% | 97.3% |
| home_matches_14d | sí | 100.0% | 100.0% | 100.0% |
| away_goals_for_avg_5 | sí | 86.6% | 98.1% | 98.7% |
| away_goals_for_avg_10 | no | 73.2% | 96.2% | 97.5% |
| away_goals_against_avg_5 | sí | 86.6% | 98.1% | 98.7% |
| away_goals_against_avg_10 | no | 73.2% | 96.2% | 97.5% |
| away_points_avg_5 | sí | 86.6% | 98.1% | 98.7% |
| away_points_avg_10 | no | 73.2% | 96.2% | 97.5% |
| away_venue_points_avg_5 | no | 73.2% | 96.3% | 97.7% |
| away_matches_known | sí | 100.0% | 100.0% | 100.0% |
| away_elo | sí | 100.0% | 100.0% | 100.0% |
| away_rest_days | sí | 94.7% | 97.3% | 97.3% |
| away_matches_14d | sí | 100.0% | 100.0% | 100.0% |
| elo_diff | sí | 100.0% | 100.0% | 100.0% |

## Avisos y fallbacks

| Modelo | Aviso | Partidos |
| --- | --- | --- |
| M4 Logística | imputed_features | 81 |
| M5 XGBoost | missing_features | 81 |
| M6 LightGBM | missing_features | 81 |

Ningún ajuste necesitó usar M0.

## Aperturas de la temporada

Aperturas: 1 (configuraciones distintas y repeticiones justificadas, hasta ésta). Repetir una configuración también queda registrado, en [openings.md](openings.md).

| Nº | Fecha (UTC) | Motivo | Motivo de repetición |
| --- | --- | --- | --- |
| 1 | 2026-12-24 | Evaluación final del Sprint 06 con la configuración congelada | - |

## Exposición previa (S03)

Al diseñar S03 se consultaron las medias de goles y la proporción de local, empate y visitante de 2024/25 por competición, y en S02 los puntos de tres equipos de Premier League. Ninguna decisión se tomó con esos datos, pero el test no es completamente ciego.

## Limitaciones

- Es una sola temporada: los intervalos sólo reflejan la variación entre fechas.
- El historial se descargó después: cada resultado se da por conocido 24 horas después del inicio.
- Comparar siete modelos hace probable que alguno parezca mejor por azar.
- La comparación oficial usa probabilidades sin calibrar.
- Después de esta apertura no queda una temporada limpia: S11 y S12 sólo podrán comparar en forma exploratoria.
- No es asesoramiento de apuestas.
