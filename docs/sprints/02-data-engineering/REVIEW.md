# Sprint 02 — Review
Estado: EN CURSO. Primera entrega (calendarios) aplicada a la base principal el 2026-12-22: 6.667 partidos, 0 en cuarentena. La tabla de Premier League 2024/25 calculada desde silver da 84, 74 y 71 puntos a los tres primeros.
| Criterio | Evidencia real | Resultado |
|---|---|---|
| A02-01 | Migraciones 0004 y 0005: upgrade, downgrade y upgrade en DB de prueba; FK, unique y check probados | PASS en DB de prueba |
| A02-02 | Segunda ejecución sin cambios con los 44 payloads reales; un marcador corregido crea la revisión 2 y conserva la 1; una foto corregida reemplaza la vigente y conserva la anterior (sintético) | PASS |
| A02-03 | Mismo nombre con IDs distintos no se fusiona y abre una revisión; con datos reales, 2 sedes, 6 pares de jugadores y ningún equipo | PARCIAL: falta el mapping entre fuentes |
| A02-04 | Sobre inválido, nulos, tipos erróneos, goles negativos e IDs repetidos quedan en cuarentena y fuera de silver (sintético) | PASS |
## Implementación y cambios
Migraciones 0004 y 0005, reglas de dominio, parsers de API-Football, repositorios silver, importación local de lesiones y detalle, y comando `transformation.cli`.
## Pruebas y demo
- `uv run pytest -q`: 355 passed. `uv run pytest -q -m integration`: 89 passed. Ruff, Black y mypy sin errores.
- Carga real en `football_test`: 6.667 partidos y revisiones, 263 equipos, 267 nombres, 7 ligas, 21 temporadas, 264 sedes, 0 en cuarentena y 241 advertencias por partidos sin ID de sede. 2,4 segundos; la repetición no cambia nada.
- Segunda entrega en `football_test`: 44 payloads, 16.955 ausencias, 2.723 jugadores, 68 eventos, 170 filas de alineación, 136 estadísticas de equipo y 5.270 de jugador; 0 en cuarentena. 9,9 segundos; la repetición no cambia nada.
- Sin probar: cambio de versión del parser que altere el resultado.
## Documentación y diseño
[DESIGN](DESIGN.md), [BACKLOG](BACKLOG.md) y [modelo de datos](../../data/02-data-model.md).
## Riesgos, deuda y acciones
- Pendientes T02-03 (mapping entre fuentes) y T02-04 (DQ restante y regreso a contenido anterior).
- Las lesiones de 2024/25 no pueden usarse en backtest: no tienen fecha de publicación.
- `metadata.mapping_reviews` no tiene FK porque sus IDs apuntan a tablas distintas según `entity_type`.
- Las limitaciones están en [DESIGN](DESIGN.md).
## Aceptación
Pendiente de revisión del usuario; no se autoriza el siguiente sprint automáticamente.
