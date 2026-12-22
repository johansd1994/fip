# ADR 002-postgres-medallion: PostgreSQL medallion como única BD

Estado: aceptada por el usuario en Sprint 00. Fecha: 2026-12-22.

## Contexto
Producto local de analítica futbolística, proyecto individual y recursos limitados.

## Decisión
Schemas bronze/silver/gold/ml/metadata/graph; conservar lineage y snapshots.

## Alternativas descartadas o diferidas
Data lake externo, Neo4j, vector DB.

## Consecuencias
Más consultas SQL, sin nueva infra; medir volumen antes de particionar.

## Verificación
Revisar con usuario, documentar evidencia en sprint asociado; si cambia el alcance crear ADR sucesor y actualizar diagramas.
