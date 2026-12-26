# Model card: M4 Logística

Regresión logística multinomial L2 sobre las features con cobertura suficiente, estandarizadas e imputadas con medianas de train.

Versión m4-51a3e9a9f730: no es el campeón. Esta evaluación mide y no elige.

## Validación (2023/24), n = 1752

| Grupo | n | LogLoss [IC 95 %] | Brier [IC 95 %] |
| --- | --- | --- | --- |
| Todas | 1752 | 0.9865 [0.9669; 1.0048] | 0.5886 [0.5745; 0.6020] |
| Serie A | 380 | 0.9973 [0.9617; 1.0371] | 0.5979 [0.5715; 0.6257] |
| La Liga | 380 | 0.9746 [0.9358; 1.0120] | 0.5800 [0.5518; 0.6069] |
| Premier League | 380 | 0.9475 [0.9037; 0.9941] | 0.5602 [0.5300; 0.5920] |
| Ligue 1 | 306 | 1.0473 [1.0032; 1.0920] | 0.6302 [0.5985; 0.6620] |
| Bundesliga | 306 | 0.9756 [0.9267; 1.0262] | 0.5815 [0.5466; 0.6175] |
| Con equipo nuevo en la liga | 456 | 0.9462 [0.9067; 0.9873] | 0.5634 [0.5352; 0.5940] |

## Test (2024/25), n = 1752

| Grupo | n | LogLoss [IC 95 %] | Brier [IC 95 %] |
| --- | --- | --- | --- |
| Todas | 1752 | 0.9886 [0.9689; 1.0085] | 0.5896 [0.5757; 0.6033] |
| Serie A | 380 | 0.9807 [0.9376; 1.0222] | 0.5866 [0.5550; 0.6161] |
| La Liga | 380 | 0.9770 [0.9343; 1.0241] | 0.5802 [0.5512; 0.6119] |
| Premier League | 380 | 0.9905 [0.9401; 1.0354] | 0.5925 [0.5578; 0.6236] |
| Ligue 1 | 306 | 0.9796 [0.9319; 1.0218] | 0.5815 [0.5473; 0.6112] |
| Bundesliga | 306 | 1.0193 [0.9637; 1.0751] | 0.6094 [0.5736; 0.6439] |
| Con equipo nuevo en la liga | 486 | 0.9410 [0.8995; 0.9845] | 0.5581 [0.5289; 0.5879] |

## Features

home_goals_for_avg_5, home_goals_against_avg_5, home_points_avg_5, home_matches_known, home_elo, home_rest_days, home_matches_14d, away_goals_for_avg_5, away_goals_against_avg_5, away_points_avg_5, away_matches_known, away_elo, away_rest_days, away_matches_14d, elo_diff

## Hiperparámetros

c=0.001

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
