# Sprint 07 — Diseño técnico
Estado: aprobado por el usuario el 2026-12-26. Migrar y publicar en la base principal exige una autorización aparte.

## Objetivo
Que la aplicación entregue por HTTP lo que ya existe en PostgreSQL: partidos, equipos, jugadores, predicciones, modelos y estado de los datos. S08 construye las pantallas sobre este contrato.

## Qué datos hay
| Dato | Cobertura real |
|---|---|
| Partidos y marcadores | 6.667, siete competiciones, 2022/23 a 2024/25 |
| Goles, puntos y resultados por equipo | Todos los partidos |
| Lesiones reportadas | 2.106 partidos, sólo 2024/25, con fecha de descarga y no de anuncio |
| Eventos, alineaciones, estadísticas y jugadores | **4 partidos de muestra** |
| Predicciones de los siete modelos | 3.504 partidos de liga (2023/24 y 2024/25) por modelo |
| Partidos futuros | Ninguno: el plan Free no incluye la temporada actual |

La API informa esas ausencias con `null`, cobertura y motivo; nunca con ceros. Las métricas de jugadores estarán casi vacías hasta tener más detalle, y las copas no tienen predicción.

## Rutas
Bajo `/api/v1`, según el [contrato](../../api/01-contract.md):

- **Fútbol:** `/leagues`, `/fixtures`, `/fixtures/{id}` y sus `/injuries`, `/events`, `/statistics` y `/predictions`, `/teams`, `/teams/{id}/metrics`, `/players/{id}/metrics`.
- **Modelos:** `/models`, `/models/{id}/metrics`.
- **Datos:** `/data/runs`, `/data/coverage`, `/data/quota`.
- **Trabajos:** `POST /jobs`, `GET /jobs/{id}`.

Cambios al contrato: se añade `GET /teams` (buscar y elegir equipo) y `/fixtures/{id}/predictions` pierde `as_of`, porque cada predicción ya declara su `cutoff_at`. Grafos, WebSocket y similitud quedan para S09 a S11.

Reglas comunes:
- Colecciones con `items`, `next_cursor`, `as_of`, `source` y `freshness`; límite de 1 a 100 y orden estable. El cursor es opaco y se valida.
- Errores con un solo formato: `code`, `message`, `request_id` y `details`. Sin trazas, SQL ni secretos.
- 404 desconocido, 409 conflicto, 422 entrada inválida, 503 base no disponible.
- `as_of` filtra por lo que el sistema ya había guardado (`available_at`). Como el historial se descargó el 2026-12-23, una fecha anterior no devuelve datos y lo dice.
- `freshness` distingue historial cerrado de dato desactualizado.

## Predicciones
Una petición HTTP nunca entrena ni calcula un modelo. Un comando publica en `ml.predictions` las que ya produjo la evaluación final:

- Verifica el manifest y `predictions.csv` contra el hash registrado en `ml.season_opening_results`. Si no coinciden, no publica.
- Publica los bloques de 2023/24 y 2024/25. Excluye enero a junio de 2023, porque con ellos se eligieron los hiperparámetros.
- No repite la evaluación ni abre otra vez la temporada.

`/fixtures/{id}/predictions` devuelve por defecto la del campeón, con versión, corte, features y avisos; `model_version` permite pedir otra. Las probabilidades oficiales son las no calibradas.

M1 Elo no estima goles: responde `expected_goals` y `joint_distribution` en `null` con el motivo. M2 y M3 sí los tienen: la matriz de marcadores se calcula con la función existente desde los goles esperados y `rho` guardados, con la masa restante en `tail`, y siempre identificada como de otro modelo.

Sin predicción, la respuesta es 200 con `prediction: null` y `unavailable_reason` (`competition_not_modelled`, `outside_published_period` o `no_champion`).

## Trabajos
- Apagados por defecto: `JOBS_ENABLED=false`. Con la opción apagada, `POST /jobs` responde 403.
- **Sólo dos tipos, ambos locales y sin cuota:** `refresh_metrics` y `build_features`. Ningún trabajo llama al proveedor; la ingesta sigue por comando y se revisa en S09.
- Sin parámetros libres: no se aceptan rutas, URL ni comandos.
- La misma `idempotency_key` devuelve el mismo trabajo; con otro tipo, 409.
- La API sólo encola. Los ejecuta un worker aparte, `uv run python -m src.pipelines.jobs.cli work`, con bloqueo en PostgreSQL, tres intentos como máximo y errores sin detalle interno.

## Estructura
```mermaid
flowchart LR
  UI[Navegador o Swagger] --> R[apps/api: rutas y DTO]
  R --> Q[src/application: consultas y trabajos]
  Q --> P[Puertos]
  A[src/adapters/db: sólo lectura] -. implementa .-> P
  A --> DB[(PostgreSQL)]
  CLI[Comando publicar predicciones] --> DB
  W[Worker local] --> DB
```
- Rutas por área en `apps/api/src/football_api/routers`; Pydantic sólo en ese límite.
- Consultas parametrizadas en transacciones de sólo lectura, con tiempo máximo.
- Un pool de conexiones por proceso.

Migración 0012: `ml.predictions` (sólo inserciones; única por partido, versión y corte) y `metadata.jobs`.

## Seguridad
- La API escucha en `127.0.0.1` y valida `Host`, para que una página externa no la alcance mediante DNS.
- CORS limitado a los orígenes del frontend; `POST` exige además un `Origin` permitido.
- Sin autenticación, porque es local. Exponerla fuera del equipo exige un ADR.
- Los errores y registros no incluyen la clave, la URL de la base ni datos del proveedor.

## Resultados de 2024/25
La temporada ya se abrió, así que la API muestra sus resultados. Las features, los entrenamientos y los reportes conservan el sello en `COHORT`: mostrarlos no habilita usarlos para ajustar modelos.

## Pruebas
- Unitarias por ruta con puertos falsos: válido, 404, 422, 503, paginación, `null` y falta de cobertura.
- Integración con PostgreSQL de prueba, incluidos cursores con empates, intentos de inyección SQL y dos workers a la vez.
- El OpenAPI se guarda en `docs/api/openapi.json`; una prueba falla si cambia sin actualizarlo.
- Cada probabilidad servida se compara con `predictions.csv`.
- Rendimiento con la base real, en lectura: p50 y p95 por ruta. **Objetivo: p95 menor a 200 ms.** Si una consulta no llega, se añade el índice que justifique `EXPLAIN`.

## Dependencias
Ninguna nueva y sin costo: FastAPI, SQLAlchemy y Pydantic ya están instalados.

## Entregas
1. Base común, ligas, partidos y equipos. **Desde aquí se puede explorar en `/docs`.**
2. Predicciones y modelos, con la migración 0012. Migrar y publicar en la base principal exige autorización.
3. Lesiones, eventos, estadísticas, jugadores y estado de los datos.
4. Trabajos, worker, medición de rendimiento y cierre.

Corrección aparte, en la entrega 1: `AGENTS.md` instala sin `--group ml` y eso desinstala las librerías de S06.

## Fuera de alcance
Pantallas (S08), datos en vivo y programación automática (S09), grafos (S10), llamadas al proveedor y predicciones de partidos futuros.

## Riesgos
- Contrato que S08 necesite cambiar: se prueba con ejemplos sintéticos y se versiona.
- Poca cobertura de jugadores y eventos: se muestra como falta de datos, no como función terminada.
- `artifacts/final` es local y no está en Git. Tras publicar, las predicciones quedan en PostgreSQL y en su respaldo.

## Precisiones de implementación (entrega 1)
El detalle observable está en el [contrato](../../api/01-contract.md).

- **Capas:** casos de uso y puertos en `src/application/queries`; SQL en `src/adapters/db/*_queries.py`; DTO, rutas, errores y composición en `apps/api/src/football_api`. Dominio y aplicación no importan FastAPI ni SQLAlchemy.
- **Una foto por respuesta:** cada método de puerto usa una transacción REPEATABLE READ de sólo lectura, con 3 s para conectar y 5 s por consulta. Un pool por proceso, creado al primer uso y cerrado al apagar.
- **`/ready`** conserva su conexión propia y su cuerpo.
- **Middleware**, de fuera hacia dentro: id y registro, `Host`, CORS y captura de errores no previstos (así un 500 conserva las cabeceras CORS).
- **Frescura:** se calcula en la aplicación; margen fijo de 24 horas.
- **Sin índices ni migraciones:** los tiempos medidos cumplen el objetivo.
- **Sello de temporadas:** las consultas nuevas leen 2024/25; `COHORT` no cambió y los módulos de features, entrenamiento y reportes no usan estas consultas.

## Precisiones de implementación (entrega 2)
El detalle observable está en el [contrato](../../api/01-contract.md).

- **Publicación:** `models publish` (ensayo; `--write` escribe). Exige que el manifest coincida con su hash y sea la última corrida terminada en `ml.season_opening_results`; que `predictions.csv` y cada archivo de parámetros coincidan con el manifest; que las siete versiones estén registradas con el mismo artefacto; y que cada partido tenga en la base la misma liga, temporada y fecha de inicio (la de alguna de sus revisiones). Una sola transacción. Una fila ya guardada con otros valores detiene toda la publicación; con los mismos, conserva su primera procedencia.
- **Procedencia:** los bloques de 2023/24 usan parámetros byte a byte iguales a los del artefacto registrado; los de 2024/25 son reajustes mensuales con los hiperparámetros congelados y no están en ningún artefacto registrado. Cada fila guarda `block`, `params_sha256` y `from_registered_artifact`.
- **Matriz de marcadores:** se calcula al publicar, con `score_matrix`, y se guarda. El diseño decía calcularla al servir, pero la función necesita NumPy y SciPy, que una petición no debe cargar. `rho` sale de los parámetros del bloque (recortado como al predecir) y la matriz debe reproducir las probabilidades del CSV.
- **Migración 0012:** sólo `ml.predictions`. `metadata.jobs` tendrá su propia migración en la entrega 4.
- **Modelos:** `/models` no tiene filtros `target` ni `phase` (sólo existe un valor de cada uno) y `/models/{id}/metrics` no pagina.
- **`features`:** se entrega `feature_version`; los valores de las features no se publican.
- **Base sin la 0012:** la ruta de predicciones responde 503 (500 hasta la entrega 3).

## Precisiones de implementación (entrega 3)
El detalle observable está en el [contrato](../../api/01-contract.md).

- **Tres respuestas distintas:** `availability` y `items` null distinguen nunca recopilado de recopilado y vacío.
- **Lecturas:** de `silver.snapshots` por `available_at`, no de las vistas vigentes, para que `as_of` sirva. Lesiones por temporada; el resto, por partido.
- **Cursor de eventos:** ligado al partido, a `as_of` y a la foto recorrida.
- **Cuota:** el diseño pedía el día UTC, pero el registro aplica 24 horas móviles (ADR 010): se informan los dos.
- **Cobertura:** filtro `league_id` (no `league`), como en `/fixtures`, y paginada como las demás colecciones.
- **Estados de predicción:** se añade `not_published`; `outside_published_period` sólo cuando la fecha queda fuera de lo publicado.
- **Base sin migrar:** una tabla o columna ausente responde 503, no 500.
- **Sin migraciones ni índices:** los tiempos medidos cumplen el objetivo.

## Precisiones de implementación (entrega 4)
El detalle observable está en el [contrato](../../api/01-contract.md).

- **Sin `params`:** el contrato inicial lo preveía, pero ningún tipo tiene parámetros. No hay columna y el campo se rechaza.
- **Escritura separada:** `POST` usa su propio motor (`create_job_engine`, 2 a 5 conexiones) sólo para insertar; `GET` lee con el motor de consultas, en transacción de sólo lectura.
- **Idempotencia:** `INSERT ... ON CONFLICT DO NOTHING` sobre la clave única y lectura posterior en READ COMMITTED.
- **Toma:** `FOR UPDATE SKIP LOCKED`, el más antiguo primero. El bloqueo dura 60 s y el worker lo renueva cada 15 s; los instantes salen del reloj de la base.
- **Testigo:** cada toma genera uno nuevo. Renovar o registrar el resultado exige el vigente, así que un worker que perdió su bloqueo no escribe.
- **Intentos:** tres, contando los abandonados. Un fallo vuelve a `queued`; en modo continuo el worker espera 2 s antes de seguir, con `--drain` reintenta enseguida.
- **Límite de la garantía:** si un worker vivo no puede renovar durante 60 s, otro puede tomar el trabajo y ambos calcularlo. Los dos trabajos son idempotentes y se serializan con el bloqueo de silver; sólo el vigente registra el resultado.
- **`Origin`:** se acepta el de la propia API para usar `/docs` sin configurar nada. Una página de otro sitio no puede falsificarlo, y la suplantación por DNS la detiene la lista de `Host`.
- **Cuerpo:** máximo 1.024 bytes, contados al leer, con o sin `Content-Length`.
- **Worker:** no depende de `JOBS_ENABLED`; ejecuta lo ya encolado. En modo continuo sobrevive a un corte de la base y reintenta cada 2 s; si no conecta al arrancar, termina. `--drain` espera también los trabajos que tenga otro worker y sale con código 1 si falló alguno de los que él mismo ejecutó o cerró; el resultado de los ajenos se consulta en `GET /jobs/{id}`.
- **Migración 0013:** `metadata.jobs`.
- **Sin índices de consulta:** los tiempos medidos cumplen el objetivo.
