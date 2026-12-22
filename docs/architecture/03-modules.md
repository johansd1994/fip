# Módulos, contratos y límites

| Ruta | Responsabilidad | No debe hacer |
|---|---|---|
| src/domain | Entidades Fixture/Team/Player, enums, value objects, invariantes | I/O |
| src/application | Casos ingest, query, train, predict, build_graph; protocolos | Dependencias directas de frameworks externos |
| src/adapters/providers | Cliente API-Football, loader StatsBomb | Mezclar IDs, construir lógica UI |
| src/adapters/db | ORM, repositories, UoW, queries | Decidir política de dominio |
| src/pipelines | Cursor/checkpoint, transformaciones, DQ, jobs | Llamar a UI |
| src/analytics | KPIs deterministas, queries, tendencias | Inventar faltantes |
| src/ml | Feature builders, split, estimadores, registry, inferencia | Acceder a features futuras |
| src/graph | Grafo dirigido, snapshots, métricas, embeddings | Presentar hipótesis causal |
| src/dl/gnn | Dataset temporal, GCN/GAT, entrenamiento aislado | Depender de API HTTP |
| src/services | Servicios de aplicación compuestos si necesarios | Duplicar casos de uso |
| src/common/core/config/observability | Tipos compartidos, settings, logging, errores | Convertirse en cajones sin cohesión |
| apps/api/src/football_api | Rutas, DTOs, error mapping, composition root | ETL o training sincrónico |
| apps/web | UI, caché de servidor, filtros y visualización | Credenciales o acceso directo a PG/proveedores |
| models | configs/model cards, pesos ignorados | Código de dominio duplicado |
| notebooks | EDA reproducible (sin outputs de secretos) | Source of truth de producción |
| ops/scripts | Automatización reproducible | Cambios destructivos automáticos |

Adaptación del ZIP: se preservaron las rutas útiles; `src/agents`, `src/rag` y `ops/k8s` se eliminaron por alcance local. El README original anunciaba Ruff, Black, pytest y pipeline Azure DevOps: Ruff, Black y pytest se conservan como tooling; el pipeline se reemplazó por un workflow manual opcional de GitHub Actions (`.github/workflows/ci.yml`). Se añadieron src/application, adapters, analytics, graph, migrations, archivos de configuración y docs. No se modificó el ZIP original.
