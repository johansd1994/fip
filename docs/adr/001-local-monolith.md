# ADR 001-local-monolith: Monolito modular hexagonal local

Estado: aceptada por el usuario en Sprint 00. Fecha: 2026-12-22.

## Contexto
Producto local de analítica futbolística, proyecto individual y recursos limitados.

## Decisión
Evitar complejidad distribuida; PostgreSQL Docker, API/web nativos, worker único.

## Alternativas descartadas o diferidas
Microservicios, nube y Redis/Kafka aplazados.

## Consecuencias
Procesos separados para jobs pesados y API; escalado no requerido.

## Verificación
Revisar con usuario, documentar evidencia en sprint asociado; si cambia el alcance crear ADR sucesor y actualizar diagramas.
