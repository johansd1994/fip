# Sprint 02 — Review
Estado: ACEPTADO por el usuario. Fecha: 2026-12-23. Las dos entregas y la migración 0006 están aplicadas a la base principal; 0006 no modificó datos (mismos conteos y huella). La tabla de Premier League 2024/25 calculada desde silver da 84, 74 y 71 puntos a los tres primeros.
| Criterio | Evidencia real | Resultado |
|---|---|---|
| A02-01 | Migraciones 0004 a 0006: upgrade, downgrade y upgrade en DB de prueba; FK, unique y check probados. 0006 no se revierte si hay contenido repetido | PASS |
| A02-02 | Segunda ejecución sin cambios con los 44 payloads reales; un marcador corregido crea la revisión 2 y conserva la 1; una foto corregida reemplaza la vigente y conserva la anterior; un contenido que vuelve al anterior queda registrado (sintético) | PASS |
| A02-03 | Mismo nombre con IDs distintos no se fusiona y abre una revisión; con datos reales, 2 sedes, 6 pares de jugadores y ningún equipo | PASS dentro de una fuente; el mapping entre fuentes pasa a S10 |
| A02-04 | Sobre inválido, nulos, tipos erróneos, goles negativos e IDs repetidos quedan en cuarentena y fuera de silver (sintético) | PASS |
## Implementación y cambios
Migraciones 0004 a 0006, reglas de dominio, parsers de API-Football, repositorios silver, importación local de lesiones y detalle, y comando `transformation.cli`.
## Pruebas y demo
- `uv run pytest -q`: 369 passed. `uv run pytest -q -m integration`: 100 passed. Ruff, Black y mypy sin errores.
- Carga real en `football_test`: 6.667 partidos y revisiones, 263 equipos, 267 nombres, 7 ligas, 21 temporadas, 264 sedes, 0 en cuarentena y 241 advertencias por partidos sin ID de sede. 2,4 segundos; la repetición no cambia nada.
- Segunda entrega en `football_test`: 44 payloads, 16.955 ausencias, 2.723 jugadores, 68 eventos, 170 filas de alineación, 136 estadísticas de equipo y 5.270 de jugador; 0 en cuarentena. 9,9 segundos; la repetición no cambia nada.
- Base principal: 6.667 partidos, 2.723 jugadores, 16.955 ausencias y 4 partidos con detalle; 0 en cuarentena. En esos cuatro, los goles contados desde eventos coinciden con el marcador.
- Respaldo previo a 0005 restaurado en una base temporal: 6.667 partidos, 21 payloads y 51 filas de cuota.
- Frontend: typecheck, Vitest y build con exit 0.
- Sin probar: cambio de versión del parser que altere el resultado.
## Documentación y diseño
[DESIGN](DESIGN.md), [BACKLOG](BACKLOG.md) y [modelo de datos](../../data/02-data-model.md).
## Riesgos, deuda y acciones
- Mapping entre fuentes trasladado a S10 (T10-00), autorizado por el usuario.
- El acceso a datos usa SQL parametrizado con SQLAlchemy Core, no modelos ORM como preveía el diseño inicial.
- Los esquemas gold, ml y graph no se crearon: se agregan en el sprint que los use.
- Las reglas DQ05, DQ08, DQ10 y DQ11 se completan cuando existan features, predicciones y control de frescura (S04 en adelante).
- El detalle son cuatro partidos de muestra; no permite analizar.
- Las lesiones de 2024/25 no pueden usarse en backtest: no tienen fecha de publicación.
- `metadata.mapping_reviews` no tiene FK porque sus IDs apuntan a tablas distintas según `entity_type`.
- Las limitaciones están en [DESIGN](DESIGN.md).
## Aceptación
Aceptado por el usuario el 2026-12-23, con dos correcciones posteriores: la importación tardía después de una repetición descartada (migración 0007) y el detalle parcial que reemplazaba a uno completo. Verificadas en `football_test`: 366 pruebas unitarias y 116 de integración; 0007 no está aplicada a la base principal. El usuario autorizó iniciar Sprint 03.
