# Model card: M2 Poisson

Goles Poisson por liga: intercepto, ventaja local, ataque y defensa por equipo, con regularización ridge y olvido temporal. Las fuerzas se reajustan en cada fecha.

Estado: no elegido por la regla de decisión.

## Datos

Comparación en 2023/24, n = 1752 partidos de liga a 90 minutos. Ajuste de hiperparámetros, n = 1067.

## Métricas (sin calibrar)

| Grupo | n | LogLoss [IC 95 %] | Brier [IC 95 %] |
| --- | --- | --- | --- |
| Todas | 1752 | 0.9880 [0.9680; 1.0068] | 0.5890 [0.5744; 0.6028] |
| Serie A | 380 | 0.9944 [0.9586; 1.0321] | 0.5936 [0.5678; 0.6202] |
| La Liga | 380 | 0.9777 [0.9419; 1.0156] | 0.5819 [0.5559; 0.6095] |
| Premier League | 380 | 0.9501 [0.9035; 0.9972] | 0.5610 [0.5280; 0.5944] |
| Ligue 1 | 306 | 1.0456 [1.0072; 1.0865] | 0.6303 [0.6026; 0.6592] |
| Bundesliga | 306 | 0.9823 [0.9231; 1.0452] | 0.5857 [0.5430; 0.6310] |
| Con equipo nuevo en la liga | 456 | 0.9609 [0.9184; 1.0039] | 0.5711 [0.5404; 0.6018] |

## Goles

| Modelo | n (goles de un equipo) | MAE | RMSE | Desviación de Poisson |
| --- | --- | --- | --- | --- |
| M2 Poisson | 3504 | 0.9177 [0.8957; 0.9415] | 1.1649 [1.1340; 1.1966] | 1.0970 [1.0572; 1.1384] |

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
