# Model card: M6 LightGBM

Gradient boosting de árboles poco profundos (LightGBM) sobre las features con cobertura suficiente. Los faltantes entran como faltantes; si una no faltó nunca en train y los árboles la usan, el partido pasa a M0.

Estado: no elegido por la regla de decisión.

## Datos

Comparación en 2023/24, n = 1752 partidos de liga a 90 minutos. Ajuste de hiperparámetros, n = 1067.

## Métricas (sin calibrar)

| Grupo | n | LogLoss [IC 95 %] | Brier [IC 95 %] |
| --- | --- | --- | --- |
| Todas | 1752 | 0.9924 [0.9712; 1.0123] | 0.5918 [0.5766; 0.6061] |
| Serie A | 380 | 0.9988 [0.9587; 1.0419] | 0.5972 [0.5697; 0.6274] |
| La Liga | 380 | 0.9681 [0.9296; 1.0103] | 0.5751 [0.5477; 0.6052] |
| Premier League | 380 | 0.9698 [0.9220; 1.0218] | 0.5740 [0.5409; 0.6100] |
| Ligue 1 | 306 | 1.0478 [0.9976; 1.1028] | 0.6296 [0.5940; 0.6666] |
| Bundesliga | 306 | 0.9873 [0.9372; 1.0405] | 0.5901 [0.5541; 0.6291] |
| Con equipo nuevo en la liga | 456 | 0.9550 [0.9128; 0.9992] | 0.5688 [0.5390; 0.6005] |

## Features

home_goals_for_avg_5, home_goals_against_avg_5, home_points_avg_5, home_matches_known, home_elo, home_rest_days, home_matches_14d, away_goals_for_avg_5, away_goals_against_avg_5, away_points_avg_5, away_matches_known, away_elo, away_rest_days, away_matches_14d, elo_diff

## Hiperparámetros

trees=100, depth=2, min_leaf=60

## Origen

- Fuente: api_football. Features pre_match-1.
- Hash del dataset: 515fd369fb5fe47ec4b8871a718e73ad8f255ab73c62d4aecbef4c4bf43ab731
- Hash del esquema: 50b0afdd5183c968a838933197192cd88a80090354e318732304ded97b42674b
- Commit: 0c0f34f85a38c7022e418320b3206a059e5d4c0e (cambios sin commit: False)
- Librerías: python 3.12.10, numpy 2.5.5, scipy 1.18.1, scikit-learn 1.10.0, xgboost 3.5.0, lightgbm 4.7.0, matplotlib 3.11.2

## Fallbacks

Ningún ajuste necesitó usar M0.

## Limitaciones

- Hay pocos partidos de entrenamiento para boosting: puede sobreajustar.
- Los hiperparámetros se eligieron con medio año (enero a junio de 2023): pueden ser inestables.
- 2023/24 ya se usó para elegir M1; volver a comparar allí favorece un poco al ganador.
- La temporada 2024/25 sigue sellada y no se evaluó.
- La comparación oficial usa probabilidades sin calibrar.
- El mínimo por hoja de XGBoost es una suma de hessianos equivalente a 20 o 60 filas al inicio del boosting, no un conteo de filas.
- La ablación es sólo informativa. «Sólo Elo» usa la `elo_diff` guardada en las features, no el K ni la ventaja local ajustados para M1.
- No es asesoramiento de apuestas.
