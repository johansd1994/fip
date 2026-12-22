# Producto y alcance

## Visión
Convertir información futbolística histórica y operativa en indicadores verificables y predicciones probabilísticas propias. El proyecto también es un laboratorio reproducible para medir si las relaciones entre jugadores aportan valor marginal sobre modelos tabulares.

Usuario inicial: Johan, analista/desarrollador local. Sin autenticación multiusuario, publicación pública ni servicios de terceros adicionales. No asesoría de apuestas ni ejecución de transacciones. No publicar datos no autorizados. Uso académico y exploratorio.

## Requerimientos funcionales
| ID | Capacidad y criterio observable |
|---|---|
| RF-01 | Ingestar API-Football y StatsBomb con provenance, cuotas y cobertura verificadas. |
| RF-02 | Obtener calendarios, resultados, clasificaciones, jugadores, lesiones/sanciones reportadas y estadísticas según cobertura; fecha y fuente visibles. |
| RF-03 | Datos medallion: conservar raw autorizado, normalizar y homologar sin fusionar entidades ambiguas. |
| RF-04 | Dashboard filtrable por competición/temporada/fecha, KPIs con denominador y faltantes. |
| RF-05 | Comparar equipos y jugadores: tendencias, local/visitante, descanso, xG si disponible y rendimiento normalizado por minutos. |
| RF-06 | Predecir probabilidades local/empate/visitante, distribución de goles y marcadores, total de goles y ambos marcan; incertidumbre y versión visibles. |
| RF-07 | Model Lab: entrenar, comparar, evaluar, calibrar, registrar y promover modelos de forma auditada. |
| RF-08 | Live Center: eventos disponibles, estado/correcciones, actualización de predicción condicionada al estado actual, última observación y modo degradado. |
| RF-09 | Data Center: ejecuciones, errores, cuotas, cobertura, frescura, mapeos pendientes y reglas DQ. |
| RF-10 | Graph Lab: red histórica de pases, medidas, comunidades, comparación temporal y sensibilidad a ausencia de jugador. |
| RF-11 | Comparar ML con/sin features de grafos, embeddings y GNN bajo el mismo split y cobertura. |
| RF-12 | Exportación de métricas/figuras derivadas permitidas y reportes experimentales con atribución. |

## Requerimientos no funcionales (objetivos iniciales, medir en S00/S09)
- RNF-01 Reproducibilidad: locks, seed, hash de datasets, código, corte temporal, versiones de features/modelos y comandos.
- RNF-02 Confiabilidad: transacciones/idempotencia, 0 duplicados PK/FK, 0 fugas temporales en tests, cuarentena; restauración probada.
- RNF-03 Rendimiento: API de lectura p95 <= 500 ms para consulta índice/paginada sobre dataset acordado, render inicial p95 <= 2 s con backend caliente; medir en hardware real, páginas de 50/100.
- RNF-04 Capacidad: CPU y PostgreSQL local; registrar RAM/espacio, presupuestar dataset antes de bajar. Sin GPU requisito; GNN es spike condicionado.
- RNF-05 Seguridad: bind localhost, claves fuera del frontend y Git, CORS allowlist, SQL parametrizado, archivos autorizados y modelos locales confiables.
- RNF-06 UX: español, tema claro/oscuro, navegación teclado, contraste objetivo WCAG AA, responsive desde 360 px; etiquetas y alternativa tabular a gráficos.
- RNF-07 Frescura: timestamp observado y antigüedad visibles. En plan gratuito objetivo configurable de consulta cada 5 min durante ventanas seleccionadas, no SLA de lesión inmediata. Si no se conoce, estado desconocido.
- RNF-08 Costos: presupuesto gratuito por defecto, ningún gasto/upgrade/reuso comercial sin decisión explícita.
- RNF-09 Operabilidad: logs, runbook, health, readiness, estado de jobs, backup/restauración y fail-safe.

## MVP y fases
MVP histórico (S00–S08): calendario/cobertura, pipeline, predicción batch, dashboard, equipos, jugadores, modelo y datos. S09: actualización cuasi en tiempo real de partidos seleccionados. S10–S12: Graph Intelligence avanzada. La cobertura de una competición debe verificarse; no se promete Liga BetPlay ni todas las ligas. No se promete exactitud mínima universal. Ausencia de datos no implica ausencia de lesiones.
