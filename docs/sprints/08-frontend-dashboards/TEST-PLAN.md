# Sprint 08 — Plan de pruebas
Criterios comprobados y aceptados por el usuario el 2026-12-27; la evidencia de cada entrega está al final. Usar fixtures sintéticos y test DB separada; ninguna llamada real sin autorización.
| Caso | Tipo de comprobación | Pasos / evidencia | Resultado |
|---|---|---|---|
| A08-01 | Flujos de negocio consumen backend | Filtro calendario→prediction; team/player, model & data, no llamadas externas browser. | Pasa (entrega 5) |
| A08-02 | Gráficas y probabilidades verificables | Grid/labels/tail y leyendas/fuente/as_of, tabla coincide payload. | Pasa (entregas 1 a 5) |
| A08-03 | Responsive y tema funcional | Capturas tamaños/teclado, contrast target y todos estados. | Pasa (entrega 5); lectores de pantalla sin probar |
| A08-04 | Build y e2e pasan | Vitest/typecheck/build/Playwright con fixtures, no secrets. | Pasa en local (entrega 5) |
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

`uv run pytest` sin ruta fallaba al recopilar porque hay archivos con el mismo nombre en `tests/unit` y `tests/integration`; se corrigió con `--import-mode=importlib`. Pendiente: Playwright (entrega 5) y lectores de pantalla.

## Entrega 4 (2026-12-26 y 27, Windows 11, Node 24.21.0)
| Comprobación | Evidencia | Resultado |
|---|---|---|
| Correcciones de la entrega 3 | Equipo sin partidos, mismo equipo dos veces, gráfico al cambiar su caja, AWD y WO; las pruebas fallaron antes del arreglo (7) | Pasa |
| `GET /models/{id}/calibration` | `tests/unit/test_api_calibration.py` y `tests/integration/test_api_calibration.py`: bordes 0, 1 y exactos, tramos vacíos y con pocos partidos, sin terminar, adjudicado, resultado corregido, cortes repetidos, 404, 422, sin publicar, frescura | Pasa |
| Pantallas | `features/models/models.test.tsx` y `features/data/data.test.tsx`, datos sintéticos; escritas antes del código (28 fallaban) | Pasa (151 en la web) |
| Fallos inyectados | Validación lee test; adjudicados contados; tramo vacío como 0; cortes anteriores sin contar; sin publicar como sin resultados; empate y visitante cambiados; primer corte; splits mezclados en SQL; solapamiento al revés; comparación mezcla splits; pocos partidos sin marcar; calibración ignora el split; no recopilado como 0; clave nueva al reintentar; doble clic; consulta que no se detiene; cursor de ingestas ignorado | Las pruebas detectaron los 17 |
| Calibración frente a SQL propio | Las 7 versiones publicadas en los dos splits, datos reales | Coinciden; entran 1.752 de 1.752 |
| Calibración frente a `reports/s06-final` | Las 7 versiones en test | Coinciden |
| `/metrics` frente a `ml.model_metrics` | 9 versiones | Sin diferencias |
| Datos frente a SQL propio | 21 temporadas, 23 celdas de cobertura conocidas y 82 nunca recopiladas, 23 ingestas, cuota | Coinciden |
| Tiempo de la calibración (datos reales) | p95 en serie: 119 a 151 ms; con 2 a la vez: 185 a 193 ms; con 5 a la vez: 239 a 336 ms | Bajo 200 ms en serie; **no** con 5 a la vez |
| Trabajos con API y worker reales (base de pruebas) | Desactivados: 403 explicado. Activados: en cola, terminado; doble clic, un `POST`; sin consultas después de terminar | Pasa |
| Capturas con datos reales (fuera del repositorio) | Edge sin interfaz, 360, 768 y 1440 px, claro y oscuro | Sin desplazamiento horizontal de página ni imágenes; corregidos el símbolo de la leyenda, el lugar de la fuente, el recuadro del aviso, las columnas de `n`, la cobertura con desplazamiento interno y los tramos partidos en dos líneas |
| Red y consola | Sólo el origen local; en consola, el `favicon.ico` ausente | Pasa |
| Teclado a 360 px | Modelos (14 paradas) y datos (9) | Todas con foco visible |
| Colores de las series | `validate_palette.js`: separación y contraste pasan en ambos temas; en oscuro, los colores quedan fuera de la banda de luminosidad | Con observación |
| `typecheck`, `test`, `build`, `npm audit` | Sin errores ni hallazgos | Pasa |
| Python | 1.005 unitarias (`pytest tests/unit` y `uv run pytest` sin ruta); 312 de integración en seis bases; ruff, black, `uv lock --check`, mypy | Pasa |

Con la máquina muy cargada, una prueba de «Modelos» agotaba la espera de 4 s (9 de 14 ejecuciones simultáneas): cada búsqueda sin resultado de la herramienta de pruebas tarda hasta medio segundo. La espera máxima pasó a 12 s y las 14 pasan; no cambió ninguna comprobación.

Las pruebas de integración de la calibración no se vieron fallar antes de implementarla; se comprobaron con dos fallos inyectados. Pendiente: Playwright (entrega 5) y lectores de pantalla.

## Entrega 5 (2026-12-27, Windows 11, Edge instalado)
| Comprobación | Evidencia | Resultado |
|---|---|---|
| Correcciones de la entrega 4 | `data.test.tsx` (clave conservada, otro trabajo bloqueado durante el envío) y `models.test.tsx` (sin campeón y campeón fuera de la comparación) | Pasa (155 en la web) |
| Extremo a extremo | `npm run test:e2e`: recorridos, dirección compartida, teclado, tema, menú, estados, trabajos, 404; API sintética, sin reintentos | Pasa (44 en 1,2 min) |
| Red y consola | Toda prueba falla ante una petición a otro origen, un error de consola o una excepción | Pasa |
| Sin desplazamiento horizontal | Ocho pantallas a 360, 768 y 1440 px en ambos temas, y con 200 % de zoom | Pasa |
| Accesibilidad automática | `e2e/audit.ts` a 360 y 1440 px: nombres, encabezados, tablas, áreas desplazables y tamaño de los controles | Pasa |
| Contraste mínimo medido | Texto 5,41:1 (oscuro) y 5,16:1 (claro); bordes de controles 3,88:1 y 3,47:1 | Cumple AA |
| Fallos inyectados (en copias aisladas) | Clave nueva en cada petición; otro trabajo sin bloquear; campeón fuera de la comparación como «Sin campeón»; borde con el color decorativo; petición externa; área desplazable sin rol; contenido más ancho que la página | Las pruebas detectaron los 7 |
| Capturas públicas | Diez imágenes con datos sintéticos, rotuladas; ningún archivo de la web es posterior a ellas | Hecho |
| `typecheck`, `test`, `build`, `npm audit` | Sin errores ni hallazgos | Pasa |
| Python | 1.005 unitarias, en tres partes simultáneas; ruff, black, `uv lock --check`, mypy | Pasa |

Correcciones de la revisión del cierre (2026-12-27): el contraste se mide también en los detalles desplegados y con los colores semitransparentes compuestos sobre su fondo; los mínimos no cambian. Una prueba nueva comprueba ese cálculo (45 de extremo a extremo) y, en una copia aislada, un texto de bajo contraste dentro de los detalles la hace fallar. La API sintética responde 404 a una subruta desconocida, la prueba de trabajos cuenta las peticiones antes del clic y el flujo de integración continua guarda las trazas de los fallos (sin ejecutar).

Estas comprobaciones se repitieron tras un reinicio inesperado del equipo; ningún archivo quedó dañado.

No ejecutado: las pruebas de integración de Python (la entrega no toca Python, la API ni la base), el flujo de integración continua y la revisión con lectores de pantalla.
