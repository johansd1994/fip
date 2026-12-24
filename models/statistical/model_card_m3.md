# Model card: M3 Dixon-Coles

Las intensidades de M2 más el ajuste Dixon-Coles de marcadores bajos. El ajuste es en dos pasos: rho se estima con las intensidades fijas.

Estado: no elegido por la regla de decisión.

## Datos

Comparación en 2023/24, n = 1752 partidos de liga a 90 minutos. Ajuste de hiperparámetros, n = 1067.

## Métricas (sin calibrar)

| Grupo | n | LogLoss [IC 95 %] | Brier [IC 95 %] |
| --- | --- | --- | --- |
| Todas | 1752 | 0.9870 [0.9676; 1.0055] | 0.5887 [0.5748; 0.6022] |
| Serie A | 380 | 0.9931 [0.9574; 1.0303] | 0.5929 [0.5679; 0.6194] |
| La Liga | 380 | 0.9792 [0.9434; 1.0168] | 0.5829 [0.5571; 0.6102] |
| Premier League | 380 | 0.9491 [0.9012; 0.9992] | 0.5602 [0.5270; 0.5949] |
| Ligue 1 | 306 | 1.0466 [1.0101; 1.0850] | 0.6314 [0.6060; 0.6580] |
| Bundesliga | 306 | 0.9768 [0.9207; 1.0350] | 0.5835 [0.5432; 0.6255] |
| Con equipo nuevo en la liga | 456 | 0.9604 [0.9187; 1.0021] | 0.5712 [0.5414; 0.6013] |

## Goles

| Modelo | n (goles de un equipo) | MAE | RMSE | Desviación de Poisson |
| --- | --- | --- | --- | --- |
| M3 Dixon-Coles | 3504 | 0.9177 [0.8957; 0.9415] | 1.1649 [1.1340; 1.1966] | 1.0970 [1.0572; 1.1384] |

## Hiperparámetros

ridge=10, half_life=180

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
