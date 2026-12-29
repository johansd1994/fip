# AGENTS.md — Football Intelligence Platform

## Misión y alcance obligatorio
Actúa como ingeniero senior de datos, ML, grafos, arquitectura y desarrollo full-stack. Implementa únicamente el sprint autorizado. Producto local, Python 3.12/FastAPI, React/Vite/TypeScript y PostgreSQL; API-Football + StatsBomb Open Data, y los conjuntos de datos del ADR 013 (11footy, Open Matchday y openfootball). NO agentes de producto, LLM, RAG, cloud, Kubernetes, servicios externos adicionales o automatización de apuestas. No cambies arquitectura o stack sin ADR y aprobación. Codex/Claude son herramientas de desarrollo, no componentes de la aplicación.

## Antes de modificar
1. Lee README, docs/03-project-status.md, docs/architecture/01-system.md, docs/adr, docs/quality/01-quality.md y el README, DESIGN.md y BACKLOG.md del sprint autorizado.
2. Inspecciona git status/diff y estructura existente; no sobrescribas trabajo del usuario. Si hay divergencias, pregúntale. Si no existe un repo Git, no inventes historial; su inicialización corresponde al Sprint 00.
3. Identifica criterios de aceptación, riesgos, dependencias, contratos y pruebas. Presenta plan de cambios pequeño. Si faltan decisiones relevantes, bloquea la tarea afectada; no inventes disponibilidad, licencias o resultados.
4. Actualiza el diseño del sprint y ADR si corresponde antes del código. No pases al siguiente sprint sin autorización.
5. Ejecuta en rama feat/sXX-<tema> si el usuario autoriza operaciones Git. No hagas push, reset, rebase destructivo, borrado de datos, gasto ni cambios de credenciales por tu cuenta.

## Arquitectura
Monolito modular hexagonal. Dominio no importa FastAPI, SQLAlchemy, proveedores ni frameworks ML. Aplicación usa puertos tipados y casos de uso; adaptadores implementan persistencia/proveedores; composición en apps/api. Pipelines y jobs invocan casos de uso; API sólo sirve/valida; worker único para procesos de fondo. No duplicar recursos entre apps y src. PostgreSQL con bronze/silver/gold/ml/metadata/graph. No Neo4j ni almacén vectorial en MVP.

## Convenciones
- Python snake_case, anotaciones, Pydantic sólo en límites, dataclasses/Protocol donde proceda, funciones pequeñas, errores explícitos. Ruff lint + Black format; mypy selectivo; no imports circulares.
- React componentes PascalCase, hooks useX, servicios tipados, TypeScript strict, composición, accesibilidad y estados loading/empty/error/stale. No secretos en VITE_*.
- SQL schema-qualified, migraciones Alembic reversibles donde sea seguro, FK/unique/check, transacciones, índices justificados; no ALTER manual ni DROP ciego. Consultas parametrizadas.
- Configuración por .env (ignorado) y configs/*.yaml sin secretos. UTC persistido, America/Bogota sólo presentación. Logs estructurados sin keys ni payloads sensibles.
- Casos de uso idempotentes, ingesta conserva observed_at y available_at, raw inmutable sujeto a licencia/retención. Correcciones append-only. No igualar IDs de proveedores; mappings explícitos con auditoría.
- Interfaz y docs de usuario en español; identificadores de código en inglés.

## Reglas de ML y grafos
No entrenar con información posterior al cutoff, incluido calendario corregido, estadísticas postpartido, lesiones confirmadas después o alineación no anunciada. Split por fecha y partido, walk-forward; validación/test separados, ajuste y calibración sólo con datos previos. Transformaciones fit en train; backtest realista; métricas con cobertura e intervalos. Baseline antes de boosting/GNN. Separar pre-match e in-play. No promover modelo sin comparación y criterios documentados. Inferir sólo con features disponibles; fallback explícito. Versiona dataset, mappings, feature schema, seeds, código, hiperparámetros y artefactos. No usar predicciones del proveedor como etiquetas. No convertir ausencia de dato en cero.
Grafo dirigido, ponderado y versionado por fuente/equipo/ventana; pases completos con receptor conocido; documentar pesos. La eliminación de un nodo es una sensibilidad estructural, no un efecto causal. StatsBomb no es feed live. No enseñar grafos de pases en vivo si no hay eventos granulares. GNN experimental opt-in, CPU primero.

## Proveedores y privacidad
Consumo real sólo si habilitado, términos revisados y cuota disponible. API key sólo servidor. Control persistente de presupuesto (por defecto 90/100 diarios y 8/min), paginación, Retry-After, backoff y timeout. No reintentos infinitos, ni solicitudes efectuadas por UI. No redistribuir datos originales; respetar atribución StatsBomb y términos del proveedor. No usar credenciales de producción ni inventar datos. Fixtures sintéticos etiquetados, no datos privados.

## Documentación continua y Definition of Done
Por tarea: actualiza contrato/ERD/data dictionary/model cards si afecta, y prueba unitaria + integración/e2e según riesgo. Por sprint: README (objetivo/alcance/criterios), DESIGN (diagramas, rutas, estados y diseño técnico), BACKLOG (tareas/dep/PR), TEST-PLAN (casos y evidencia), REVIEW (resultados reales y pendientes). Actualiza matriz docs/quality/traceability.md, roadmap, estado, changelog y ADR si cambia decisión. Registra comandos, salidas resumidas y pruebas omitidas con motivo; no declares éxito falso. No marques Done si faltan criterios obligatorios.
## Comandos base
Desde raíz: `uv sync --group dev --group analysis --group models --group ml`; `uv run ruff check .`; `uv run black --check .`; `uv run pytest`; `uv run alembic upgrade head`. Frontend desde apps/web: `npm ci` si existe lock, si no `npm install` en Sprint 00; `npm run typecheck`; `npm test`; `npm run build`. Usa tests aislados y PostgreSQL de pruebas. No ejecutes pruebas reales de red en CI sin autorización.

## Respuesta al usuario
Resume cambios, rutas, comandos ejecutados, resultados, riesgos/pendientes y siguiente tarea. No digas que se completó un sprint sólo porque generaste archivos.
