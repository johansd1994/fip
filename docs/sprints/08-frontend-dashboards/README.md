# Sprint 08 — Frontend & Dashboards

Estado: aceptado por el usuario el 2026-12-27 (entregas 1 a 5). Iniciado el 2026-12-26; diseño aprobado. Capturas con datos sintéticos en [captures](captures/).
## Objetivo
Implementar UI operativa para analítica histórica y modelos.
## Dependencias
S07. Confirmar Definition of Ready y gates con el usuario.
## Alcance
Dashboard, Prediction, Teams, Players, Model, Data; responsive claro/oscuro. Live y Graph con availability (no falsa función).
## Entregables
Web operativa, screenshots de UI, component docs y e2e.
## Criterios de aceptación
| ID | Criterio | Evidencia esperada |
|---|---|---|
| A08-01 | Flujos de negocio consumen backend | Filtro calendario→prediction; team/player, model & data, no llamadas externas browser. |
| A08-02 | Gráficas y probabilidades verificables | Grid/labels/tail y leyendas/fuente/as_of, tabla coincide payload. |
| A08-03 | Responsive y tema funcional | Capturas tamaños/teclado, contrast target y todos estados. |
| A08-04 | Build y e2e pasan | Vitest/typecheck/build/Playwright con fixtures, no secrets. |

## Riesgos y mitigación
Contratos incompletos; levantar issue, no ocultar errors con demo.
## Documentación obligatoria
Actualizar [diseño](DESIGN.md), [backlog](BACKLOG.md), [plan de pruebas](TEST-PLAN.md), [review](REVIEW.md), [estado](../../03-project-status.md), [trazabilidad](../../quality/traceability.md), changelog, ADR, contratos y diccionario si cambian.
## Gate de salida
Todos los criterios evaluados y evidencia registrada. No iniciar siguiente sprint sin aceptación del usuario.
