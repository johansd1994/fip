# Model card: M1 Elo

Regresión logística multinomial sobre la diferencia de Elo previa al partido, con K y ventaja local ajustados.

Estado: elegido por la regla de decisión.

## Datos

Comparación en 2023/24, n = 1752 partidos de liga a 90 minutos. Ajuste de hiperparámetros, n = 1067.

## Métricas (sin calibrar)

| Grupo | n | LogLoss [IC 95 %] | Brier [IC 95 %] |
| --- | --- | --- | --- |
| Todas | 1752 | 0.9829 [0.9595; 1.0050] | 0.5871 [0.5705; 0.6033] |
| Serie A | 380 | 0.9947 [0.9476; 1.0461] | 0.5959 [0.5627; 0.6327] |
| La Liga | 380 | 0.9644 [0.9185; 1.0103] | 0.5754 [0.5423; 0.6084] |
| Premier League | 380 | 0.9377 [0.8853; 0.9950] | 0.5533 [0.5168; 0.5919] |
| Ligue 1 | 306 | 1.0533 [0.9967; 1.1153] | 0.6355 [0.5953; 0.6779] |
| Bundesliga | 306 | 0.9767 [0.9215; 1.0367] | 0.5841 [0.5441; 0.6264] |
| Con equipo nuevo en la liga | 456 | 0.9340 [0.8842; 0.9867] | 0.5575 [0.5223; 0.5966] |

## Hiperparámetros

k=40, home_advantage=100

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
