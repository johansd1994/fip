# Model card: M5 XGBoost

Gradient boosting de árboles poco profundos (XGBoost) sobre las features con cobertura suficiente. Los faltantes entran como faltantes.

Estado: no elegido por la regla de decisión.

## Datos

Comparación en 2023/24, n = 1752 partidos de liga a 90 minutos. Ajuste de hiperparámetros, n = 1067.

## Métricas (sin calibrar)

| Grupo | n | LogLoss [IC 95 %] | Brier [IC 95 %] |
| --- | --- | --- | --- |
| Todas | 1752 | 0.9947 [0.9742; 1.0139] | 0.5931 [0.5784; 0.6068] |
| Serie A | 380 | 1.0012 [0.9630; 1.0427] | 0.5977 [0.5710; 0.6272] |
| La Liga | 380 | 0.9716 [0.9337; 1.0125] | 0.5776 [0.5497; 0.6066] |
| Premier League | 380 | 0.9724 [0.9250; 1.0231] | 0.5754 [0.5431; 0.6092] |
| Ligue 1 | 306 | 1.0500 [1.0023; 1.1035] | 0.6306 [0.5971; 0.6658] |
| Bundesliga | 306 | 0.9877 [0.9379; 1.0395] | 0.5909 [0.5550; 0.6289] |
| Con equipo nuevo en la liga | 456 | 0.9603 [0.9180; 1.0036] | 0.5718 [0.5426; 0.6023] |

## Features

home_goals_for_avg_5, home_goals_against_avg_5, home_points_avg_5, home_matches_known, home_elo, home_rest_days, home_matches_14d, away_goals_for_avg_5, away_goals_against_avg_5, away_points_avg_5, away_matches_known, away_elo, away_rest_days, away_matches_14d, elo_diff

## Hiperparámetros

trees=100, depth=2, min_leaf=20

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
