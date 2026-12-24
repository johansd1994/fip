# Model card: M4 Logística

Regresión logística multinomial L2 sobre las features con cobertura suficiente, estandarizadas e imputadas con medianas de train.

Estado: no elegido por la regla de decisión.

## Datos

Comparación en 2023/24, n = 1752 partidos de liga a 90 minutos. Ajuste de hiperparámetros, n = 1067.

## Métricas (sin calibrar)

| Grupo | n | LogLoss [IC 95 %] | Brier [IC 95 %] |
| --- | --- | --- | --- |
| Todas | 1752 | 0.9865 [0.9669; 1.0048] | 0.5886 [0.5745; 0.6020] |
| Serie A | 380 | 0.9973 [0.9617; 1.0371] | 0.5979 [0.5715; 0.6257] |
| La Liga | 380 | 0.9746 [0.9358; 1.0120] | 0.5800 [0.5518; 0.6069] |
| Premier League | 380 | 0.9475 [0.9037; 0.9941] | 0.5602 [0.5300; 0.5920] |
| Ligue 1 | 306 | 1.0473 [1.0032; 1.0920] | 0.6302 [0.5985; 0.6620] |
| Bundesliga | 306 | 0.9756 [0.9267; 1.0262] | 0.5815 [0.5466; 0.6175] |
| Con equipo nuevo en la liga | 456 | 0.9462 [0.9067; 0.9873] | 0.5634 [0.5352; 0.5940] |

## Features

home_goals_for_avg_5, home_goals_against_avg_5, home_points_avg_5, home_matches_known, home_elo, home_rest_days, home_matches_14d, away_goals_for_avg_5, away_goals_against_avg_5, away_points_avg_5, away_matches_known, away_elo, away_rest_days, away_matches_14d, elo_diff

## Hiperparámetros

c=0.001

## Origen

- Fuente: api_football. Features pre_match-1.
- Hash del dataset: 515fd369fb5fe47ec4b8871a718e73ad8f255ab73c62d4aecbef4c4bf43ab731
- Hash del esquema: 50b0afdd5183c968a838933197192cd88a80090354e318732304ded97b42674b
- Commit: c630b75a8e243081712365970b1dce3d7ca49432 (cambios sin commit: False)
- Librerías: python 3.12.10, numpy 2.5.5, scipy 1.18.1, scikit-learn 1.10.0, matplotlib 3.11.2

## Fallbacks

Ningún ajuste necesitó usar M0.

## Limitaciones

- Los hiperparámetros se eligieron con medio año (enero a junio de 2023): pueden ser inestables.
- Elegir entre cinco modelos con la misma temporada favorece un poco al ganador.
- La temporada 2024/25 sigue sellada y no se evaluó.
- La comparación oficial usa probabilidades sin calibrar; la calibrada es secundaria, no corresponde a la matriz de marcadores y su temperatura usa también las predicciones con que se eligieron los hiperparámetros.
- Dixon-Coles se ajusta en dos pasos, no por verosimilitud conjunta.
- No es asesoramiento de apuestas.
