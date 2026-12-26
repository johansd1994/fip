# Model card: M5 XGBoost

Gradient boosting de árboles poco profundos (XGBoost) sobre las features con cobertura suficiente. Los faltantes entran como faltantes.

Versión m5-eaa25d1aef8d: no es el campeón. Esta evaluación mide y no elige.

## Validación (2023/24), n = 1752

| Grupo | n | LogLoss [IC 95 %] | Brier [IC 95 %] |
| --- | --- | --- | --- |
| Todas | 1752 | 0.9947 [0.9742; 1.0139] | 0.5931 [0.5784; 0.6068] |
| Serie A | 380 | 1.0012 [0.9630; 1.0427] | 0.5977 [0.5710; 0.6272] |
| La Liga | 380 | 0.9716 [0.9337; 1.0125] | 0.5776 [0.5497; 0.6066] |
| Premier League | 380 | 0.9724 [0.9250; 1.0231] | 0.5754 [0.5431; 0.6092] |
| Ligue 1 | 306 | 1.0500 [1.0023; 1.1035] | 0.6306 [0.5971; 0.6658] |
| Bundesliga | 306 | 0.9877 [0.9379; 1.0395] | 0.5909 [0.5550; 0.6289] |
| Con equipo nuevo en la liga | 456 | 0.9603 [0.9180; 1.0036] | 0.5718 [0.5426; 0.6023] |

## Test (2024/25), n = 1752

| Grupo | n | LogLoss [IC 95 %] | Brier [IC 95 %] |
| --- | --- | --- | --- |
| Todas | 1752 | 0.9901 [0.9687; 1.0112] | 0.5907 [0.5757; 0.6052] |
| Serie A | 380 | 0.9851 [0.9381; 1.0277] | 0.5896 [0.5564; 0.6187] |
| La Liga | 380 | 0.9797 [0.9342; 1.0273] | 0.5820 [0.5503; 0.6162] |
| Premier League | 380 | 0.9974 [0.9475; 1.0408] | 0.5960 [0.5614; 0.6266] |
| Ligue 1 | 306 | 0.9736 [0.9230; 1.0178] | 0.5777 [0.5424; 0.6085] |
| Bundesliga | 306 | 1.0169 [0.9619; 1.0680] | 0.6094 [0.5724; 0.6437] |
| Con equipo nuevo en la liga | 486 | 0.9501 [0.9145; 0.9885] | 0.5644 [0.5378; 0.5916] |

## Features

home_goals_for_avg_5, home_goals_against_avg_5, home_points_avg_5, home_matches_known, home_elo, home_rest_days, home_matches_14d, away_goals_for_avg_5, away_goals_against_avg_5, away_points_avg_5, away_matches_known, away_elo, away_rest_days, away_matches_14d, elo_diff

## Hiperparámetros

depth=2, trees=100, min_leaf=20

## Origen

- Hash del dataset con 2024/25: 13afd1087f14545aac8ca485c52081e3664161e67e958fdd7b1c0fd9ccbee36b
- Hash del esquema: 50b0afdd5183c968a838933197192cd88a80090354e318732304ded97b42674b
- Configuración congelada: 3d21f39c486189dccb544d46f7ba368535f25aefeaa2757bc2962142d4488324
- Librerías: python 3.12.10, numpy 2.5.5, scipy 1.18.1, scikit-learn 1.10.0, xgboost 3.5.0, lightgbm 4.7.0, matplotlib 3.11.2

## Fallbacks

Ningún ajuste necesitó usar M0.

## Limitaciones

- Es una sola temporada: los intervalos sólo reflejan la variación entre fechas.
- El historial se descargó después: cada resultado se da por conocido 24 horas después del inicio.
- Comparar siete modelos hace probable que alguno parezca mejor por azar.
- La comparación oficial usa probabilidades sin calibrar.
- Después de esta apertura no queda una temporada limpia: S11 y S12 sólo podrán comparar en forma exploratoria.
- No es asesoramiento de apuestas.
