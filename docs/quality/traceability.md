# Matriz de trazabilidad inicial

| Requisito | Sprint(s) | Evidencia esperada | Estado |
|---|---|---|---|
| RF-01 | 01,09 | coverage manifest, quota tests | S01 completado; S09 entrega 2: cuota por propósito y worker en vivo con proveedor simulado ([review](../sprints/09-real-time-analytics/REVIEW.md)) |
| RF-02 | 01,02,07,09 | fixture/injury revision demos | Pendiente |
| RF-03 | 02 | migraciones, idempotencia, mapping review | S02 aceptado; mapping entre fuentes en S10 |
| RF-04 | 03,07,08 | KPI validation + UI screenshots | S07 entrega 1: KPIs de equipo por API ([pruebas S07](../sprints/07-backend-api/TEST-PLAN.md)); entrega 3: métricas de jugador (4 partidos de muestra). ADR 013, B2: equipo actual y plantillas (`tests/unit/test_player_teams.py`, `tests/integration/test_api_squad.py`). S08 entrega 1: indicadores por competición en pantalla ([pruebas S08](../sprints/08-frontend-dashboards/TEST-PLAN.md)); entrega 3: pantallas de equipos y jugadores; entrega 4: cobertura y cuota en pantalla; entrega 5: [capturas](../sprints/08-frontend-dashboards/captures/) con datos sintéticos |
| RF-05 | 03,04,08 | comparaciones con sample counts | S04: cobertura por feature medida con datos reales. S08 entrega 3: comparación de equipos con n y avisos ([pruebas S08](../sprints/08-frontend-dashboards/TEST-PLAN.md)); entrega 4: calibración con n por tramo |
| RF-06 | 04,05,06,07,08 | point-in-time, backtest, prediction | Point-in-time: [pruebas S04](../sprints/04-feature-engineering/TEST-PLAN.md). Backtest y predicción con datos reales: [pruebas S05](../sprints/05-statistical-models/TEST-PLAN.md). Predicciones por API: [pruebas S07](../sprints/07-backend-api/TEST-PLAN.md), publicadas en la base principal. En pantalla, con su resultado real: [pruebas S08](../sprints/08-frontend-dashboards/TEST-PLAN.md) T3a: predicción en vivo validada en 2023/24 ([resultados](../ml/04-in-play.md#evaluación-de-t3a); `tests/unit/test_in_play*.py`, `tests/integration/test_in_play_queries.py`). |
| RF-07 | 05,06,08 | model cards, registry, comparador | S05: generación de model cards y comparación. S06: registry con promoción y vuelta atrás, con M1 como campeón ([pruebas S06](../sprints/06-machine-learning/TEST-PLAN.md)). Evaluación final con 2024/25: [reporte](../../reports/s06-final/report.md). S07 entrega 2: versiones y métricas por API. S08 entrega 2: modelo y versión en la página de partido; entrega 4: comparador y calibración en pantalla ([pruebas S08](../sprints/08-frontend-dashboards/TEST-PLAN.md)). Tarjetas, T1: [evaluación](../ml/03-cards.md#evaluación-de-t1) (`tests/unit/test_cards.py`, `tests/integration/test_cards.py`) T2, parte 1: comando, migración 0018 y API ([estado](../ml/03-cards.md#estado-de-t2-parte-1); `tests/unit/test_upcoming_cards.py`, `tests/unit/test_api_cards.py`, `tests/integration/test_upcoming_cards.py`). T2, parte 2: pantalla ([estado](../ml/03-cards.md#estado-de-t2-parte-2); `apps/web/src/features/predictions/cards.test.tsx`, `apps/web/e2e/tests/predictions.spec.ts`). |
| RF-08 | 09 | replay de eventos y WS stale | Pendiente |
| RF-09 | 01,02,07,08 | logs, runs, quota/coverage | S07: ingestas, cobertura y cuota por API. S08 entrega 4: en pantalla, con los trabajos locales ([pruebas S08](../sprints/08-frontend-dashboards/TEST-PLAN.md)) |
| RF-10 | 10 | graph demo y métricas toy | Pendiente |
| RF-11 | 11,12 | ablation report | Pendiente |
| RF-12 | 03,06,08,12 | reportes permitidos y provenance | Pendiente |
| RNF-01/02 | 00–12 | locks, tests y lineage | Pendiente |
| RNF-03/04 | 00,07,08,09,12 | benchmarks hardware real | S07: p95 de todas las rutas GET medido con datos reales ([review](../sprints/07-backend-api/REVIEW.md)); resto pendiente |
| RNF-05 | 00,01,07,09 | security checklist | S07 entrega 1: Host, CORS, sólo lectura, inyección SQL y errores sin detalle probados; entrega 3: ingestas sin texto de error ni parámetros; entrega 4: trabajos opt-in de lista cerrada, `Origin` en la escritura, límite de cuerpo y errores sólo como nombre de clase ([pruebas S07](../sprints/07-backend-api/TEST-PLAN.md)); resto pendiente |
| RNF-06 | 08–10 | responsive, keyboard, contrast | S08 entregas 1 a 4: inicio, navegación, partido, equipos, jugadores, modelos y datos en 360, 768 y 1440 px, teclado y contraste; entrega 5: comprobados en cada corrida de extremo a extremo, con 200 % de zoom y bordes de controles a 3:1 ([pruebas S08](../sprints/08-frontend-dashboards/TEST-PLAN.md)). Sin probar con lectores de pantalla; grafos y en vivo en S09 y S10 |
| RNF-07/08 | 01,09 | stale/quotas/replay | Pendiente |
| RNF-09 | 00,09 | backup restore y runbook | Pendiente |

Actualizar con evidencia relativa al repo y estado en cada cierre, no sólo check.
