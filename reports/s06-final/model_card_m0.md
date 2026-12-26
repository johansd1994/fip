# Model card: M0 Frecuencias

Proporción previa de local, empate y visitante de cada liga, suavizada hacia el promedio de las ligas. Es la referencia.

Versión m0-51a3e9a9f730: no es el campeón. Esta evaluación mide y no elige.

## Validación (2023/24), n = 1752

| Grupo | n | LogLoss [IC 95 %] | Brier [IC 95 %] |
| --- | --- | --- | --- |
| Todas | 1752 | 1.0772 [1.0641; 1.0885] | 0.6520 [0.6428; 0.6599] |
| Serie A | 380 | 1.0861 [1.0669; 1.1081] | 0.6578 [0.6444; 0.6728] |
| La Liga | 380 | 1.0792 [1.0523; 1.1085] | 0.6527 [0.6333; 0.6739] |
| Premier League | 380 | 1.0558 [1.0276; 1.0844] | 0.6381 [0.6187; 0.6577] |
| Ligue 1 | 306 | 1.0911 [1.0677; 1.1155] | 0.6619 [0.6460; 0.6783] |
| Bundesliga | 306 | 1.0763 [1.0409; 1.1115] | 0.6512 [0.6265; 0.6761] |
| Con equipo nuevo en la liga | 456 | 1.0781 [1.0546; 1.1019] | 0.6528 [0.6362; 0.6695] |

## Test (2024/25), n = 1752

| Grupo | n | LogLoss [IC 95 %] | Brier [IC 95 %] |
| --- | --- | --- | --- |
| Todas | 1752 | 1.0785 [1.0675; 1.0889] | 0.6535 [0.6458; 0.6609] |
| Serie A | 380 | 1.0908 [1.0720; 1.1095] | 0.6614 [0.6486; 0.6747] |
| La Liga | 380 | 1.0709 [1.0474; 1.0952] | 0.6476 [0.6306; 0.6648] |
| Premier League | 380 | 1.0834 [1.0579; 1.1088] | 0.6574 [0.6400; 0.6752] |
| Ligue 1 | 306 | 1.0515 [1.0294; 1.0739] | 0.6355 [0.6204; 0.6503] |
| Bundesliga | 306 | 1.0937 [1.0636; 1.1206] | 0.6644 [0.6438; 0.6841] |
| Con equipo nuevo en la liga | 486 | 1.0696 [1.0515; 1.0885] | 0.6478 [0.6352; 0.6605] |

## Hiperparámetros

strength=300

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
