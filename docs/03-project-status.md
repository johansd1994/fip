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
- [ ] Migración 0013 en la base principal: registrada como aplicada el 2026-12-26 (autorizada, con respaldo previo), pero el 2026-12-27 la base está en 0012 y sin `metadata.jobs`. Causa sin determinar; el contenido es idéntico al respaldo previo. Aplicarla junto con la 0014.
- [x] Revisar y aceptar S07.
- [x] Aprobar el diseño de S08.
- [x] S08, entrega 1: base, inicio con partidos e indicadores (implementada el 2026-12-26, aceptada).
- [x] S08, entrega 2: página de partido y correcciones de la entrega 1 (implementada el 2026-12-26, aceptada).
- [x] S08, entrega 3: equipos, jugadores y búsqueda de jugadores (implementada el 2026-12-26, aceptada).
- [x] S08, entrega 4: modelos, calibración y datos (implementada el 2026-12-26, aceptada).
- [x] S08, entrega 5: pruebas de extremo a extremo, accesibilidad, capturas y cierre (implementada el 2026-12-27, aceptada).
- [x] Revisar y aceptar S08.
- [x] Aprobar el diseño de S09 (2026-12-27).
- [ ] Autorizar la medición real de S09 (hasta 12 solicitudes).
- [ ] Medir en S09 latencia en vivo y anticipación de lesiones.

| Decisión abierta | Gate |
|---|---|
| Estrategia ante el hueco 2025/26 y la temporada actual en Free | S03/S05 |
| Correspondencia de IDs entre fuentes | S10 |
| Registro propio de lesiones antes de cada partido | S09 |
| Tamaño, ventana, split y baselines de evaluación | S03/S04 |
| Duración de sprint, objetivo computacional y GNN CPU/GPU | S00/S12 |

Sprints 00 a 08 completados ([review de S08](sprints/08-frontend-dashboards/REVIEW.md)); S09 en curso, con [diseño aprobado](sprints/09-real-time-analytics/DESIGN.md); S10–S12 pendientes. Actualizar al comienzo y cierre de cada sprint con fecha, tareas, evidencia, cambios de alcance y aprobación.
