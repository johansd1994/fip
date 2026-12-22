# ADR 004-ml-temporal: ML reproducible point-in-time

Estado: aceptada por el usuario en Sprint 00. Fecha: 2026-12-22.

## Contexto
Producto local de analítica futbolística, proyecto individual y recursos limitados.

## Decisión
Walk-forward, cohort comparable, labels regulación, model registry y promotion manual.

## Alternativas descartadas o diferidas
Random split o LLM.

## Consecuencias
Menos fuga y comparabilidad; requiere availability histórica.

## Verificación
Revisar con usuario, documentar evidencia en sprint asociado; si cambia el alcance crear ADR sucesor y actualizar diagramas.
