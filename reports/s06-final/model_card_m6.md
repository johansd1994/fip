# Model card: M6 LightGBM

Gradient boosting de árboles poco profundos (LightGBM) sobre las features con cobertura suficiente. Los faltantes entran como faltantes; si una no faltó nunca en train y los árboles la usan, el partido pasa a M0.

Versión m6-eaa25d1aef8d: no es el campeón. Esta evaluación mide y no elige.

## Validación (2023/24), n = 1752

| Grupo | n | LogLoss [IC 95 %] | Brier [IC 95 %] |
| --- | --- | --- | --- |
| Todas | 1752 | 0.9924 [0.9712; 1.0123] | 0.5918 [0.5766; 0.6061] |
| Serie A | 380 | 0.9988 [0.9587; 1.0419] | 0.5972 [0.5697; 0.6274] |
| La Liga | 380 | 0.9681 [0.9296; 1.0103] | 0.5751 [0.5477; 0.6052] |
| Premier League | 380 | 0.9698 [0.9220; 1.0218] | 0.5740 [0.5409; 0.6100] |
| Ligue 1 | 306 | 1.0478 [0.9976; 1.1028] | 0.6296 [0.5940; 0.6666] |
| Bundesliga | 306 | 0.9873 [0.9372; 1.0405] | 0.5901 [0.5541; 0.6291] |
| Con equipo nuevo en la liga | 456 | 0.9550 [0.9128; 0.9992] | 0.5688 [0.5390; 0.6005] |

## Test (2024/25), n = 1752

| Grupo | n | LogLoss [IC 95 %] | Brier [IC 95 %] |
| --- | --- | --- | --- |
| Todas | 1752 | 0.9904 [0.9684; 1.0116] | 0.5907 [0.5756; 0.6053] |
| Serie A | 380 | 0.9862 [0.9384; 1.0294] | 0.5903 [0.5559; 0.6209] |
| La Liga | 380 | 0.9782 [0.9318; 1.0272] | 0.5811 [0.5487; 0.6162] |
| Premier League | 380 | 0.9982 [0.9492; 1.0422] | 0.5967 [0.5624; 0.6287] |
| Ligue 1 | 306 | 0.9707 [0.9191; 1.0170] | 0.5751 [0.5391; 0.6074] |
| Bundesliga | 306 | 1.0209 [0.9640; 1.0742] | 0.6115 [0.5745; 0.6471] |
| Con equipo nuevo en la liga | 486 | 0.9478 [0.9098; 0.9868] | 0.5624 [0.5349; 0.5909] |

## Features

home_goals_for_avg_5, home_goals_against_avg_5, home_points_avg_5, home_matches_known, home_elo, home_rest_days, home_matches_14d, away_goals_for_avg_5, away_goals_against_avg_5, away_points_avg_5, away_matches_known, away_elo, away_rest_days, away_matches_14d, elo_diff

## Hiperparámetros

depth=2, trees=100, min_leaf=60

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
