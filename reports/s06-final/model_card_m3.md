# Model card: M3 Dixon-Coles

Las intensidades de M2 más el ajuste Dixon-Coles de marcadores bajos. El ajuste es en dos pasos: rho se estima con las intensidades fijas.

Versión m3-51a3e9a9f730: no es el campeón. Esta evaluación mide y no elige.

## Validación (2023/24), n = 1752

| Grupo | n | LogLoss [IC 95 %] | Brier [IC 95 %] |
| --- | --- | --- | --- |
| Todas | 1752 | 0.9870 [0.9676; 1.0055] | 0.5887 [0.5748; 0.6022] |
| Serie A | 380 | 0.9931 [0.9574; 1.0303] | 0.5929 [0.5679; 0.6194] |
| La Liga | 380 | 0.9792 [0.9434; 1.0168] | 0.5829 [0.5571; 0.6102] |
| Premier League | 380 | 0.9491 [0.9012; 0.9992] | 0.5602 [0.5270; 0.5949] |
| Ligue 1 | 306 | 1.0466 [1.0101; 1.0850] | 0.6314 [0.6060; 0.6580] |
| Bundesliga | 306 | 0.9768 [0.9207; 1.0350] | 0.5835 [0.5432; 0.6255] |
| Con equipo nuevo en la liga | 456 | 0.9604 [0.9187; 1.0021] | 0.5712 [0.5414; 0.6013] |

## Test (2024/25), n = 1752

| Grupo | n | LogLoss [IC 95 %] | Brier [IC 95 %] |
| --- | --- | --- | --- |
| Todas | 1752 | 0.9903 [0.9724; 1.0081] | 0.5906 [0.5780; 0.6030] |
| Serie A | 380 | 0.9842 [0.9480; 1.0210] | 0.5881 [0.5619; 0.6143] |
| La Liga | 380 | 0.9801 [0.9396; 1.0241] | 0.5819 [0.5541; 0.6117] |
| Premier League | 380 | 0.9861 [0.9441; 1.0252] | 0.5886 [0.5585; 0.6165] |
| Ligue 1 | 306 | 0.9767 [0.9332; 1.0136] | 0.5805 [0.5492; 0.6073] |
| Bundesliga | 306 | 1.0297 [0.9734; 1.0836] | 0.6172 [0.5800; 0.6519] |
| Con equipo nuevo en la liga | 486 | 0.9479 [0.9129; 0.9833] | 0.5609 [0.5364; 0.5860] |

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
