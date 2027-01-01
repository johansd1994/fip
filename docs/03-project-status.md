# Estado del proyecto

Fecha inicial: 2026-12-22. Versión de diseño: 0.1.0.
**Sprint 00 aceptado el 2026-12-22. Sprint 01 aceptado el 2026-12-22. Sprint 02 aceptado el 2026-12-23. Sprint 03 aceptado el 2026-12-23. Sprint 04 aceptado el 2026-12-23. Sprint 05 aceptado el 2026-12-23. Sprint 06 aceptado el 2026-12-26. Sprint 07 aceptado el 2026-12-26. Sprint 08 aceptado el 2026-12-27.**

- [x] Adaptación del template y especificación inicial.
- [x] Scaffold de liveness/readiness, DB local, pantalla técnica y migración inicial.
- [x] Roadmap y documentación planificada para S00–S12.
- [x] Validación estática y tests HTTP mock (ver [registro](quality/bootstrap-validation.md)).
- [x] Resolver dependencias estables y lockfiles en el equipo de Johan.
- [x] Ejecutar Compose y migraciones; validar build/tests.
- [x] Registrar hardware, ligas piloto y presupuesto gratuito ([ADR 009](adr/009-pilot-scope-free-quota.md)).
- [ ] Registrar licencia, temporadas y ventanas.
- [x] Validar API-Football con cuenta del usuario en S01.
- [x] Revisar y aceptar S00.
- [x] Autorizar el inicio de S01 (términos y control de cuota).
- [x] Confirmar términos de API-Football.
- [x] Cargar la clave y autorizar llamadas reales.
- [x] Medir lesiones y muestra de detalle por partido.
- [x] Revisar y aceptar S01; autorizar S02.
- [x] Revisar y aceptar S02; autorizar S03.
- [x] Revisar y aceptar S03; autorizar S04.
- [x] Validar S04 con una copia de los datos reales y revisar la cobertura.
- [x] Aplicar la migración 0009 y construir las features en la base principal.
- [x] Revisar y aceptar S04; autorizar el diseño de S05.
- [x] Implementar los modelos de S05 y probarlos con datos sintéticos.
- [x] Ejecutar la evaluación real de S05.
- [x] Revisar y aceptar S05; autorizar el diseño de S06.
- [x] Aprobar el diseño de S06.
- [x] Comparar XGBoost y LightGBM con M1 Elo.
- [x] Crear el registro de modelos y el historial de MLflow; M1 Elo es el campeón.
- [x] Construir la evaluación final y probarla con datos sintéticos.
- [x] Autorizar la apertura de 2024/25 y ejecutar la evaluación final: M1 Elo mejora a M0 y se mantiene ([reporte](../reports/s06-final/report.md)).
- [x] Revisar y aceptar S06; autorizar el diseño de S07.
- [x] Aprobar el diseño de S07.
- [x] S07, entrega 1: base común, ligas, partidos y equipos (implementada, pendiente de revisión).
- [x] S07, entrega 2: predicciones y modelos (implementada, pendiente de revisión).
- [x] Migración 0012 y publicación en la base principal, autorizadas y hechas el 2026-12-26.
- [x] S07, entrega 3: detalle de partido, jugadores y estado de los datos (implementada, pendiente de revisión).
- [x] S07, entrega 4: trabajos, worker, medición y cierre (implementada, pendiente de revisión).
- [x] Migraciones 0013 y 0014 en la base principal (2026-12-28, autorizadas), con respaldo restaurado y ensayo previos. La 0013 figuraba como aplicada el 2026-12-26, pero la base seguía en 0012; causa sin determinar.
- [x] Revisar y aceptar S07.
- [x] Aprobar el diseño de S08.
- [x] S08, entrega 1: base, inicio con partidos e indicadores (implementada el 2026-12-26, aceptada).
- [x] S08, entrega 2: página de partido y correcciones de la entrega 1 (implementada el 2026-12-26, aceptada).
- [x] S08, entrega 3: equipos, jugadores y búsqueda de jugadores (implementada el 2026-12-26, aceptada).
- [x] S08, entrega 4: modelos, calibración y datos (implementada el 2026-12-26, aceptada).
- [x] S08, entrega 5: pruebas de extremo a extremo, accesibilidad, capturas y cierre (implementada el 2026-12-27, aceptada).
- [x] Revisar y aceptar S08.
- [x] Aprobar el diseño de S09 (2026-12-27).
- [x] Autorizar la medición real de S09 (2026-12-28, hasta 12 solicitudes; 3 usadas). Falta observar partidos en vivo.
- [x] Aprobar el [ADR 013](adr/013-season-datasets.md) y el [diseño de importación](data/07-season-import.md) de 2025/26, 2026/27 y jugadores (aprobados el 2026-12-28).
- [x] Importación, entrega A: migración 0015 y partidos de 2025/26 y 2026/27 en la base principal (2026-12-29, autorizadas), con respaldo restaurado y ensayo previos. Entregas B1 y B2 hechas y cargadas en la base principal (2026-12-29, autorizadas): jugadores y planillas de 2025/26 y 2026/27, equipo actual y plantillas. De B3, los jugadores de 2022/23 a 2024/25 están cargados en la base principal (2026-12-31, autorizada); faltan los eventos, D (pantallas), E (apertura de 2025/26) y F (jugadores en los modelos).
- [x] Importación, entrega C1: 326 resultados de 2026/27 con Open Matchday en la base principal (2026-12-29, autorizada), con respaldo restaurado y ensayo previos.
- [x] [Predicción de próximos partidos](ml/02-upcoming-predictions.md): diseño aprobado; migración 0016 y primeras 51 predicciones en la base principal (2026-12-29, autorizadas), con respaldo restaurado previo; página Predicciones implementada, pendiente de aceptación.
- [ ] Medir en S09 latencia en vivo y anticipación de lesiones.

| Decisión abierta | Gate |
|---|---|
| Estrategia ante el hueco 2025/26 y la temporada actual en Free: resuelta en el [ADR 013](adr/013-season-datasets.md) | Importación |
| Correspondencia de IDs entre fuentes | S10 |
| Registro propio de lesiones antes de cada partido | S09 |
| Tamaño, ventana, split y baselines de evaluación | S03/S04 |
| Duración de sprint, objetivo computacional y GNN CPU/GPU | S00/S12 |

Pronóstico de tarjetas ([diseño](ml/03-cards.md), aprobado el 2026-12-31): T1 implementada y medida en 2023/24; equipo y titulares mejoran lo anterior ([resultados](ml/03-cards.md#evaluación-de-t1)). T2, parte 1 (backend: migración 0018, comando y API) implementada y ensayada en una copia el 2026-12-31 ([estado](ml/03-cards.md#estado-de-t2-parte-1)). T2, parte 2 (pantalla) implementada el 2026-12-31 ([estado](ml/03-cards.md#estado-de-t2-parte-2)). Revisada y cargada en la base principal el 2026-12-31: 59 partidos con pronóstico guardado. Pendiente: medirlos cuando se jueguen. Entrega T3a ([predicción en vivo](ml/04-in-play.md#evaluación-de-t3a)) implementada y medida el 2026-12-31: el modelo y el factor por expulsados pasan su regla; T3b: cálculo en el worker implementado y probado con datos sintéticos; API y pantalla sin empezar, y versión sin registrar en la base principal.

Sprints 00 a 08 completados ([review de S08](sprints/08-frontend-dashboards/REVIEW.md)); S09 en curso, con [diseño aprobado](sprints/09-real-time-analytics/DESIGN.md); S10–S12 pendientes. Actualizar al comienzo y cierre de cada sprint con fecha, tareas, evidencia, cambios de alcance y aprobación.
