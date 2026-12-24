# Model card: M0 Frecuencias

Proporción previa de local, empate y visitante de cada liga, suavizada hacia el promedio de las ligas. Es la referencia.

Estado: no elegido por la regla de decisión.

## Datos

Comparación en 2023/24, n = 1752 partidos de liga a 90 minutos. Ajuste de hiperparámetros, n = 1067.

## Métricas (sin calibrar)

| Grupo | n | LogLoss [IC 95 %] | Brier [IC 95 %] |
| --- | --- | --- | --- |
| Todas | 1752 | 1.0772 [1.0641; 1.0885] | 0.6520 [0.6428; 0.6599] |
| Serie A | 380 | 1.0861 [1.0669; 1.1081] | 0.6578 [0.6444; 0.6728] |
| La Liga | 380 | 1.0792 [1.0523; 1.1085] | 0.6527 [0.6333; 0.6739] |
| Premier League | 380 | 1.0558 [1.0276; 1.0844] | 0.6381 [0.6187; 0.6577] |
| Ligue 1 | 306 | 1.0911 [1.0677; 1.1155] | 0.6619 [0.6460; 0.6783] |
| Bundesliga | 306 | 1.0763 [1.0409; 1.1115] | 0.6512 [0.6265; 0.6761] |
| Con equipo nuevo en la liga | 456 | 1.0781 [1.0546; 1.1019] | 0.6528 [0.6362; 0.6695] |

## Goles

| Modelo | n (goles de un equipo) | MAE | RMSE | Desviación de Poisson |
| --- | --- | --- | --- | --- |
| M0 Frecuencias | 3504 | 0.9937 [0.9718; 1.0171] | 1.2460 [1.2138; 1.2814] | 1.2273 [1.1826; 1.2719] |

## Hiperparámetros

strength=300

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
