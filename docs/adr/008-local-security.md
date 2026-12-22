# ADR 008-local-security: Local-only y secretos

Estado: aceptada por el usuario en Sprint 00. Fecha: 2026-12-22.

## Contexto
Producto local de analítica futbolística, proyecto individual y recursos limitados.

## Decisión
Bind 127.0.0.1, CORS, .env ignorado, sin auth pública; datos autorizados.

## Alternativas descartadas o diferidas
Publicar app en LAN/internet.

## Consecuencias
Si se comparte, reevaluar auth/políticas y exposición.

## Verificación
Revisar con usuario, documentar evidencia en sprint asociado; si cambia el alcance crear ADR sucesor y actualizar diagramas.
