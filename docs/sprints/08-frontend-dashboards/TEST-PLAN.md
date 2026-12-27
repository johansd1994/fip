# Sprint 08 — Plan de pruebas
Criterios del sprint aún sin cerrar; la entrega 1 tiene su evidencia al final. Usar fixtures sintéticos y test DB separada; ninguna llamada real sin autorización.
| Caso | Tipo de comprobación | Pasos / evidencia | Resultado |
|---|---|---|---|
| A08-01 | Flujos de negocio consumen backend | Filtro calendario→prediction; team/player, model & data, no llamadas externas browser. | PENDING |
| A08-02 | Gráficas y probabilidades verificables | Grid/labels/tail y leyendas/fuente/as_of, tabla coincide payload. | PENDING |
| A08-03 | Responsive y tema funcional | Capturas tamaños/teclado, contrast target y todos estados. | PENDING |
| A08-04 | Build y e2e pasan | Vitest/typecheck/build/Playwright con fixtures, no secrets. | PENDING |
## Checks transversales
- Ruff, Black, pytest (unit), integration cuando aplique y tests API/contratos.
- Si cambia frontend: npm run typecheck, npm test, npm run build y capturas/e2e cuando esté disponible.
- Si cambia DB: backup/restore y migración en DB de prueba; no acceder a datos personales.
- Si cambia ML: run_id, manifest, cutoff, seed, métricas con n, cobertura y CI; sin números fabricados.
- Si cambia grafos: snapshots, directed/edge weights, cutoff, graph coverage y casos toy.
- Registrar comando, fecha/entorno, resultado real y salida/resumen. Si no se puede ejecutar, marcar BLOCKED con motivo.

## Entrega 1 (2026-12-26, Windows 11, Node 24.21.0)
| Comprobación | Evidencia | Resultado |
|---|---|---|
| Ruta `/leagues/{id}/metrics` | `tests/unit/test_api.py` y `tests/integration/test_api_queries.py`: id desconocido, sin partidos, filas gold ausentes o incompletas, filtros, cada partido una vez, prórroga a 90 minutos, base caída | Pasa |
| Cliente, formatos, tema y límites de día | `apps/web/src/lib/*.test.ts` | Pasa |
| Navegación, menú, foco, estados, filtros en la URL, atrás y adelante, paginación, cifras iguales a la respuesta | `apps/web/src/app/app.test.tsx`, `features/dashboard/dashboard.test.tsx` | Pasa (41 en total) |
| Fallos inyectados | Ausente como 0; límites de día y horas en UTC; filtro fuera de la URL; historial reemplazado; reintento ante 4xx; error sin id; cursor conservado; partido contado dos veces; gold desactualizado ignorado; tipos viejos | Las pruebas detectaron los 11 |
| Cifras de la pantalla frente a SQL propio sobre silver | Premier League 2024/25, La Liga 2022/23, Champions 2024/25 y Europa League 2023/24 de mayo | Coinciden |
| Sin recursos externos ni errores de consola | Registro de red y consola de Edge (sólo el origen local; el resto, una extensión del navegador) | Pasa |
| Sin desplazamiento horizontal | 360, 768 y 1440 px, temas claro y oscuro | Pasa |
| Teclado | Orden de tabulación en 360 px, con el enlace de salto primero | Pasa |
| Contraste del texto | Calculado sobre los tokens: mínimo 5,16:1 (claro) y 7,45:1 (oscuro) | Cumple AA |

Pendiente: Playwright (entrega 5), lectores de pantalla y contraste de los bordes de los controles (1,2 a 1,8:1 con los colores de la guía, por debajo de 3:1).

## Entrega 2 (2026-12-26, Windows 11, Node 24.21.0)
| Comprobación | Evidencia | Resultado |
|---|---|---|
| Tres correcciones de la entrega 1 | `dashboard.test.tsx`; las de reintento y refresco fallaron antes del arreglo. La del cursor rechazado sólo se reforzó (el código ya reiniciaba) | Pasa |
| Partido: cabecera, prórroga y penales, probabilidades, motivos sin predicción, matriz, lesiones, eventos, estadísticas, fallos por sección, 404, id inválido, volver, sin imágenes | `apps/web/src/features/match/match.test.tsx`, datos sintéticos; escritas antes del código | Pasa (82 en total) |
| Fallos inyectados | Reintento siempre como página siguiente; cursor rechazado repetido; refresco que borra datos; ausente como 0; probabilidad pequeña como 0; local y visitante cambiados; modelo elegido con test; marca transpuesta; prórroga sin sumar; no recopilado como vacío; logo en pantalla; volver sin filtros; sin rótulo retrospectivo; 404 con reintento | Las pruebas detectaron los 14 |
| Pantalla frente a SQL propio sobre silver y ml | Cuatro partidos (liga con detalle, liga sólo con predicción, copa con detalle, copa por penales): marcadores, hora, probabilidades, las 144 celdas, lesiones, número de eventos y estadísticas | Coinciden |
| Capturas con datos reales (fuera del repositorio) | Edge sin interfaz a 360, 768 y 1440 px, claro y oscuro | Sin desplazamiento horizontal ni imágenes; corregidas palabras partidas en las tablas y una insignia suelta en la cabecera a 360 px |
| Red y consola | Sólo el origen local; en consola, el `favicon.ico` ausente y el 404 esperado del partido inexistente | Pasa |
| Contraste de las series del gráfico | Sobre el fondo de página: mínimo 7,44:1 (oscuro) y 5,16:1 (claro) | Supera 3:1 |
| Teclado a 360 px | Enlace de salto, menú, tema, volver, detalles y matriz, con foco visible | Pasa |
| Contraste | Celda más intensa de la matriz: 5,41:1 (oscuro) y 8,11:1 (claro); barras sobre el fondo: 8,97:1 y 5,61:1 | Cumple AA |
| `typecheck`, `test`, `build` | Sin errores | Pasa |

No se ejecutaron las pruebas de Python: la entrega no toca Python, la API ni la base. Pendiente: Playwright (entrega 5) y lectores de pantalla.


## Entrega 3 (2026-12-26, Windows 11, Node 24.21.0)
| Comprobación | Evidencia | Resultado |
|---|---|---|
| Correcciones de la entrega 2 | Marcador provisional en partido y lista, predicción sin comparar, empate de tres; las pruebas fallaron antes del arreglo. La de dos páginas de `/models` ya pasaba: sólo añade cobertura | Pasa |
| `GET /players` | `tests/unit/test_api_players.py`, `tests/integration/test_api_player_search.py` (nombres inventados: tildes, espacios, ß, ligaduras, `%`, `_`, inyección, homónimos, paginación, sin estadísticas, nombre anterior) | Pasa |
| Pantallas | `features/teams/teams.test.tsx`, `features/players/players.test.tsx`, datos sintéticos | Pasa (119 en la web) |
| Fallos inyectados | Búsqueda sin normalizar; `LIKE`; nombres anteriores ignorados; homónimos perdidos al paginar; partidos contados como filas; equipos sin alineaciones; cursor sin ligar a la búsqueda; ausente como 0; local y visitante cambiados; promedio antes de tiempo; sin aviso de partidos; filtro de competición ignorado; fallo del gráfico sin capturar; movimiento reducido ignorado; tema sin redibujar; búsqueda de equipo sin espera; consulta sin el texto; sin mínimo de caracteres; sin aviso de muestra; última temporada forzada en jugadores; marcador en vivo como final o comparado; empate de tres como dos; sólo la primera página de modelos | Las pruebas detectaron los 24 |
| Pantalla frente a SQL propio sobre silver | Cuatro equipos: dos en 2024/25, dos en todas las temporadas, uno en liga 2023/24 y uno en Champions 2024/25: indicadores, filas de partidos y enlaces. Cuatro jugadores (con minutos, sin minutos y sin estadísticas) | Coinciden |
| Tiempo de `GET /players` (datos reales, 40 peticiones por caso) | p95 máximo 102 ms en serie y 179 ms con 5 a la vez | Bajo 200 ms |
| Capturas con datos reales (fuera del repositorio) | Edge sin interfaz, 360, 768 y 1440 px, claro y oscuro | Sin desplazamiento horizontal de página, imágenes, peticiones externas ni errores de consola; corregidos el margen de los avisos, el decimal del eje y el orden de columnas. En 360 px las tablas de partidos se desplazan dentro de su caja |
| Contraste de las series del gráfico | Sobre el fondo de página: mínimo 7,44:1 (oscuro) y 5,16:1 (claro) | Supera 3:1 |
| Teclado a 360 px | Buscar y abrir un jugador; recorrido de filtros y selectores de equipos | Pasa, con foco visible |
| Web en copia limpia | `npm ci`, `typecheck`, `test`, `build`, `npm audit` (0 hallazgos) | Pasa |
| Python | 995 unitarias (`pytest tests/unit`); 307 de integración en cinco bases; ruff, black, `uv lock --check`, mypy | Pasa |

Carga: con cuatro ejecuciones simultáneas de Vitest, la primera prueba de cada archivo superaba la espera de 1 s. Las esperas pasan a 4 s y el límite por prueba a 20 s; después, 12 ejecuciones simultáneas sin fallos y, al fijar el límite en la configuración, 1 fallo en 4 (menú), corregido abriendo en esas pruebas una ruta sin carga diferida (12 de 12).

`uv run pytest` sin ruta falla al recopilar porque hay archivos con el mismo nombre en `tests/unit` y `tests/integration`; ya ocurría antes de esta entrega con dos pares. Pendiente: Playwright (entrega 5) y lectores de pantalla.
