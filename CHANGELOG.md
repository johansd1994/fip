# Changelog

## Sin publicar
- ADR 013: la temporada en curso se rotula «En curso» e Inicio y Equipos avisan hasta qué fecha hay resultados guardados (`last_result_at` en `/leagues`).
- ADR 013: un resultado final de mayor prioridad procesado tarde vuelve a ser el vigente y registra la discrepancia; un manifiesto dañado se informa sin traza; el worker en vivo libera su bloqueo antes de cerrar la conexión.
- ADR 013, correcciones de revisión: cada observación se juzga contra lo que había en su momento y contra la fuente de mayor prioridad que lo confirmó; el calendario vincula en cadena y manda a cuarentena los votos en desacuerdo; el control sólo compara la fase regular (los play-offs cuentan sin control); el informe lista las parejas sin aplicar (lector `eleven_footy-matches-2`).
- ADR 013, entrega A: varias fuentes por partido con prioridad (`metadata.entity_links` y `metadata.source_discrepancies`, migración 0015), lector de 11footy, control de resultados con openfootball y comandos `datasets.cli download` e `import` (simulación por defecto). Ensayada en una copia de la base; no aplicada a la principal.
- S09, entrega 2: cuota separada para el seguimiento en vivo (50 de 90 solicitudes), migración 0014 (estados en vivo; aplicada a la base principal junto con la 0013), worker en vivo apagado por defecto y repetición sintética para bases de prueba. Sin solicitudes reales ni dependencias nuevas.
- S08, entrega 5: pruebas de extremo a extremo con Playwright sobre el Edge instalado y una API sintética (`npm run test:e2e`), comprobaciones automáticas de accesibilidad, capturas con datos sintéticos y paso propio en la integración continua manual (no ejecutada). Correcciones: un trabajo sin respuesta conserva su clave y no se puede pedir otro mientras se envía; la comparación distingue «sin campeón» de «campeón fuera de la comparación»; bordes de controles a 3:1 (`--control-border`), áreas desplazables con nombre, encabezado «Versiones» e icono local. Dependencia de desarrollo nueva: `@playwright/test` 1.66.1. Sin cambios de API, base ni migraciones.
- S08, entrega 4: pantallas de modelos (comparación con intervalos y calibración) y datos (cuota, cobertura, ingestas y trabajos locales), y `GET /models/{id}/calibration`. Correcciones: comparación de un equipo sin partidos o consigo mismo, gráficos al plegar el menú y resultados adjudicados. Sin migraciones ni dependencias.
- S08, entrega 3: pantallas de equipos (indicadores, comparación y evolución) y jugadores, `GET /players`, marcador provisional en partidos sin terminar. Dependencia nueva: ECharts 6.1.0. Sin migraciones.
- Corrección: `uv run pytest` sin rutas fallaba al recolectar desde S07, porque pruebas unitarias y de integración comparten nombres de archivo; ahora usa `--import-mode=importlib`.
- S08, entrega 2: página de partido con resultado (prórroga y penales aparte), evaluación retrospectiva, matriz de marcadores, lesiones, eventos y estadísticas; «Reintentar» y los refrescos fallidos del inicio ya no pierden lo mostrado. Sin cambios de API, base ni dependencias.
- S08, entrega 1: interfaz nueva (menú, temas claro y oscuro, cliente tipado desde OpenAPI, estados) e inicio con filtros en la URL, indicadores y partidos en hora de Bogotá; `GET /leagues/{id}/metrics`. Las métricas de equipo y de competición ya no cuentan un partido corregido a un estado no terminado. React Router 8 y TanStack Query 5; Node 22.22 o superior. Sin migraciones.
- S07, entrega 4: trabajos locales (`POST /jobs`, `GET /jobs/{id}`) apagados por defecto, worker aparte con bloqueo renovable y tres intentos, migración 0013 (`metadata.jobs`), límite de cuerpo y CORS con POST. Medición de todas las rutas GET con `ops/scripts/measure_api.py`. Sin dependencias nuevas. Migración aplicada a la base principal el 2026-12-26.
- S07, entrega 3: lesiones, eventos y estadísticas por partido (distinguen nunca recopilado, vacío y con datos), métricas de jugador, ingestas, cobertura y cuota. Motivo nuevo `not_published`; una tabla ausente responde 503. Sin migraciones ni dependencias.
- S07, entrega 2: predicciones publicadas y modelos por API, comando `models publish` (ensayo por defecto) y migración 0012 (`ml.predictions`, sólo inserción). La matriz de marcadores se calcula al publicar. Correcciones de la entrega 1: ejemplos OpenAPI con `null`, el registro muestra el código propio y el SQLSTATE, y `--reload` vigila sólo el código. Probado en bases de prueba; después, migrada y publicada la base principal.
- S07, entrega 1: API de sólo lectura para ligas, partidos, detalle con `as_of`, equipos y métricas de equipo, con paginación por cursor, frescura, formato único de errores, validación de `Host`, OpenAPI versionado en `docs/api/openapi.json` y mypy en `ops/scripts/check.sh`. Sin migraciones ni dependencias nuevas.
- S06, entrega 4: evaluación final con 2024/25, abierta una sola vez. M1 Elo mejora a M0 (LogLoss 0,9879 frente a 1,0785) y se mantiene como campeón; entre M1 y M6 no hay diferencias concluyentes. Reporte y fichas en `reports/s06-final`. Migración 0011 aplicada a la base principal.
- S06, entrega 3: `models final` mide los modelos registrados y congelados en la temporada sellada, con ensayo por defecto y aperturas registradas (migración 0011). `models list` muestra también el LogLoss de test; `register` sigue sin enlaces de MLflow si `runs.json` está dañado y no borra carpetas de versiones ya guardadas. Probado antes de la apertura sólo con datos sintéticos.
- S06, entrega 2: registro de modelos en PostgreSQL (migración 0010), `models register`, `promote`, `rollback` y `list`; `predict` usa el campeón y, si su artefacto falta o está alterado, M0 con aviso; `models track` guarda el historial en MLflow local sin telemetría. Las evaluaciones guardan sus métricas como datos. M1 Elo es el primer campeón.
- S06, entrega 1: `models evaluate-boosting` compara XGBoost y LightGBM con M1 Elo y añade ablación, reporte y model cards. El aviso de versión de `predict` compara el hash del código de los modelos, no el commit. Evaluado con 2023/24: se mantiene M1 Elo.
- Modelos de referencia de S05 (frecuencias, Elo, Poisson, Dixon-Coles y regresión logística): `models evaluate` y `predict`, bloques mensuales, regla de decisión, calibración por temperatura, model cards y manifest. Grupo de dependencias `models`. Evaluado con 2023/24: la regla eligió M1 Elo.
- Features previas al partido `pre_match-1`: motor point-in-time, `gold.match_features` (migración 0009), dataset con manifest, folds por mes e imputador de train. Validado con datos sintéticos y con una copia temporal de los datos reales.
- Análisis exploratorio reproducible: métricas por equipo y partido en gold (migración 0008), reporte, cuaderno y temporada 2024/25 sellada en el código.
- Las pruebas de integración pueden ejecutarse en paralelo con `FIP_TEST_DATABASE`.
- Sprint 03 iniciado: propuesta de cohorte y split.
- Una importación tardía ya no reemplaza el contenido vigente (migración 0007); un detalle parcial ya no reemplaza a uno completo.
- Bronze conserva el regreso a un contenido anterior; migración 0006. Los detalles vacíos van a cuarentena.
- Jugadores, lesiones, alineaciones, eventos y estadísticas en silver como fotos versionadas; coverage; migración 0005.
- Carga de calendarios a silver con revisiones, cuarentena y mapping por proveedor; migración 0004.
- Sprint 01 aceptado; carga de lesiones y detalle en bronze, coverage y quarantine pasan a S02.
- Cobertura de lesiones y detalle por partido medida; lesiones excluidas de los modelos por no tener fecha de publicación.
- Comando de ingesta de temporadas, reanudable y con simulación por defecto; migración 0003 con runs y datos bronze.
- La ingesta continúa cuando una temporada o un archivo se rechaza, e informa cuáles.
- Cobertura real medida: Free permite temporadas 2022–2024; calendarios descargados sólo en local.
- Lector de StatsBomb Open Data con commit fijo y manifest verificable, probado con datos sintéticos.
- Control de cuota: usa el saldo por minuto informado y tolera cabeceras anómalas.
- Términos de API-Football revisados; cuenta sólo en su dashboard.
- Sprint 01 en curso: control de cuota persistente por ventanas móviles y cliente API-Football, probados sólo con datos sintéticos.
- Términos de proveedores documentados; ADR 010 aceptado.
- Sprint 00 verificado en Windows: lockfiles, PostgreSQL, migración, tests y build; aceptado por el usuario.
- ADR 009: siete competiciones europeas iniciales y uso exclusivamente gratuito.
- Ruff reconoce el código propio; `.gitattributes` fija LF.

## 0.1.0 — 2026-12-22 — Scaffold
- Template adaptado; especificación, contratos previstos, 13 planes de sprint, prototipo offline y convenciones.
- Salud/readiness, Compose PostgreSQL y migración de metadata de arranque preparados.
- CI manual opcional migrado de Azure Pipelines a GitHub Actions; repositorio alojado en GitHub.
- Pendiente ejecutar Sprint 00 en Windows: resolver lockfiles, contenedores, tests y revisión. No hay ingesta ni predicción real.
