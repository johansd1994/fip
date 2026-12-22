# ADR 005-graph: Graph Intelligence progresiva

Estado: aceptada por el usuario en Sprint 00. Fecha: 2026-12-22.

## Contexto
Producto local de analítica futbolística, proyecto individual y recursos limitados.

## Decisión
NetworkX → features → embeddings → GNN CPU-first; persistencia relacional.

## Alternativas descartadas o diferidas
GNN desde inicio o graph DB.

## Consecuencias
Validar valor marginal, no prometer redes en vivo.

## Verificación
Revisar con usuario, documentar evidencia en sprint asociado; si cambia el alcance crear ADR sucesor y actualizar diagramas.
