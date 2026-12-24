# Modelos estadísticos de referencia (Sprint 05)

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

La comparación oficial usa las probabilidades sin calibrar.

| Modelo | n | LogLoss | Brier | LogLoss calibrado | Brier calibrado |
| --- | --- | --- | --- | --- | --- |
| M0 Frecuencias | 1752 | 1.0772 [1.0641; 1.0885] | 0.6520 [0.6428; 0.6599] | 1.0775 [1.0643; 1.0890] | 0.6522 [0.6429; 0.6602] |
| M1 Elo | 1752 | 0.9829 [0.9595; 1.0050] | 0.5871 [0.5705; 0.6033] | 0.9840 [0.9640; 1.0028] | 0.5876 [0.5733; 0.6010] |
| M2 Poisson | 1752 | 0.9880 [0.9680; 1.0068] | 0.5890 [0.5744; 0.6028] | 0.9875 [0.9664; 1.0072] | 0.5888 [0.5735; 0.6031] |
| M3 Dixon-Coles | 1752 | 0.9870 [0.9676; 1.0055] | 0.5887 [0.5748; 0.6022] | 0.9862 [0.9658; 1.0058] | 0.5883 [0.5735; 0.6022] |
| M4 Logística | 1752 | 0.9865 [0.9669; 1.0048] | 0.5886 [0.5745; 0.6020] | 0.9850 [0.9627; 1.0063] | 0.5878 [0.5718; 0.6031] |

![LogLoss](log_loss.png)

## Regla de decisión

Un modelo reemplaza al elegido sólo si su LogLoss es menor y el intervalo de la diferencia, partido a partido, excluye el cero.

| Candidato | Frente a | Diferencia de LogLoss [IC 95 %] | Decisión |
| --- | --- | --- | --- |
| M1 Elo | M0 Frecuencias | -0.0943 [-0.1132; -0.0754] | mejora concluyente: el IC 95 % excluye el cero |
| M2 Poisson | M1 Elo | 0.0051 [-0.0027; 0.0136] | no mejora el LogLoss |
| M3 Dixon-Coles | M1 Elo | 0.0042 [-0.0043; 0.0130] | no mejora el LogLoss |
| M4 Logística | M1 Elo | 0.0037 [-0.0043; 0.0113] | no mejora el LogLoss |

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

### M2 Poisson

| Grupo | n | LogLoss [IC 95 %] | Brier [IC 95 %] |
| --- | --- | --- | --- |
| Todas | 1752 | 0.9880 [0.9680; 1.0068] | 0.5890 [0.5744; 0.6028] |
| Serie A | 380 | 0.9944 [0.9586; 1.0321] | 0.5936 [0.5678; 0.6202] |
| La Liga | 380 | 0.9777 [0.9419; 1.0156] | 0.5819 [0.5559; 0.6095] |
| Premier League | 380 | 0.9501 [0.9035; 0.9972] | 0.5610 [0.5280; 0.5944] |
| Ligue 1 | 306 | 1.0456 [1.0072; 1.0865] | 0.6303 [0.6026; 0.6592] |
| Bundesliga | 306 | 0.9823 [0.9231; 1.0452] | 0.5857 [0.5430; 0.6310] |
| Con equipo nuevo en la liga | 456 | 0.9609 [0.9184; 1.0039] | 0.5711 [0.5404; 0.6018] |

### M3 Dixon-Coles

| Grupo | n | LogLoss [IC 95 %] | Brier [IC 95 %] |
| --- | --- | --- | --- |
| Todas | 1752 | 0.9870 [0.9676; 1.0055] | 0.5887 [0.5748; 0.6022] |
| Serie A | 380 | 0.9931 [0.9574; 1.0303] | 0.5929 [0.5679; 0.6194] |
| La Liga | 380 | 0.9792 [0.9434; 1.0168] | 0.5829 [0.5571; 0.6102] |
| Premier League | 380 | 0.9491 [0.9012; 0.9992] | 0.5602 [0.5270; 0.5949] |
| Ligue 1 | 306 | 1.0466 [1.0101; 1.0850] | 0.6314 [0.6060; 0.6580] |
| Bundesliga | 306 | 0.9768 [0.9207; 1.0350] | 0.5835 [0.5432; 0.6255] |
| Con equipo nuevo en la liga | 456 | 0.9604 [0.9187; 1.0021] | 0.5712 [0.5414; 0.6013] |

### M4 Logística

| Grupo | n | LogLoss [IC 95 %] | Brier [IC 95 %] |
| --- | --- | --- | --- |
| Todas | 1752 | 0.9865 [0.9669; 1.0048] | 0.5886 [0.5745; 0.6020] |
| Serie A | 380 | 0.9973 [0.9617; 1.0371] | 0.5979 [0.5715; 0.6257] |
| La Liga | 380 | 0.9746 [0.9358; 1.0120] | 0.5800 [0.5518; 0.6069] |
| Premier League | 380 | 0.9475 [0.9037; 0.9941] | 0.5602 [0.5300; 0.5920] |
| Ligue 1 | 306 | 1.0473 [1.0032; 1.0920] | 0.6302 [0.5985; 0.6620] |
| Bundesliga | 306 | 0.9756 [0.9267; 1.0262] | 0.5815 [0.5466; 0.6175] |
| Con equipo nuevo en la liga | 456 | 0.9462 [0.9067; 0.9873] | 0.5634 [0.5352; 0.5940] |

## Goles

| Modelo | n (goles de un equipo) | MAE | RMSE | Desviación de Poisson |
| --- | --- | --- | --- | --- |
| M0 Frecuencias | 3504 | 0.9937 [0.9718; 1.0171] | 1.2460 [1.2138; 1.2814] | 1.2273 [1.1826; 1.2719] |
| M2 Poisson | 3504 | 0.9177 [0.8957; 0.9415] | 1.1649 [1.1340; 1.1966] | 1.0970 [1.0572; 1.1384] |
| M3 Dixon-Coles | 3504 | 0.9177 [0.8957; 0.9415] | 1.1649 [1.1340; 1.1966] | 1.0970 [1.0572; 1.1384] |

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

### M2 Poisson

| Resultado | Tramo | n | Predicha | Observada |
| --- | --- | --- | --- | --- |
| Local | 0.0-0.1 | 3 | 0.088 | 0.333 |
| Local | 0.1-0.2 | 54 | 0.172 | 0.111 |
| Local | 0.2-0.3 | 235 | 0.257 | 0.179 |
| Local | 0.3-0.4 | 353 | 0.352 | 0.280 |
| Local | 0.4-0.5 | 501 | 0.449 | 0.437 |
| Local | 0.5-0.6 | 305 | 0.547 | 0.561 |
| Local | 0.6-0.7 | 196 | 0.643 | 0.699 |
| Local | 0.7-0.8 | 80 | 0.740 | 0.738 |
| Local | 0.8-0.9 | 25 | 0.831 | 0.840 |
| Empate | 0.0-0.1 | 8 | 0.090 | 0.000 |
| Empate | 0.1-0.2 | 243 | 0.171 | 0.189 |
| Empate | 0.2-0.3 | 1448 | 0.249 | 0.275 |
| Empate | 0.3-0.4 | 53 | 0.312 | 0.358 |
| Visitante | 0.0-0.1 | 59 | 0.076 | 0.034 |
| Visitante | 0.1-0.2 | 312 | 0.157 | 0.087 |
| Visitante | 0.2-0.3 | 540 | 0.252 | 0.217 |
| Visitante | 0.3-0.4 | 433 | 0.345 | 0.367 |
| Visitante | 0.4-0.5 | 257 | 0.449 | 0.518 |
| Visitante | 0.5-0.6 | 111 | 0.544 | 0.613 |
| Visitante | 0.6-0.7 | 36 | 0.639 | 0.694 |
| Visitante | 0.7-0.8 | 3 | 0.755 | 0.667 |
| Visitante | 0.8-0.9 | 1 | 0.804 | 1.000 |

### M3 Dixon-Coles

| Resultado | Tramo | n | Predicha | Observada |
| --- | --- | --- | --- | --- |
| Local | 0.0-0.1 | 2 | 0.082 | 0.500 |
| Local | 0.1-0.2 | 58 | 0.171 | 0.103 |
| Local | 0.2-0.3 | 249 | 0.256 | 0.185 |
| Local | 0.3-0.4 | 366 | 0.354 | 0.292 |
| Local | 0.4-0.5 | 489 | 0.449 | 0.442 |
| Local | 0.5-0.6 | 297 | 0.547 | 0.559 |
| Local | 0.6-0.7 | 184 | 0.642 | 0.712 |
| Local | 0.7-0.8 | 82 | 0.737 | 0.744 |
| Local | 0.8-0.9 | 25 | 0.830 | 0.840 |
| Empate | 0.0-0.1 | 6 | 0.084 | 0.000 |
| Empate | 0.1-0.2 | 220 | 0.170 | 0.195 |
| Empate | 0.2-0.3 | 1348 | 0.252 | 0.273 |
| Empate | 0.3-0.4 | 178 | 0.316 | 0.292 |
| Visitante | 0.0-0.1 | 67 | 0.077 | 0.030 |
| Visitante | 0.1-0.2 | 328 | 0.158 | 0.107 |
| Visitante | 0.2-0.3 | 546 | 0.252 | 0.229 |
| Visitante | 0.3-0.4 | 411 | 0.345 | 0.355 |
| Visitante | 0.4-0.5 | 252 | 0.447 | 0.520 |
| Visitante | 0.5-0.6 | 108 | 0.543 | 0.611 |
| Visitante | 0.6-0.7 | 36 | 0.639 | 0.722 |
| Visitante | 0.7-0.8 | 3 | 0.753 | 0.667 |
| Visitante | 0.8-0.9 | 1 | 0.805 | 1.000 |

### M4 Logística

| Resultado | Tramo | n | Predicha | Observada |
| --- | --- | --- | --- | --- |
| Local | 0.0-0.1 | 1 | 0.077 | 0.000 |
| Local | 0.1-0.2 | 69 | 0.168 | 0.101 |
| Local | 0.2-0.3 | 235 | 0.256 | 0.217 |
| Local | 0.3-0.4 | 365 | 0.353 | 0.279 |
| Local | 0.4-0.5 | 420 | 0.449 | 0.433 |
| Local | 0.5-0.6 | 361 | 0.547 | 0.540 |
| Local | 0.6-0.7 | 201 | 0.646 | 0.706 |
| Local | 0.7-0.8 | 87 | 0.740 | 0.736 |
| Local | 0.8-0.9 | 13 | 0.819 | 0.923 |
| Empate | 0.1-0.2 | 173 | 0.171 | 0.156 |
| Empate | 0.2-0.3 | 1413 | 0.256 | 0.271 |
| Empate | 0.3-0.4 | 166 | 0.313 | 0.319 |
| Visitante | 0.0-0.1 | 61 | 0.077 | 0.033 |
| Visitante | 0.1-0.2 | 381 | 0.155 | 0.123 |
| Visitante | 0.2-0.3 | 538 | 0.250 | 0.221 |
| Visitante | 0.3-0.4 | 401 | 0.347 | 0.382 |
| Visitante | 0.4-0.5 | 241 | 0.445 | 0.527 |
| Visitante | 0.5-0.6 | 106 | 0.538 | 0.623 |
| Visitante | 0.6-0.7 | 22 | 0.629 | 0.818 |
| Visitante | 0.7-0.8 | 2 | 0.713 | 1.000 |

## Hiperparámetros y sensibilidad

Elegidos sólo con el LogLoss de los bloques de ajuste. M3 usa los de M2.

Quedaron en el borde de su grilla: M0 Frecuencias (strength); M1 Elo (k, home_advantage); M2 Poisson (ridge); M4 Logística (c). El mejor valor podría estar fuera del rango declarado; la grilla no se amplió después de ver los resultados.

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

### M2 Poisson: ridge=10, half_life=180

| Hiperparámetros | n | LogLoss de ajuste | Predichos con M0 |
| --- | --- | --- | --- |
| ridge=10, half_life=730 | 1067 | 1.00509 | 0 |
| ridge=10, half_life=365 | 1067 | 1.00449 | 0 |
| ridge=10, half_life=180 | 1067 | 1.00411 | 0 |
| ridge=10, half_life=90 | 1067 | 1.00596 | 0 |
| ridge=3, half_life=730 | 1067 | 1.01118 | 0 |
| ridge=3, half_life=365 | 1067 | 1.01027 | 0 |
| ridge=3, half_life=180 | 1067 | 1.00910 | 0 |
| ridge=3, half_life=90 | 1067 | 1.00919 | 0 |
| ridge=1, half_life=730 | 1067 | 1.01541 | 0 |
| ridge=1, half_life=365 | 1067 | 1.01474 | 0 |
| ridge=1, half_life=180 | 1067 | 1.01410 | 0 |
| ridge=1, half_life=90 | 1067 | 1.01549 | 0 |

### M3 Dixon-Coles: ridge=10, half_life=180

| Hiperparámetros | n | LogLoss de ajuste | Predichos con M0 |
| --- | --- | --- | --- |
| ridge=10, half_life=180 | 1067 | 1.00366 | 0 |

### M4 Logística: c=0.001

| Hiperparámetros | n | LogLoss de ajuste | Predichos con M0 |
| --- | --- | --- | --- |
| c=0.001 | 1067 | 1.01303 | 0 |
| c=0.01 | 1067 | 1.01609 | 0 |
| c=0.1 | 1067 | 1.03164 | 0 |
| c=1 | 1067 | 1.03749 | 0 |
| c=10 | 1067 | 1.03871 | 0 |

## Avisos y fallbacks

| Modelo | Aviso | Partidos |
| --- | --- | --- |
| M4 Logística | imputed_features | 100 |

Ningún ajuste necesitó usar M0.

## Limitaciones

- Los hiperparámetros se eligieron con medio año (enero a junio de 2023): pueden ser inestables.
- Elegir entre cinco modelos con la misma temporada favorece un poco al ganador.
- La temporada 2024/25 sigue sellada y no se evaluó.
- La comparación oficial usa probabilidades sin calibrar; la calibrada es secundaria, no corresponde a la matriz de marcadores y su temperatura usa también las predicciones con que se eligieron los hiperparámetros.
- Dixon-Coles se ajusta en dos pasos, no por verosimilitud conjunta.
- No es asesoramiento de apuestas.
