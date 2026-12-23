# Sprint 03 — Plan de pruebas
Ejecutado; resultados en [REVIEW](REVIEW.md). Usar fixtures sintéticos y test DB separada; ninguna llamada real sin autorización.
| Caso | Tipo de comprobación | Pasos / evidencia | Resultado |
|---|---|---|---|
| A03-01 | EDA reproducible con manifest/SQL | Reejecución same hashes y outputs dentro tolerancia. | PASS |
| A03-02 | KPIs con unidades y denominadores | Manual fixture toy: per90, goals y sample; null no 0; ET excluido. | PASS |
| A03-03 | Cohorte/split propuesto antes de entrenar | Cronología, cobertura y n documentados; no target leakage. | PASS |
| A03-04 | Reporte con provenance | Visuales y tablas, fecha, fuente, permisos y limitaciones. | PASS |
## Checks transversales
- Ruff, Black, pytest (unit), integration cuando aplique y tests API/contratos.
- Si cambia frontend: npm run typecheck, npm test, npm run build y capturas/e2e cuando esté disponible.
- Si cambia DB: backup/restore y migración en DB de prueba; no acceder a datos personales.
- Si cambia ML: run_id, manifest, cutoff, seed, métricas con n, cobertura y CI; sin números fabricados.
- Si cambia grafos: snapshots, directed/edge weights, cutoff, graph coverage y casos toy.
- Registrar comando, fecha/entorno, resultado real y salida/resumen. Si no se puede ejecutar, marcar BLOCKED con motivo.
