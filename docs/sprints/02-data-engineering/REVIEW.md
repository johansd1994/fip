# Sprint 02 — Review
Estado: EN CURSO. Primera entrega (calendarios) verificada en `football_test` el 2026-12-22; falta aplicarla a la base principal.
| Criterio | Evidencia real | Resultado |
|---|---|---|
| A02-01 | Migración 0004: upgrade, downgrade y upgrade en DB de prueba; FK, unique y check probados | PARCIAL: calendarios |
| A02-02 | Segunda ejecución sin cambios con los 21 payloads reales; un marcador corregido crea la revisión 2 y conserva la 1 (sintético) | PARCIAL: calendarios |
| A02-03 | Mismo nombre con IDs distintos no se fusiona y abre una revisión; con datos reales, 2 sedes y ningún equipo | PARCIAL: falta el mapping entre fuentes |
| A02-04 | Sobre inválido, nulos, tipos erróneos, goles negativos e IDs repetidos quedan en cuarentena y fuera de silver (sintético) | PARCIAL: calendarios |
## Implementación y cambios
Migración 0004, reglas de dominio, parser de API-Football, repositorio silver y comando `transformation.cli fixtures`.
## Pruebas y demo
- `uv run pytest -q`: 310 passed. `uv run pytest -q -m integration`: 58 passed. Ruff, Black y mypy sin errores.
- Carga real en `football_test`: 6.667 partidos y revisiones, 263 equipos, 267 nombres, 7 ligas, 21 temporadas, 264 sedes, 0 en cuarentena y 241 advertencias por partidos sin ID de sede. 2,4 segundos; la repetición no cambia nada.
- Sin probar: cambio de versión del parser que altere el resultado.
## Documentación y diseño
[DESIGN](DESIGN.md), [BACKLOG](BACKLOG.md) y [modelo de datos](../../data/02-data-model.md).
## Riesgos, deuda y acciones
- Pendiente la segunda entrega: jugadores, alineaciones, eventos, estadísticas, lesiones y coverage.
- `metadata.mapping_reviews` no tiene FK porque sus IDs apuntan a tablas distintas según `entity_type`.
- Las limitaciones están en [DESIGN](DESIGN.md).
## Aceptación
Pendiente de revisión del usuario; no se autoriza el siguiente sprint automáticamente.
