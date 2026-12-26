# Sprint 07 — Plan de pruebas
Entregas 1 a 4 ejecutadas el 2026-12-26 (ver [review](REVIEW.md)). Usar fixtures sintéticos y test DB separada; ninguna llamada real sin autorización.
| Caso | Tipo de comprobación | Pasos / evidencia | Resultado |
|---|---|---|---|
| A07-01 | Endpoints conforman OpenAPI | Pruebas valid/404/422/503/pagination/freshness/nullable. | PASA en pruebas |
| A07-02 | Predicciones versionadas | Inputs cutoff/filter correctos, fallback/no model explícitos. | PASA en bases de prueba |
| A07-03 | Job idempotente y seguro | Mismo key no duplica, tipo no autorizado rechazado; sin URLs/paths arbitrarios. | PASA en bases de prueba y ensayo sobre una copia |
| A07-04 | Performance medida y secrets no expuestos | p95 y hardware, CORS/SQL injection test, response redaction. | PASA; p95 máximo 167 ms |
## Checks transversales
- Ruff, Black, pytest (unit), integration cuando aplique y tests API/contratos.
- Si cambia frontend: npm run typecheck, npm test, npm run build y capturas/e2e cuando esté disponible.
- Si cambia DB: backup/restore y migración en DB de prueba; no acceder a datos personales.
- Si cambia ML: run_id, manifest, cutoff, seed, métricas con n, cobertura y CI; sin números fabricados.
- Si cambia grafos: snapshots, directed/edge weights, cutoff, graph coverage y casos toy.
- Registrar comando, fecha/entorno, resultado real y salida/resumen. Si no se puede ejecutar, marcar BLOCKED con motivo.

## Casos de la entrega 1
| Archivo | Qué comprueba |
|---|---|
| `tests/unit/test_query_rules.py` | Cursor manipulado o de otros filtros; estados de `freshness` |
| `tests/unit/test_api.py` | Válido, 404, 422, 503, 500, paginación, límites, `null`, `Host`, CORS, id de solicitud y registro sin datos sensibles (puertos falsos) |
| `tests/unit/test_openapi_snapshot.py` | OpenAPI al día, errores declarados y ejemplos válidos |
| `tests/integration/test_api_queries.py` | PostgreSQL: empates de inicio, filtros, `as_of`, inyección SQL, sólo lectura, tiempo máximo, base caída y métricas sin tiros ni xG |

## Casos de la entrega 2
| Archivo | Qué comprueba |
|---|---|
| `tests/unit/test_publish.py` | Sólo comparación y test; sin calibrar; goles y matriz sólo donde existen; procedencia; ensayo; nada se publica con manifest, CSV, parámetros, artefacto, versión o registro de apertura que no coincidan |
| `tests/unit/test_api_predictions.py` | Campeón y otra versión, motivos sin predicción, 404, 422, `null`, modelos, métricas, cursor y que la API no carga librerías de ML |
| `tests/integration/test_predictions.py` | Migración 0012 y su downgrade, restricciones, sólo inserción, idempotencia, partido cambiado y rutas con PostgreSQL |
| `tests/integration/test_final_command.py` | `final` y `publish` de extremo a extremo: cada probabilidad servida igual a la del CSV |
| `tests/unit/test_api.py`, `test_openapi_snapshot.py` | Correcciones de la entrega 1: ejemplos publicados con `null`, marcos propios y SQLSTATE en el registro, `/ready` y el pool |

## Casos de la entrega 3
| Archivo | Qué comprueba |
|---|---|
| `tests/unit/test_api_detail.py` | Nunca recopilado, vacío y con datos; `as_of`; cursor de eventos; métricas sin minutos ni ceros inventados; códigos neutrales; cuota; línea de librería en el registro |
| `tests/integration/test_api_detail.py` | PostgreSQL: fotos por temporada y partido, evento retirado, valores nulos, jugadores, recorrido de ingestas y cobertura, registro de cuota y tabla ausente como 503 |
| `test_api.py`, `test_openapi_snapshot.py` | 503, 500, errores declarados y ejemplos de las rutas nuevas |
| `test_api_predictions.py`, `test_predictions.py`, `test_final_command.py` | `not_published`, copa con predicción guardada y goles del visitante frente al CSV |

## Casos de la entrega 4
| Archivo | Qué comprueba |
|---|---|
| `tests/unit/test_jobs.py` | Misma clave, conflicto de tipo, código neutro, renovación del bloqueo y worker que lo perdió (puertos falsos) |
| `tests/unit/test_api_jobs.py` | Apagado por defecto, 202, `Origin`, `Host`, campos y claves no permitidos, límite de cuerpo, 404, 503, preflight y motor de escritura separado |
| `tests/integration/test_jobs.py` | Migración 0013 y su downgrade, restricciones, carreras de idempotencia y de toma, recuperación, testigo antiguo, tres intentos, worker con `--drain`, sello de 2024/25, HTTP y lectura en transacción de sólo lectura |
| `test_api.py`, `test_openapi_snapshot.py` | 503 y 500 de la ruta nueva, respuestas declaradas y ejemplos; la cuota ya no depende del `.env` del equipo |
