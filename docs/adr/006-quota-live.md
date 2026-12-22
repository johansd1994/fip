# ADR 006-quota-live: Cuota y live best effort

Estado: aceptada por el usuario en Sprint 00. Fecha: 2026-12-22.

## Contexto
Producto local de analítica futbolística, proyecto individual y recursos limitados.

## Decisión
Scheduler único con presupuesto persistente; poll agregado configurable, UI stale.

## Alternativas descartadas o diferidas
Consulta por cliente o polling 15s constante.

## Consecuencias
Actualización no instantánea y limitada a cobertura real.

## Verificación
Revisar con usuario, documentar evidencia en sprint asociado; si cambia el alcance crear ADR sucesor y actualizar diagramas.
