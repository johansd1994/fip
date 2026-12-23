# Análisis exploratorio de datos (Sprint 03)

## Fuente y cohorte

Fuente: API-Football (plan gratuito). Observación de los datos vigentes: 2026-12-23 a 2026-12-23 (UTC). Reporte de agregados derivados; los datos originales no se redistribuyen.

| Temporada | Uso |
| --- | --- |
| 2022/23 | Entrenamiento |
| 2023/24 | Validación |
| 2024/25 | Test (sellada) |

La cohorte principal es la temporada regular de las cinco ligas; descenso y copas europeas se analizan aparte. El resultado es el de los 90 minutos. La temporada 2024/25 está sellada: de ella sólo se informan conteos, fechas, estados y datos faltantes.

## Cobertura y datos faltantes

Unidad: partidos. «Con tiros» y «Con xG» exigen el dato de ambos equipos. Un dato ausente es desconocido, no cero.

| Competición | Temporada | Grupo | Partidos | Desde | Hasta | Sin marcador | Sin estadio | Con métricas | Con tiros | Con xG | Estadísticas | Alineaciones | Eventos | Jugadores | Lesiones |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Premier League | 2022/23 | Liga regular | 380 | 2022-08-05 | 2023-05-28 | 0 | 0 | 380 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Premier League | 2023/24 | Liga regular | 380 | 2023-08-11 | 2024-05-19 | 0 | 0 | 380 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Premier League | 2024/25 | Liga regular | 380 | 2024-08-16 | 2025-05-25 | 0 | 0 | 380 | 1 | 1 | 1 | 1 | 1 | 1 | 371 |
| La Liga | 2022/23 | Liga regular | 380 | 2022-08-12 | 2023-06-04 | 0 | 0 | 380 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| La Liga | 2023/24 | Liga regular | 380 | 2023-08-11 | 2024-05-26 | 0 | 0 | 380 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| La Liga | 2024/25 | Liga regular | 380 | 2024-08-15 | 2025-05-25 | 0 | 0 | 380 | 0 | 0 | 0 | 0 | 0 | 0 | 370 |
| Serie A | 2022/23 | Liga regular | 380 | 2022-08-13 | 2023-06-04 | 0 | 0 | 380 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Serie A | 2022/23 | Descenso/desempate | 1 | 2023-06-11 | 2023-06-11 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Serie A | 2023/24 | Liga regular | 380 | 2023-08-19 | 2024-06-02 | 0 | 0 | 380 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Serie A | 2024/25 | Liga regular | 380 | 2024-08-17 | 2025-05-25 | 0 | 57 | 380 | 0 | 0 | 0 | 0 | 0 | 0 | 371 |
| Ligue 1 | 2022/23 | Liga regular | 380 | 2022-08-05 | 2023-06-03 | 0 | 0 | 380 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Ligue 1 | 2023/24 | Liga regular | 306 | 2023-08-11 | 2024-05-19 | 0 | 9 | 306 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Ligue 1 | 2023/24 | Descenso/desempate | 2 | 2024-05-30 | 2024-06-02 | 0 | 0 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Ligue 1 | 2024/25 | Liga regular | 306 | 2024-08-16 | 2025-05-17 | 0 | 17 | 306 | 0 | 0 | 0 | 0 | 0 | 0 | 296 |
| Ligue 1 | 2024/25 | Descenso/desempate | 2 | 2025-05-21 | 2025-05-29 | 0 | 0 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 2 |
| Bundesliga | 2022/23 | Liga regular | 306 | 2022-08-05 | 2023-05-27 | 0 | 0 | 306 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Bundesliga | 2022/23 | Descenso/desempate | 2 | 2023-06-01 | 2023-06-05 | 0 | 0 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Bundesliga | 2023/24 | Liga regular | 306 | 2023-08-18 | 2024-05-18 | 0 | 0 | 306 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Bundesliga | 2023/24 | Descenso/desempate | 2 | 2024-05-23 | 2024-05-27 | 0 | 0 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Bundesliga | 2024/25 | Liga regular | 306 | 2024-08-23 | 2025-05-17 | 0 | 0 | 306 | 1 | 1 | 1 | 1 | 1 | 1 | 297 |
| Bundesliga | 2024/25 | Descenso/desempate | 2 | 2025-05-22 | 2025-05-26 | 0 | 0 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 2 |
| Champions League | 2022/23 | Copa europea | 214 | 2022-06-21 | 2023-06-10 | 0 | 21 | 214 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Champions League | 2023/24 | Copa europea | 214 | 2023-06-27 | 2024-06-01 | 0 | 19 | 214 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Champions League | 2024/25 | Copa europea | 279 | 2024-07-09 | 2025-05-31 | 0 | 27 | 279 | 1 | 1 | 1 | 1 | 1 | 1 | 209 |
| Europa League | 2022/23 | Copa europea | 175 | 2022-08-04 | 2023-05-31 | 0 | 21 | 175 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Europa League | 2023/24 | Copa europea | 175 | 2023-08-08 | 2024-05-22 | 0 | 34 | 175 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Europa League | 2024/25 | Copa europea | 269 | 2024-07-11 | 2025-05-21 | 0 | 36 | 269 | 1 | 1 | 1 | 1 | 1 | 1 | 188 |

## Duplicados y calidad

| Control | Casos |
| --- | --- |
| Partidos con más de un ID del proveedor | 0 |
| Mismo local, visitante y día repetidos en una temporada | 0 |
| Partidos sin revisión vigente | 0 |
| Finalizados sin marcador a 90 minutos | 0 |
| Filas gold que difieren de silver | 0 |
| Filas en cuarentena sin resolver | 0 |
| Revisiones de mapeo abiertas | 8 |

## Estados de partido

FT: 90 minutos; AET: prórroga; PEN: penaltis.

| Competición | Temporada | Grupo | AET | FT | PEN |
| --- | --- | --- | --- | --- | --- |
| Premier League | 2022/23 | Liga regular | 0 | 380 | 0 |
| Premier League | 2023/24 | Liga regular | 0 | 380 | 0 |
| Premier League | 2024/25 | Liga regular | 0 | 380 | 0 |
| La Liga | 2022/23 | Liga regular | 0 | 380 | 0 |
| La Liga | 2023/24 | Liga regular | 0 | 380 | 0 |
| La Liga | 2024/25 | Liga regular | 0 | 380 | 0 |
| Serie A | 2022/23 | Liga regular | 0 | 380 | 0 |
| Serie A | 2022/23 | Descenso/desempate | 0 | 1 | 0 |
| Serie A | 2023/24 | Liga regular | 0 | 380 | 0 |
| Serie A | 2024/25 | Liga regular | 0 | 380 | 0 |
| Ligue 1 | 2022/23 | Liga regular | 0 | 380 | 0 |
| Ligue 1 | 2023/24 | Liga regular | 0 | 306 | 0 |
| Ligue 1 | 2023/24 | Descenso/desempate | 1 | 1 | 0 |
| Ligue 1 | 2024/25 | Liga regular | 0 | 306 | 0 |
| Ligue 1 | 2024/25 | Descenso/desempate | 1 | 1 | 0 |
| Bundesliga | 2022/23 | Liga regular | 0 | 306 | 0 |
| Bundesliga | 2022/23 | Descenso/desempate | 0 | 2 | 0 |
| Bundesliga | 2023/24 | Liga regular | 0 | 306 | 0 |
| Bundesliga | 2023/24 | Descenso/desempate | 0 | 1 | 1 |
| Bundesliga | 2024/25 | Liga regular | 0 | 306 | 0 |
| Bundesliga | 2024/25 | Descenso/desempate | 0 | 2 | 0 |
| Champions League | 2022/23 | Copa europea | 8 | 203 | 3 |
| Champions League | 2023/24 | Copa europea | 4 | 202 | 8 |
| Champions League | 2024/25 | Copa europea | 5 | 269 | 5 |
| Europa League | 2022/23 | Copa europea | 3 | 165 | 7 |
| Europa League | 2023/24 | Copa europea | 2 | 171 | 2 |
| Europa League | 2024/25 | Copa europea | 6 | 256 | 7 |

## Muestra por equipo y temporada

Partidos programados por equipo.

| Competición | Temporada | Grupo | Equipos | Mínimo | Mediana | Máximo |
| --- | --- | --- | --- | --- | --- | --- |
| Premier League | 2022/23 | Liga regular | 20 | 38 | 38 | 38 |
| Premier League | 2023/24 | Liga regular | 20 | 38 | 38 | 38 |
| Premier League | 2024/25 | Liga regular | 20 | 38 | 38 | 38 |
| La Liga | 2022/23 | Liga regular | 20 | 38 | 38 | 38 |
| La Liga | 2023/24 | Liga regular | 20 | 38 | 38 | 38 |
| La Liga | 2024/25 | Liga regular | 20 | 38 | 38 | 38 |
| Serie A | 2022/23 | Liga regular | 20 | 38 | 38 | 38 |
| Serie A | 2022/23 | Descenso/desempate | 2 | 1 | 1 | 1 |
| Serie A | 2023/24 | Liga regular | 20 | 38 | 38 | 38 |
| Serie A | 2024/25 | Liga regular | 20 | 38 | 38 | 38 |
| Ligue 1 | 2022/23 | Liga regular | 20 | 38 | 38 | 38 |
| Ligue 1 | 2023/24 | Liga regular | 18 | 34 | 34 | 34 |
| Ligue 1 | 2023/24 | Descenso/desempate | 2 | 2 | 2 | 2 |
| Ligue 1 | 2024/25 | Liga regular | 18 | 34 | 34 | 34 |
| Ligue 1 | 2024/25 | Descenso/desempate | 2 | 2 | 2 | 2 |
| Bundesliga | 2022/23 | Liga regular | 18 | 34 | 34 | 34 |
| Bundesliga | 2022/23 | Descenso/desempate | 2 | 2 | 2 | 2 |
| Bundesliga | 2023/24 | Liga regular | 18 | 34 | 34 | 34 |
| Bundesliga | 2023/24 | Descenso/desempate | 2 | 2 | 2 | 2 |
| Bundesliga | 2024/25 | Liga regular | 18 | 34 | 34 | 34 |
| Bundesliga | 2024/25 | Descenso/desempate | 2 | 2 | 2 | 2 |
| Champions League | 2022/23 | Copa europea | 78 | 1 | 6 | 14 |
| Champions League | 2023/24 | Copa europea | 78 | 1 | 6 | 14 |
| Champions League | 2024/25 | Copa europea | 81 | 2 | 6 | 17 |
| Europa League | 2022/23 | Copa europea | 57 | 2 | 6 | 15 |
| Europa League | 2023/24 | Copa europea | 57 | 2 | 6 | 14 |
| Europa League | 2024/25 | Copa europea | 76 | 2 | 5 | 18 |

## Resultados (sólo 2022/23 y 2023/24)

### Cohorte principal

Media e intervalo del 95 % por remuestreo de fechas, omitido con menos de 10 fechas; proporciones con intervalo de Wilson del 95 % (aciertos/total), que supone partidos independientes.

| Competición | Temporada | n | Goles por partido (90 min) | Local gana | Empate | Visitante gana |
| --- | --- | --- | --- | --- | --- | --- |
| Premier League | 2022/23 | 380 | 2.85 [2.67; 3.04] | 48.4% (184/380) [43.4%; 53.4%] | 22.9% (87/380) [19.0%; 27.4%] | 28.7% (109/380) [24.4%; 33.4%] |
| Premier League | 2023/24 | 380 | 3.28 [3.13; 3.44] | 46.1% (175/380) [41.1%; 51.1%] | 21.6% (82/380) [17.7%; 26.0%] | 32.4% (123/380) [27.9%; 37.2%] |
| La Liga | 2022/23 | 380 | 2.51 [2.36; 2.65] | 47.9% (182/380) [42.9%; 52.9%] | 23.4% (89/380) [19.4%; 27.9%] | 28.7% (109/380) [24.4%; 33.4%] |
| La Liga | 2023/24 | 380 | 2.64 [2.49; 2.82] | 43.9% (167/380) [39.0%; 49.0%] | 28.2% (107/380) [23.9%; 32.9%] | 27.9% (106/380) [23.6%; 32.6%] |
| Serie A | 2022/23 | 380 | 2.56 [2.40; 2.73] | 42.4% (161/380) [37.5%; 47.4%] | 26.3% (100/380) [22.1%; 31.0%] | 31.3% (119/380) [26.9%; 36.1%] |
| Serie A | 2023/24 | 380 | 2.61 [2.47; 2.77] | 41.8% (159/380) [37.0%; 46.9%] | 29.5% (112/380) [25.1%; 34.2%] | 28.7% (109/380) [24.4%; 33.4%] |
| Ligue 1 | 2022/23 | 380 | 2.81 [2.64; 2.96] | 42.9% (163/380) [38.0%; 47.9%] | 24.2% (92/380) [20.2%; 28.8%] | 32.9% (125/380) [28.4%; 37.8%] |
| Ligue 1 | 2023/24 | 306 | 2.70 [2.52; 2.88] | 39.2% (120/306) [33.9%; 44.8%] | 26.5% (81/306) [21.8%; 31.7%] | 34.3% (105/306) [29.2%; 39.8%] |
| Bundesliga | 2022/23 | 306 | 3.17 [2.96; 3.38] | 47.4% (145/306) [41.9%; 53.0%] | 24.5% (75/306) [20.0%; 29.6%] | 28.1% (86/306) [23.4%; 33.4%] |
| Bundesliga | 2023/24 | 306 | 3.22 [3.02; 3.42] | 43.8% (134/306) [38.3%; 49.4%] | 26.5% (81/306) [21.8%; 31.7%] | 29.7% (91/306) [24.9%; 35.1%] |
| Cinco ligas | 2022/23 | 1826 | 2.77 [2.69; 2.84] | 45.7% (835/1826) [43.5%; 48.0%] | 24.3% (443/1826) [22.3%; 26.3%] | 30.0% (548/1826) [28.0%; 32.2%] |
| Cinco ligas | 2023/24 | 1752 | 2.88 [2.81; 2.96] | 43.1% (755/1752) [40.8%; 45.4%] | 26.4% (463/1752) [24.4%; 28.5%] | 30.5% (534/1752) [28.4%; 32.7%] |

### Ventaja de local

| Competición | Temporada | n | Diferencia de goles local - visitante (goles por partido) | Puntos por partido del local | Puntos por partido del visitante |
| --- | --- | --- | --- | --- | --- |
| Premier League | 2022/23 | 380 | 0.42 [0.21; 0.63] | 1.68 [1.53; 1.84] | 1.09 [0.94; 1.23] |
| Premier League | 2023/24 | 380 | 0.32 [0.12; 0.52] | 1.60 [1.48; 1.72] | 1.19 [1.06; 1.31] |
| La Liga | 2022/23 | 380 | 0.40 [0.23; 0.56] | 1.67 [1.53; 1.79] | 1.09 [0.98; 1.21] |
| La Liga | 2023/24 | 380 | 0.32 [0.18; 0.48] | 1.60 [1.48; 1.73] | 1.12 [1.00; 1.24] |
| Serie A | 2022/23 | 380 | 0.26 [0.12; 0.41] | 1.53 [1.43; 1.65] | 1.20 [1.09; 1.32] |
| Serie A | 2023/24 | 380 | 0.26 [0.09; 0.43] | 1.55 [1.43; 1.68] | 1.16 [1.02; 1.28] |
| Ligue 1 | 2022/23 | 380 | 0.17 [-0.02; 0.36] | 1.53 [1.38; 1.68] | 1.23 [1.09; 1.37] |
| Ligue 1 | 2023/24 | 306 | 0.20 [0.03; 0.36] | 1.44 [1.31; 1.58] | 1.29 [1.15; 1.43] |
| Bundesliga | 2022/23 | 306 | 0.54 [0.26; 0.80] | 1.67 [1.51; 1.81] | 1.09 [0.95; 1.24] |
| Bundesliga | 2023/24 | 306 | 0.40 [0.12; 0.69] | 1.58 [1.42; 1.74] | 1.16 [1.00; 1.31] |
| Cinco ligas | 2022/23 | 1826 | 0.35 [0.26; 0.44] | 1.61 [1.55; 1.67] | 1.14 [1.08; 1.20] |
| Cinco ligas | 2023/24 | 1752 | 0.30 [0.21; 0.39] | 1.56 [1.50; 1.62] | 1.18 [1.12; 1.24] |

### Descenso y copas (aparte)

Hay eliminatorias, sedes neutrales y equipos con muy pocos partidos.

| Grupo | Temporada | n | Goles por partido (90 min) | Local gana | Empate | Visitante gana |
| --- | --- | --- | --- | --- | --- | --- |
| Descenso/desempate | 2022/23 | 3 | 3.67 | 33.3% (1/3) [6.1%; 79.2%] | 0.0% (0/3) [0.0%; 56.1%] | 66.7% (2/3) [20.8%; 93.9%] |
| Descenso/desempate | 2023/24 | 4 | 3.00 | 50.0% (2/4) [15.0%; 85.0%] | 0.0% (0/4) [0.0%; 49.0%] | 50.0% (2/4) [15.0%; 85.0%] |
| Copa europea | 2022/23 | 389 | 2.72 [2.54; 2.90] | 48.3% (188/389) [43.4%; 53.3%] | 24.2% (94/389) [20.2%; 28.7%] | 27.5% (107/389) [23.3%; 32.1%] |
| Copa europea | 2023/24 | 389 | 3.02 [2.86; 3.19] | 48.3% (188/389) [43.4%; 53.3%] | 21.6% (84/389) [17.8%; 25.9%] | 30.1% (117/389) [25.7%; 34.8%] |

### Distribución de goles frente a Poisson

Sólo descripción: no es un ajuste ni una validación de modelo.

Equipo local: n = 3578; dispersión (varianza/media) = 1.11.

| Goles | Partidos | Observado | Poisson |
| --- | --- | --- | --- |
| 0 | 786 | 22.0% | 20.7% |
| 1 | 1166 | 32.6% | 32.6% |
| 2 | 870 | 24.3% | 25.7% |
| 3 | 455 | 12.7% | 13.5% |
| 4 | 189 | 5.3% | 5.3% |
| 5 | 80 | 2.2% | 1.7% |
| 6+ | 32 | 0.9% | 0.6% |

Equipo visitante: n = 3578; dispersión (varianza/media) = 1.07.

| Goles | Partidos | Observado | Poisson |
| --- | --- | --- | --- |
| 0 | 1059 | 29.6% | 28.7% |
| 1 | 1258 | 35.2% | 35.8% |
| 2 | 785 | 21.9% | 22.4% |
| 3 | 329 | 9.2% | 9.3% |
| 4 | 101 | 2.8% | 2.9% |
| 5 | 30 | 0.8% | 0.7% |
| 6+ | 16 | 0.4% | 0.2% |

### Evolución por mes (cinco ligas, UTC)

| Mes | n | Goles por partido (90 min) | Local gana |
| --- | --- | --- | --- |
| 2022-08 | 202 | 2.87 [2.68; 3.05] | 39.6% (80/202) [33.1%; 46.5%] |
| 2022-09 | 141 | 2.67 [2.39; 2.89] | 45.4% (64/141) [37.4%; 53.6%] |
| 2022-10 | 261 | 2.87 [2.58; 3.09] | 47.5% (124/261) [41.5%; 53.6%] |
| 2022-11 | 117 | 2.84 [2.54; 3.16] | 50.4% (59/117) [41.5%; 59.3%] |
| 2022-12 | 38 | 2.74 | 34.2% (13/38) [21.2%; 50.1%] |
| 2023-01 | 190 | 2.56 [2.35; 2.78] | 40.0% (76/190) [33.3%; 47.1%] |
| 2023-02 | 208 | 2.59 [2.37; 2.81] | 47.6% (99/208) [40.9%; 54.4%] |
| 2023-03 | 151 | 2.56 [2.31; 2.88] | 43.0% (65/151) [35.4%; 51.0%] |
| 2023-04 | 260 | 2.85 [2.68; 3.01] | 46.2% (120/260) [40.2%; 52.2%] |
| 2023-05 | 228 | 2.93 [2.69; 3.21] | 53.5% (122/228) [47.0%; 59.9%] |
| 2023-06 | 30 | 2.97 | 43.3% (13/30) [27.4%; 60.8%] |
| 2023-08 | 124 | 2.97 [2.72; 3.15] | 38.7% (48/124) [30.6%; 47.5%] |
| 2023-09 | 189 | 2.96 [2.75; 3.16] | 45.5% (86/189) [38.6%; 52.6%] |
| 2023-10 | 165 | 2.88 [2.64; 3.04] | 44.2% (73/165) [36.9%; 51.9%] |
| 2023-11 | 144 | 2.74 [2.55; 2.92] | 43.1% (62/144) [35.3%; 51.2%] |
| 2023-12 | 230 | 2.61 [2.43; 2.81] | 52.6% (121/230) [46.2%; 59.0%] |
| 2024-01 | 140 | 2.76 [2.43; 3.12] | 41.4% (58/140) [33.6%; 49.7%] |
| 2024-02 | 199 | 3.01 [2.85; 3.17] | 38.2% (76/199) [31.7%; 45.1%] |
| 2024-03 | 180 | 2.82 [2.58; 3.08] | 39.4% (71/180) [32.6%; 46.7%] |
| 2024-04 | 202 | 3.00 [2.84; 3.15] | 43.1% (87/202) [36.4%; 50.0%] |
| 2024-05 | 178 | 3.10 [2.86; 3.29] | 41.0% (73/178) [34.0%; 48.4%] |
| 2024-06 | 1 | 5.00 | 0.0% (0/1) [0.0%; 79.3%] |

## Gráficas

![goals_per_match.png](goals_per_match.png)

![outcome_shares.png](outcome_shares.png)

![goal_distribution.png](goal_distribution.png)

![goals_by_month.png](goals_by_month.png)

## Limitaciones

- Tiros de ambos equipos en 4 de 6667 partidos y xG en 4: este reporte no estima su distribución.
- Las lesiones no tienen fecha de publicación: no sirven como variable prepartido.
- Los agregados de 2024/25 (goles y proporción de local, empate y visitante) se vieron una vez antes de sellar la temporada: el test ya no es completamente ciego.
- Las competiciones tienen formatos y tamaños distintos: los conteos no se comparan entre temporadas sin normalizar.
- No se compara con StatsBomb hasta disponer del mapeo (Sprint 10).
