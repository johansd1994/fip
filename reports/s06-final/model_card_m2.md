# Model card: M2 Poisson

Goles Poisson por liga: intercepto, ventaja local, ataque y defensa por equipo, con regularización ridge y olvido temporal. Las fuerzas se reajustan en cada fecha.

Versión m2-51a3e9a9f730: no es el campeón. Esta evaluación mide y no elige.

## Validación (2023/24), n = 1752

| Grupo | n | LogLoss [IC 95 %] | Brier [IC 95 %] |
| --- | --- | --- | --- |
| Todas | 1752 | 0.9880 [0.9680; 1.0068] | 0.5890 [0.5744; 0.6028] |
| Serie A | 380 | 0.9944 [0.9586; 1.0321] | 0.5936 [0.5678; 0.6202] |
| La Liga | 380 | 0.9777 [0.9419; 1.0156] | 0.5819 [0.5559; 0.6095] |
| Premier League | 380 | 0.9501 [0.9035; 0.9972] | 0.5610 [0.5280; 0.5944] |
| Ligue 1 | 306 | 1.0456 [1.0072; 1.0865] | 0.6303 [0.6026; 0.6592] |
| Bundesliga | 306 | 0.9823 [0.9231; 1.0452] | 0.5857 [0.5430; 0.6310] |
| Con equipo nuevo en la liga | 456 | 0.9609 [0.9184; 1.0039] | 0.5711 [0.5404; 0.6018] |

## Test (2024/25), n = 1752

| Grupo | n | LogLoss [IC 95 %] | Brier [IC 95 %] |
| --- | --- | --- | --- |
| Todas | 1752 | 0.9902 [0.9718; 1.0090] | 0.5902 [0.5773; 0.6034] |
| Serie A | 380 | 0.9875 [0.9479; 1.0268] | 0.5892 [0.5608; 0.6168] |
| La Liga | 380 | 0.9795 [0.9394; 1.0235] | 0.5816 [0.5537; 0.6114] |
| Premier League | 380 | 0.9865 [0.9434; 1.0267] | 0.5887 [0.5579; 0.6175] |
| Ligue 1 | 306 | 0.9718 [0.9267; 1.0096] | 0.5774 [0.5448; 0.6055] |
| Bundesliga | 306 | 1.0295 [0.9694; 1.0866] | 0.6170 [0.5766; 0.6542] |
| Con equipo nuevo en la liga | 486 | 0.9464 [0.9100; 0.9820] | 0.5598 [0.5347; 0.5854] |

## Hiperparámetros

ridge=10, half_life=180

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
