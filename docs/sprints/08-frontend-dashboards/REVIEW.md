# Sprint 08 — Review
Estado: en curso. Entregas 1 a 3 implementadas el 2026-12-26, pendientes de revisión del usuario.

| Criterio | Evidencia real | Resultado |
|---|---|---|
| A08-01 | El inicio consume `/leagues`, `/leagues/{id}/metrics` y `/fixtures`; el partido, detalle, predicción, lesiones, eventos, estadísticas y `/models`; equipos y jugadores, sus búsquedas y métricas | PENDIENTE (faltan modelos y datos) |
| A08-02 | Cifras con denominador, fuente y fecha; probabilidades y matriz con ejes y resto, iguales a la respuesta y a SQL propio | PENDIENTE (equipos con gráfico y tabla equivalente; faltan modelos) |
| A08-03 | Tamaños, temas, teclado y estados de inicio, partido, equipos y jugadores ([plan](TEST-PLAN.md)) | PENDIENTE (resto de pantallas) |
| A08-04 | Vitest, typecheck y build pasan | PENDIENTE (Playwright en la entrega 5) |

## Implementación y cambios (entrega 1)
- API: `GET /leagues/{id}/metrics`, sólo lectura, sin migración ([contrato](../../api/01-contract.md#indicadores-de-competición-sprint-08-entrega-1)).
- Corrección de la revisión: un partido que deja de estar terminado sale de las métricas de equipo y de competición aunque gold no se haya recalculado (0 casos en los datos reales).
- Web: rutas, menú, temas, cliente tipado, estados e inicio con filtros en la URL. Las demás rutas dicen que llegan después.
- Dependencias: React Router 8.5.5, TanStack Query 5.108.10; de desarrollo, openapi-typescript 7.13.0, Testing Library 16.3.3 (dom 10.4.2) y jsdom 29.1.1. `npm audit`: 0 hallazgos.
- Sin ADR: no cambia la arquitectura ni el stack previsto.

## Implementación y cambios (entrega 2)
- Web: página de partido (`/fixtures/:id`) con resultado, predicción retrospectiva, matriz de marcadores, lesiones, eventos y estadísticas ([precisiones](DESIGN.md#precisiones-entrega-2)).
- Correcciones de la entrega 1: «Reintentar» repite lo que falló; un refresco fallido de competiciones o indicadores ya no borra la pantalla; la prueba del cursor ahora comprueba el reinicio.
- Ajustada una prueba anterior que a veces leía el título antes de que se actualizara.
- Sin cambios en API, base, migraciones ni dependencias.
- Compilación: JavaScript 351,41 kB (111,16 kB gzip), inicio 8,53 kB (3,20 kB), partido 15,55 kB (5,66 kB), consultas compartidas 7,93 kB (2,92 kB) y CSS 6,40 kB (1,97 kB).
- Límites: eventos, estadísticas y lesiones dependen de lo recopilado; la frase del motivo «fuera del periodo» nombra 2023/24 y 2024/25, que habrá que actualizar si se publican otras temporadas; los motivos de lesión están en inglés.

## Implementación y cambios (entrega 3)
- API: `GET /players`, sólo lectura y sin migración ([contrato](../../api/01-contract.md#búsqueda-de-jugadores-sprint-08-entrega-3)); tipos regenerados.
- Web: `/teams` (indicadores, comparación, evolución y tablas) y `/players` (buscador y estadísticas) ([precisiones](DESIGN.md#precisiones-entrega-3)).
- Correcciones de la entrega 2: marcador provisional, empate de tres y prueba de modelos en dos páginas.
- Dependencia: `echarts` 6.1.0 exacta (añade `zrender` 6.1.0). `npm audit`: 0 hallazgos.
- Compilación: JavaScript 352,12 kB (111,45 kB gzip), ECharts aparte 515,49 kB (175,11 kB gzip), equipos 12,23 kB (4,85 kB), jugadores 7,40 kB (3,07 kB), partido 15,87 kB (5,76 kB) y CSS 7,55 kB (2,26 kB). Vite avisa de que el archivo de ECharts supera 500 kB; sólo se pide en la pantalla con gráfico.
- Límites: estadísticas de jugadores en 4 partidos (cada jugador, en 1 como máximo); tiros y xG de equipo casi nunca recopilados; los equipos de un jugador son sólo los vistos en lo guardado.
- Un backend abierto desde antes no tiene `GET /players`: hay que reiniciarlo.

## Pruebas y demo
Ver [plan de pruebas](TEST-PLAN.md). Abrir: [README](../../../README.md#ver-la-aplicación-uso-diario). Tamaños de la compilación: JavaScript 350,48 kB (110,79 kB gzip), inicio aparte 16,45 kB (5,87 kB gzip) y CSS 4,68 kB (1,56 kB gzip).

Las capturas con datos reales se revisaron fuera del repositorio; las publicables, con datos sintéticos, son de la entrega 5.

## Riesgos, deuda y acciones
- Un backend abierto desde antes responde 404 en los indicadores: hay que reiniciarlo.
- `apps/web/src/lib/health.ts` y su prueba quedaron sin uso tras reemplazar la pantalla técnica; falta decidir si se borran.
- La lista empieza por el partido más antiguo; ver los últimos exige filtrar por fechas. Un orden inverso necesitaría un parámetro nuevo en la API.
- Tiros y xG existen en 1 partido como máximo por competición y temporada comprobada.
- Corregido tras la revisión: un partido que deja de estar terminado ya no cuenta en los indicadores de liga ni de equipo, aunque gold conserve sus filas. No había ningún caso en los datos reales.
- Las pruebas de integración de la ruta nueva no se vieron fallar antes de implementarla; se comprobaron con fallos inyectados.

## Aceptación
Pendiente de revisión del usuario; no se autoriza el siguiente sprint automáticamente.
