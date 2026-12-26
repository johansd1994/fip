# Model card: M1 Elo

Regresión logística multinomial sobre la diferencia de Elo previa al partido, con K y ventaja local ajustados.

Versión m1-51a3e9a9f730: campeón congelado. Esta evaluación mide y no elige.

## Validación (2023/24), n = 1752

| Grupo | n | LogLoss [IC 95 %] | Brier [IC 95 %] |
| --- | --- | --- | --- |
| Todas | 1752 | 0.9829 [0.9595; 1.0050] | 0.5871 [0.5705; 0.6033] |
| Serie A | 380 | 0.9947 [0.9476; 1.0461] | 0.5959 [0.5627; 0.6327] |
| La Liga | 380 | 0.9644 [0.9185; 1.0103] | 0.5754 [0.5423; 0.6084] |
| Premier League | 380 | 0.9377 [0.8853; 0.9950] | 0.5533 [0.5168; 0.5919] |
| Ligue 1 | 306 | 1.0533 [0.9967; 1.1153] | 0.6355 [0.5953; 0.6779] |
| Bundesliga | 306 | 0.9767 [0.9215; 1.0367] | 0.5841 [0.5441; 0.6264] |
| Con equipo nuevo en la liga | 456 | 0.9340 [0.8842; 0.9867] | 0.5575 [0.5223; 0.5966] |

## Test (2024/25), n = 1752

| Grupo | n | LogLoss [IC 95 %] | Brier [IC 95 %] |
| --- | --- | --- | --- |
| Todas | 1752 | 0.9879 [0.9656; 1.0102] | 0.5890 [0.5731; 0.6043] |
| Serie A | 380 | 0.9821 [0.9298; 1.0338] | 0.5886 [0.5514; 0.6233] |
| La Liga | 380 | 0.9783 [0.9264; 1.0318] | 0.5809 [0.5452; 0.6179] |
| Premier League | 380 | 0.9808 [0.9219; 1.0334] | 0.5850 [0.5442; 0.6218] |
| Ligue 1 | 306 | 0.9780 [0.9206; 1.0294] | 0.5796 [0.5399; 0.6155] |
| Bundesliga | 306 | 1.0254 [0.9567; 1.0925] | 0.6139 [0.5704; 0.6543] |
| Con equipo nuevo en la liga | 486 | 0.9374 [0.8911; 0.9889] | 0.5553 [0.5233; 0.5904] |

## Hiperparámetros

k=40, home_advantage=100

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
