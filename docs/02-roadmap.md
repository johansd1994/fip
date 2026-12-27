# Roadmap — 13 sprints

Duración propuesta: 1–2 semanas por sprint como referencia, no compromiso. S00–S08 MVP histórico, S09 mejoras live, S10–S12 investigación de grafos. Sprints secuenciales con gates; paralelización sólo si usuario autoriza y dependencias satisfechas. Sprints 00 y 01 completados.
| Sprint | Tema | Dependencias | Resultado | Estado |
|---|---|---|---|---|
| [00](sprints/00-engineering-baseline/README.md) | Engineering Baseline | Ninguna | Lockfiles reales, reporte de entorno, salida checks, screenshot y ADR aceptados. | Aceptado |
| [01](sprints/01-source-integration/README.md) | Data Source Integration | S00 | Adaptadores, manifest de datos, coverage report, metadata/bronze inicial, fixtures de contrato, permisos. | Completado |
| [02](sprints/02-data-engineering/README.md) | Data Engineering | S01 | DDL/migrations, ORM, pipelines, DQ report, data dictionary físico y muestra autorizada. | Aceptado |
| [03](sprints/03-exploratory-analysis/README.md) | Exploratory Data Analysis | S02 | Notebook EDA, reporte de calidad/cohorte, gold marts iniciales, bocetos de KPIs. | Aceptado |
| [04](sprints/04-feature-engineering/README.md) | Feature Engineering | S02,S03 | Feature builder, schema catalog, dataset manifests, split plan, leakage report. | Aceptado |
| [05](sprints/05-statistical-models/README.md) | Statistical Models | S04 | Baselines, reporte backtest, model cards y predicción derivada. | Aceptado |
| [06](sprints/06-machine-learning/README.md) | Machine Learning + MLOps | S04,S05 | Training/eval, MLflow runs, model registry, model cards y benchmark. | Aceptado |
| [07](sprints/07-backend-api/README.md) | Backend API | S02,S03,S05,S06 | API routers, OpenAPI snapshot, API test report y ejemplos reales/sintéticos etiquetados. | Aceptado |
| [08](sprints/08-frontend-dashboards/README.md) | Frontend & Dashboards | S07 | Web operativa, screenshots de UI, component docs y e2e. | Aceptado 2026-12-27 |
| [09](sprints/09-real-time-analytics/README.md) | Real-Time Analytics | S01,S07,S08 | Worker, live APIs/UI, replay test, runbook y latencia/coverage report. | Pendiente |
| [10](sprints/10-graph-analytics/README.md) | Graph Analytics | S02,S03,S08 | Graph engine, metrics, Graph Lab, toy tests y reporte táctico. | Pendiente |
| [11](sprints/11-graph-feature-engineering/README.md) | Graph Feature Engineering | S04,S06,S10 | Graph features/embeddings, ablation report, model cards, similarity si viable. | Pendiente |
| [12](sprints/12-graph-neural-networks/README.md) | Graph Neural Networks | S06,S11 | Experimental GNN, final ablation report, model cards, dossier final y release candidate si pasa. | Pendiente |

## Gates de producto
- Gate A S00: entorno comprobado.
- Gate B S01–02: acceso, retención y modelo de datos aprobados.
- Gate C S03–06: datasets y resultados reproducibles, baseline seleccionado.
- Gate D S07–08: aplicación local analítica.
- Gate E S09: best-effort live con budget y recuperación.
- Gate F S10–12: investigación relacional, reporte y decisión de promoción.

Revisar alcance, capacidad, backlog y documentación en cada gate; si falta cobertura/recursos, detener o reducir alcance con aprobación.
