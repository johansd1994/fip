# Sprint 08 — Plan de pruebas
Criterios del sprint aún sin cerrar; la entrega 1 tiene su evidencia al final. Usar fixtures sintéticos y test DB separada; ninguna llamada real sin autorización.
| Caso | Tipo de comprobación | Pasos / evidencia | Resultado |
|---|---|---|---|
| A08-01 | Flujos de negocio consumen backend | Filtro calendario→prediction; team/player, model & data, no llamadas externas browser. | PENDING |
| A08-02 | Gráficas y probabilidades verificables | Grid/labels/tail y leyendas/fuente/as_of, tabla coincide payload. | PENDING |
| A08-03 | Responsive y tema funcional | Capturas tamaños/teclado, contrast target y todos estados. | PENDING |
| A08-04 | Build y e2e pasan | Vitest/typecheck/build/Playwright con fixtures, no secrets. | PENDING |
## Checks transversales
- Ruff, Black, pytest (unit), integration cuando aplique y tests API/contratos.
- Si cambia frontend: npm run typecheck, npm test, npm run build y capturas/e2e cuando esté disponible.
- Si cambia DB: backup/restore y migración en DB de prueba; no acceder a datos personales.
- Si cambia ML: run_id, manifest, cutoff, seed, métricas con n, cobertura y CI; sin números fabricados.
- Si cambia grafos: snapshots, directed/edge weights, cutoff, graph coverage y casos toy.
- Registrar comando, fecha/entorno, resultado real y salida/resumen. Si no se puede ejecutar, marcar BLOCKED con motivo.

## Entrega 1 (2026-12-26, Windows 11, Node 24.21.0)
| Comprobación | Evidencia | Resultado |
|---|---|---|
| Ruta `/leagues/{id}/metrics` | `tests/unit/test_api.py` y `tests/integration/test_api_queries.py`: id desconocido, sin partidos, filas gold ausentes o incompletas, filtros, cada partido una vez, prórroga a 90 minutos, base caída | Pasa |
| Cliente, formatos, tema y límites de día | `apps/web/src/lib/*.test.ts` | Pasa |
| Navegación, menú, foco, estados, filtros en la URL, atrás y adelante, paginación, cifras iguales a la respuesta | `apps/web/src/app/app.test.tsx`, `features/dashboard/dashboard.test.tsx` | Pasa (41 en total) |
| Fallos inyectados | Ausente como 0; límites de día y horas en UTC; filtro fuera de la URL; historial reemplazado; reintento ante 4xx; error sin id; cursor conservado; partido contado dos veces; gold desactualizado ignorado; tipos viejos | Las pruebas detectaron los 11 |
| Cifras de la pantalla frente a SQL propio sobre silver | Premier League 2024/25, La Liga 2022/23, Champions 2024/25 y Europa League 2023/24 de mayo | Coinciden |
| Sin recursos externos ni errores de consola | Registro de red y consola de Edge (sólo el origen local; el resto, una extensión del navegador) | Pasa |
| Sin desplazamiento horizontal | 360, 768 y 1440 px, temas claro y oscuro | Pasa |
| Teclado | Orden de tabulación en 360 px, con el enlace de salto primero | Pasa |
| Contraste del texto | Calculado sobre los tokens: mínimo 5,16:1 (claro) y 7,45:1 (oscuro) | Cumple AA |

Pendiente: Playwright (entrega 5), lectores de pantalla y contraste de los bordes de los controles (1,2 a 1,8:1 con los colores de la guía, por debajo de 3:1).
