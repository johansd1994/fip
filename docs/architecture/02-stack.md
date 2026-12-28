# Stack tecnológico y política de versiones

Selección base (no se afirma que sean las últimas versiones exactas). Se eligen líneas estables y se fijan parches resueltos mediante locks en S00, verificando Windows 11 x64. No versiones beta/rc/nightly/alpha, no actualizaciones no controladas. Registrar versión real con comandos y documentación oficial en REVIEW.

| Capa | Base / plan | Sprint |
|---|---|---|
| Runtime | Python 3.12.x + uv estable | 00 |
| JS | Node.js 22 LTS >= 22.22 (React Router 8, desde S08); npm de distribución | 00 |
| Web | React 19.2, TypeScript 5.9, Vite 8, plugin React 6, Vitest 4 | 00 |
| API | FastAPI >=0.115 <1, Uvicorn, Pydantic 2/settings | 00 |
| DB | PostgreSQL 17.x soportado, psycopg 3, SQLAlchemy 2.0, Alembic | 00 |
| Formato y calidad | Ruff (lint), Black (format), pytest, mypy progresivo | 00 |
| Data | HTTPX, Polars, pandas, PyArrow | 01–04 |
| ML | NumPy, SciPy, scikit-learn, XGBoost, LightGBM, MLflow | 05–06 |
| Interfaz definitiva | TanStack Query 5, React Router 8, Apache ECharts 6, CSS propio con tokens | 08 |
| Jobs | Worker en vivo propio, proceso único y control DB, sin APScheduler ([ADR 012](../adr/012-live-worker.md)) | 09 |
| Grafos | NetworkX 3, igraph opcional después de benchmark | 10–11 |
| Embeddings | node2vec o implementación compatible validada en spike aislado | 11 |
| GNN | PyTorch + PyTorch Geometric CPU, compatibilidad sistema/ruedas en spike | 12 |

`pyproject.toml` incluye grupos propuestos. uv resuelve todos los grupos al generar lock; si hay incompatibilidad, separar entorno experimental y documentarlo, no relajar indiscriminadamente. En Sprint 00 ejecutar `uv lock` y `npm install`; verificar ausencia de prereleases y registrar versiones. En S11/S12 crear entorno separado o grupo probado para prevenir conflictos de NumPy/PyTorch/Node2Vec. Ver [referencias](../references.md).
