# Graph Intelligence

## Tipos y representación
A) Passing network dirigido por equipo-partido: nodo jugador (alineación, posición media si válida), arista A→B por pase completo con receptor y mismo equipo; peso conteo. Excluir auto-pases/unknown receiver con contadores. Coordenadas StatsBomb según frame y orientación documentada (120×80 en origen, confirmar spec); visual pitch normalizado, no tracking.

B) Grafo agregado por equipo/ventana histórica: sumar pesos por pares, normalizar por minutos/partidos si compara equipos. Snapshot por as_of, ventana, versión, fuente; no incluir el partido objetivo ni pases de minutos posteriores. C) Grafo heterogéneo jugadores/equipos/competiciones/fixtures/transfers con relaciones temporales typed; opcional para embeddings.

```mermaid
flowchart LR
  E[Silver events + lineups] --> V[Filtro as-of y validación de receptor]
  V --> G[Directed weighted graph]
  G --> S[(Graph snapshots / nodes / edges)]
  S --> M[NetworkX metrics]
  M --> F[Gold graph features]
  M --> UI[Graph Lab]
  S --> B[Node2Vec / GNN]
  F --> ML[ML tabular]
  B --> ML
```

## Métricas y decisiones
| Métrica | Definición/interpretación |
|---|---|
| in/out degree y strength | pares distintos / suma pesos entrantes o salientes |
| PageRank | red dirigida ponderada por frecuencia, damping 0.85 propuesto |
| Betweenness | shortest paths con distancia 1/weight (positiva), no tratar count como distancia |
| Density | aristas dirigidas / n(n-1), sin autoloops |
| Clustering/Louvain | proyección no dirigida sumando ambos sentidos, ponderado; seed y resolution registrados |
| Entropía | Shannon de salidas por jugador, normalización por grado; null si no hay pases |
| Robustness | cambio en conectividad fuerte/débil, tamaño del componente mayor y volumen representado al eliminar nodo; no estima sustituto ni efecto causal |

## Diseño de prueba
Toy graph con 3 jugadores A→B=2, B→C=3, A→C=1: n=3, m=3, densidad dirigida 0.5, strength out A=3, peso total 6; al retirar B quedan A→C=1 (16.7% volumen histórico) y 2 nodos. Validar grafo vacío, aislados, múltiples eventos, receptor faltante, aristas dirigidas y snapshots consistentes. No usar posiciones inventadas en partido real. Mostrar umbral de visualización sin alterar métricas calculadas a menos que se indique.

## Integración con ML
S10 metrics reproducibles y sensibilidad; S11 agregación de snapshots previos y features de centralidad de jugadores ausentes si join/availability válido, Node2Vec fit sólo train (transductivo; OOV = fallback/unknown no usar grafo futuro); S12 GNN GCN/GAT/GraphSAGE como comparador, pooling por team graph y concatenación de contexto local/visitante, salida softmax H/D/A y opcional head goles. Temporal GNN sólo si secuencia suficiente y split temporal seguro.
- Nodo features previas (posición, minutos, métricas); arista count normalizado, no label del partido a predecir. Graph pooling y separación equipos. Dataset por fixture con graph windows y time split.
- CPU-first, presupuesto experimento acordado; deps PyTorch Geometric en spike; guardar versiones y hashes. Ablación: tabular base → + graph metrics → + embeddings → GNN, exactamente misma muestra, splits y presupuesto de tuning. Si no gana, conservar baseline.
- API-Football no expone passing network granular en vivo según diseño; mostrar sólo graph histórico con fecha; no confundir live ni 360 selectivo con tracking continuo.
