# Calidad, seguridad y gobernanza

## Pirámide
- Unit: domínio, parseo payloads sintéticos, quota, IDs, ventanas/cutoff, modelos y grafos toy, React helpers.
- Integration: PostgreSQL de pruebas separado (no DB personal), migración upgrade/downgrade segura, UoW, FK, repositorios y HTTPX MockTransport. Marcar integration; ejecución explícita `uv run pytest -m integration` tras configurar DB de prueba. Para ejecutar partes en paralelo, un proceso por base: `FIP_TEST_DATABASE=football_b_test uv run pytest -m integration tests/integration/test_silver_store.py`. Por defecto usa `football_test`; el nombre debe terminar en `_test` y la base se crea si no existe. Dos procesos no deben compartir base.
- Contract: OpenAPI, fixtures JSON, error envelope, paginación/nullable, frontend typing.
- E2E: S08 añadir Playwright local, dashboard/filters/prediction/loading/stale/theme, teclado; API fixture local; no provider calls en tests.
- Performance: datos sintéticos con tamaños declarados, warmup, p50/p95, EXPLAIN ANALYZE read-only y mediciones RAM/CPU.
- ML: leakage sentinels, determinismo tolerable, distribution mass, finite probabilities, calibration, temporal split, runtime parity.
- Graph: invariants endpoints, directed weights, windows, missing/OOV; compare toy against manual.

## Seguridad
Local-only no equivale a seguro si se expone: localhost bindings, CORS exacto, origin check WS/actions, escape inputs, query params, no path traversal ni URLs arbitrarias, no secrets Git, dependencias auditadas cuando haya red; API keys sólo backend. Model artifacts confiables, hash antes de carga. El usuario controla cualquier paso de gasto/red real. Si se comparte fuera de localhost, nuevo ADR (auth, TLS, roles, permisos, protección de datos). GitHub Actions opcional/manual con locks y sin API key.

## Definition of Ready
Sprint anterior aprobado o dependencia acordada; alcance, diseño, contratos, riesgos, datasets sintéticos/permiso, criterios medibles y tareas trazables.

## Definition of Done (todos los sprints)
- Criterios demostrados con salida, screenshot o métricas reales, bugs críticos resueltos; pruebas omitidas explícitamente bloquean criterios correspondientes.
- Código revisado, lint/format/typecheck/build aplicables, pruebas sin red/secret; migración y rollback revisados si aplica.
- README + DESIGN + BACKLOG + TEST-PLAN + REVIEW del sprint actualizados; data dictionary/API/model cards/ADR según impacto.
- Trazabilidad RF/RNF, changelog, docs/03-project-status al día; comandos reproducibles y artefactos guardados.
- Revisión del usuario antes de iniciar siguiente sprint. No marcar completado sin aceptación.
