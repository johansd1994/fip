# Sprint 08 — Diseño técnico y visual
Estado: aprobado por el usuario el 2026-12-26.

## Objetivo
Que el usuario consulte en pantalla lo que la API de S07 ya entrega: partidos, predicciones, equipos, jugadores, modelos y estado de los datos. Base visual: [guía UX/UI](../../design/01-ux-ui.md) y [prototipo](../../design/prototype.html).

## Punto de partida
| Hecho | Consecuencia en la interfaz |
|---|---|
| Sólo hay temporadas cerradas (2022/23 a 2024/25) y ningún partido futuro | El inicio abre en 2024/25 y muestra resultados, no «próximos partidos» |
| Predicciones sólo de las cinco ligas, 2023/24 y 2024/25 | Se presentan como **evaluación retrospectiva**, junto al resultado real |
| El campeón, M1 Elo, no estima goles | La matriz de marcadores sale de M2 o M3 y lo indica en su título |
| Eventos, estadísticas y jugadores de 4 partidos | «No recopilado» es un estado propio, distinto de «sin datos» |
| Lesiones sólo de 2024/25, sin registro previo al partido | Se rotulan como lo que el proveedor informa hoy |
| El proveedor omite valores donde probablemente hay un cero | Todo promedio muestra su `n`; con `n` bajo, un aviso |

## Pantallas
| Ruta | Contenido |
|---|---|
| `/dashboard` | Filtros de competición, temporada y fechas; indicadores con denominador; lista de partidos |
| `/fixtures/:id` | Resultado, probabilidades, matriz de marcadores, lesiones, eventos y estadísticas |
| `/teams` | Uno o dos equipos: puntos, goles, local y visitante, evolución |
| `/players` | Búsqueda, minutos, totales y valores por 90 minutos |
| `/models` | Comparación de las siete versiones con intervalos, por liga y periodo; calibración |
| `/data` | Cobertura, ingestas, cuota y trabajos locales |
| `/live`, `/graphs` | Aviso «Disponible en el Sprint 09» y «Sprint 10», sin contenido simulado |

La guía preveía `/predictions` con un selector de partido; se propone `/fixtures/:id`, a la que se llega desde cualquier lista. Los filtros viven en la URL, para compartir y volver atrás.

**Fuera de este sprint:** promover modelos desde la pantalla (sigue por comando, con su registro de auditoría), radar de equipos (faltan tiros y xG), datos en vivo y grafos.

## Huecos de la API
Tres rutas GET nuevas, de sólo lectura, sin migración, con las reglas de S07:

| Ruta | Para qué |
|---|---|
| `GET /players` | Buscar jugadores por nombre; hoy sólo se consultan por id |
| `GET /leagues/{id}/metrics` | Indicadores de una competición (RF-04); hoy sólo los hay por equipo |
| `GET /models/{id}/calibration` | Probabilidad publicada frente a frecuencia real, por tramos y con `n`. Resume lo publicado; no calcula modelos |

## Diseño técnico
- **Dependencias nuevas** (ya previstas en el [stack](../../architecture/02-stack.md)): React Router 8, TanStack Query 5 y Apache ECharts 6. De desarrollo: Playwright, Testing Library, jsdom y openapi-typescript. Licencias MIT o Apache-2.0. React Router 8 exige Node 22.22 o superior y se actualiza `engines`.
- **Sin Tailwind:** los colores y espacios de la guía van como variables CSS; no hace falta otra herramienta.
- **Contrato:** los tipos se generan desde `docs/api/openapi.json`; una prueba falla si quedan desactualizados.
- **Estructura:** `src/app` (rutas y layout), `src/features/<pantalla>`, `src/components`, `src/lib` (cliente y formatos).
- **Datos:** TanStack Query, sin reintentos ante 4xx, y cancelación al cambiar de filtro. El navegador sólo habla con la API local: ni fuentes, ni escudos, ni otros recursos externos. Los equipos se muestran con sus iniciales.
- **Gráficos:** ECharts cargado sólo en las pantallas que lo usan, con leyenda, unidades, fuente y fecha. Cada gráfico tiene su tabla. La matriz de marcadores es una tabla coloreada, con la probabilidad restante visible.
- **Fechas:** hora de Bogotá, indicada en pantalla.
- **Estados:** cargando, error con el id de solicitud y botón para reintentar, vacío, no recopilado y desactualizado.
- **Accesibilidad:** teclado, foco visible, contraste AA comprobado, y local, empate y visitante con texto además de color.
- **Trabajos:** la pantalla de datos permite pedir los dos existentes. Con `JOBS_ENABLED=false`, explica cómo activarlos.

```mermaid
flowchart LR
  U[Usuario] --> P[Pantalla y filtros en la URL]
  P --> Q[TanStack Query]
  Q --> C[Cliente tipado]
  C --> V[Proxy de Vite] --> A[API local v1]
  O[openapi.json] -. genera tipos .-> C
```

## Entregas
| Entrega | Contenido |
|---|---|
| 1 | Base: navegación, tema, cliente, estados y filtros; inicio con partidos e indicadores; `GET /leagues/{id}/metrics` |
| 2 | Partido: predicción, marcadores, lesiones, eventos y estadísticas |
| 3 | Equipos y jugadores; `GET /players` |
| 4 | Modelos y datos; `GET /models/{id}/calibration` |
| 5 | Pruebas de extremo a extremo, capturas, accesibilidad y cierre |

Cada entrega se puede abrir y probar en el navegador.

## Pruebas
- Rutas nuevas de la API, con pytest y PostgreSQL: búsqueda sin resultados, ids inexistentes, denominadores con datos faltantes y tramos de calibración vacíos o con pocos partidos.
- Vitest y Testing Library: cliente, formatos, filtros y estados de cada pantalla.
- Playwright con el Edge instalado, sin descargar otro navegador, y una API de datos sintéticos: recorridos, teclado, tema y tamaños 360, 768 y 1440.
- Comparación de lo que muestra la pantalla con la respuesta de la API.
- Revisión manual con los datos reales. **Las capturas que se publican usan sólo datos sintéticos**, porque el repositorio es público y los datos del proveedor no se redistribuyen.

## Riesgos
| Riesgo | Mitigación |
|---|---|
| Leer una evaluación pasada como pronóstico | Rótulo visible y resultado real al lado |
| Confundir ausencia con cero | Estados distintos y `n` visible |
| ECharts pesa | Importar sólo lo usado y medir el tamaño final |

## Decisiones aprobadas
1. Las tres rutas nuevas de lectura.
2. Las dependencias, sin Tailwind.
3. Capturas públicas sólo con datos sintéticos.
4. Dejar la promoción de modelos por comando.

## Precisiones (entrega 1)
| Tema | Decisión | Motivo |
|---|---|---|
| Sin competición elegida | No se muestran indicadores; la pantalla pide elegir una. La lista sí incluye todas | Sumar ligas y copas daría una cifra sin significado, y la API sólo resume una competición |
| Temporada por defecto | La última con partidos según `GET /leagues`, de la competición elegida si hay una. No se escribe en la URL. `season=all` es «Todas las temporadas» | No fijar años en el código |
| Fechas | Se eligen como días de Bogotá (UTC−5, sin horario de verano) y se envían como `00:00:00.000` y `23:59:59.999` de ese día en UTC. Se aplican con un botón | La API incluye ambos extremos; una fecha a medio escribir no es un filtro |
| Orden de la lista | Cronológico, del más antiguo al más reciente, con «Cargar más» de 25 en 25 | Es el orden de `GET /fixtures`; no se añadió otro |
| Cursor | Fuera de la URL: la clave de la consulta son los filtros, así que cambiarlos empieza de cero | Un enlace compartido no depende de una posición |
| Competición desconocida en la URL | Se ignora | El selector no puede mostrarla |
| Marcador | Siempre el de 90 minutos; en prórroga o penales la fila lo dice | Es lo que entrega la lista |
| Gráficos | ECharts no se instaló todavía | El inicio no necesita ninguno |
| Tiros y xG por partido | Suman ambos equipos; con un solo lado, el partido no cuenta | Medio total no es un total |
| Nombres del proveedor | Las rondas distintas de la fase regular se muestran en inglés, como llegan | No inventar traducciones |
| Tipos | `npm run types` genera `src/lib/api-types.ts`; `npm test` falla si está desactualizado | Contrato único |
| Node | `engines` sube a `>=22.22.0 <23 \|\| >=24` | Lo exige React Router 8 |

## Precisiones (entrega 2)
| Tema | Decisión | Motivo |
|---|---|---|
| Modelo de la matriz | Si la predicción mostrada no trae matriz, se elige entre las versiones M2 y M3 de `GET /models`, de la misma fase, no retiradas y con LogLoss del split mostrado; gana el menor LogLoss de **validación**. Se pide con `model_version` | No fijar ids; no elegir con cifras de test. Con los datos actuales sale M3 |
| Cuadrícula | Se muestra completa, como llega (12 × 12), con desplazamiento propio en pantallas estrechas. `<0,1` es una probabilidad distinta de cero | La tabla coincide con la respuesta |
| Marcador real | Borde y símbolo ★, además del color; si queda fuera de la cuadrícula, se dice | No depender del color |
| Rótulo de la predicción | «Calculadas con lo disponible en la fecha de corte para medir el modelo y publicadas después; no se publicaron antes del partido» | Es lo que declara la API |
| Comparación con el resultado | Sólo con partidos terminados y a 90 minutos; con empate en la probabilidad más alta no se dice si ocurrió | Un partido no juzga un modelo |
| Fuente de la predicción | La respuesta no trae `source` ni `as_of`: se muestran versión, corte y publicación, y la fuente de entrenamiento que declara `GET /models` | No inventar campos |
| Marcador tras la prórroga | Suma de los 90 minutos y los goles de la prórroga, que la API entrega por separado. No se dice quién avanzó | Una eliminatoria a dos partidos no se decide con ese marcador |
| Detalle | «No recopilado», vacío y con datos se distinguen; una estadística ausente o nula es «Sin dato»; se indica cuántas tiene cada equipo. La fecha es la de la foto guardada (`freshness.observed_at`) | Ausente no es cero |
| Eventos | Se leen todas las páginas; en un cambio, el jugador relacionado entra y el otro sale | Son pocas decenas por partido |
| Textos del proveedor | Se traducen sólo los tipos de evento y de lesión conocidos; motivos de lesión y rondas quedan como llegan | No inventar traducciones |
| Errores | Cada sección carga y falla sola. Un refresco fallido no quita lo que ya se mostraba: aviso y reintento | Corrección de la revisión de la entrega 1 |
| Partido inexistente o id inválido | Página propia sin reintento; con un id inválido no se consulta nada | Un 404 no cambia al repetir |
| Volver | El enlace conserva los filtros de la lista de la que se vino; abierto directamente, va al inicio | |
| Gráficos | ECharts sigue sin instalarse: barras y matriz son HTML y CSS | No hace falta |


## Precisiones (entrega 3)
| Tema | Decisión | Motivo |
|---|---|---|
| Búsqueda de jugadores | `position()` sobre `silver.player_names.normalized_name`, que silver ya guarda; sin filtros de equipo ni de estadísticas | Mismo significado que `normalise_name`, sin migración. Con los datos actuales no difiere ninguno de los 2.926 nombres guardados |
| Equipos de un jugador | Estadísticas, alineaciones y lesiones. Los eventos no se usan | Todo partido con eventos tiene alineación, y el equipo de un gol en propia puede no ser el del jugador |
| Cifras de equipo | Se calculan en el navegador desde la serie de `/teams/{id}/metrics`, incluidas victorias, empates, derrotas y el reparto local y visitante | La API no los reparte; así indicadores, gráfico y tabla salen de las mismas filas |
| Filtro de competición | Se aplica en el navegador con `league_id` de la serie | La ruta no admite ese filtro; sin él se mezclan liga y copas, y se avisa y desglosa |
| Evolución | Promedio de puntos de los últimos 5 partidos, desde el quinto; el eje es el número de partido dentro de los filtros | Es legible y no crece sólo por jugar más, como los puntos acumulados |
| Comparación | Mismos filtros para ambos; avisos si difieren competiciones, temporadas o número de partidos | Comparar promedios, no totales |
| Temporada inicial | Equipos abre en la última temporada con partidos; jugadores, en todas | Sólo hay 4 partidos con estadísticas de jugadores |
| Muestra pequeña | Aviso con menos de 5 partidos, sin juzgar al jugador, y nota de que el proveedor omite valores que probablemente son cero | Los promedios pueden salir altos |
| Buscador de jugadores | Desde 2 caracteres, espera 300 ms; una respuesta atrasada no reemplaza a una nueva. Jugador, texto y filtros van en la dirección | |
| Gráficos | ECharts 6.1.0 (línea, rejilla, leyenda, etiqueta emergente, dibujo SVG) en un archivo aparte que sólo se pide al haber gráfico; sin animación con movimiento reducido; línea continua con círculo frente a discontinua con rombo | La entrega 4 lo necesita para calibración |
| Si el gráfico falla | Aviso; la tabla tiene los mismos datos | |
| Partido sin terminar | «Marcador provisional» en la cabecera y en la lista; la predicción no lo compara. «Terminado» es FT, AET o PEN en un único sitio | Corrección de la revisión de la entrega 2 |
| Enlaces desde el partido | Equipos a `/teams` y jugadores a `/players`, con los ids de la API | |

## Precisiones (entrega 4)
| Tema | Decisión | Motivo |
|---|---|---|
| Calibración | Una ruta por versión y split, con los tres resultados; tramos de `reliability()` del informe | Coincide con el informe publicado donde se solapan |
| Segmento, periodo y ECE | La calibración no se divide por liga ni por periodo, y no hay ECE ni exactitud | El proyecto no los define ni los guarda |
| Versiones comparadas | Las que tienen LogLoss de test; las demás registradas se listan aparte | Son las siete de la evaluación final, sin fijar ids |
| Diferencias | Sólo se dice si los intervalos se solapan con el del campeón; no se afirma significancia | La API no publica diferencias pareadas |
| Pocos partidos | Punto hueco y aviso con menos de 10 | Umbral del informe |
| Identidad de las series | Color, trazo y símbolo, más tabla | No depender del color. Se usan los colores aprobados; en tema oscuro quedan fuera de la banda de luminosidad recomendada para series |
| Elección | La pantalla muestra las cifras y `chosen_by_rule`; promover sigue siendo un comando | Decisión aprobada 4 |
| Cobertura | «Nunca recopilado» (null) y «0 de N» son distintos; se leen todas las páginas | Son pocas decenas de temporadas |
| Cuota | Sólo cifras del registro local; el saldo del proveedor lleva su fecha | Puede ser antiguo |
| Trabajos | La clave se genera al abrir la confirmación y se reutiliza al reintentar; se consulta cada 2 s hasta terminar, fallar la consulta o salir | Repetir no duplica trabajos |
| Seguimiento | Sólo los trabajos pedidos con la página abierta | No hay ruta que los liste |
| Adjudicados (AWD, WO) | «Resultado adjudicado, no jugado a 90 minutos», sin comparar | No es un marcador provisional |

## Precisiones (entrega 5)
| Tema | Decisión | Motivo |
|---|---|---|
| Playwright | `@playwright/test` 1.66.1 exacta (Apache-2.0), `channel: 'msedge'`; no se descarga ningún navegador | Dependencia aprobada |
| Dónde viven las pruebas | `apps/web/e2e`, no `tests/e2e` | La dependencia se resuelve desde `apps/web` |
| API sintética | Servidor `node:http` sin dependencias; reutiliza los datos de `src/test` (separados en `payloads.ts`) con los tipos generados | Un cambio de contrato rompe `npm run typecheck` |
| Servidores | Compilación y `vite preview` en 4183, API en 4182; arrancan y paran con la corrida | No tocar 8000 ni 5173; el proxy de la prueba sólo apunta a la API sintética |
| Vigilancia | Toda prueba falla con un error de consola, una excepción o una petición a otro origen | Sólo el origen local |
| Repeticiones | Sin reintentos; sin esperas fijas (el reloj de la prueba avanza las consultas periódicas) | Un fallo intermitente debe verse |
| Trabajos | Una clave por tipo desde que se pide hasta que se acepta o se cancela; mientras se envía no se puede pedir otro | Antes, un clic repetido podía encolar dos veces. Al salir de la pantalla la clave se pierde |
| Comparación de modelos | «Sin campeón» y «El campeón no está en esta comparación» son casos distintos | Corrección de la revisión |
| Bordes de controles | Token nuevo `--control-border`; el resto de la paleta no cambia | WCAG 1.4.11 ([guía](../../design/01-ux-ui.md)) |
| Accesibilidad | Áreas desplazables con rol y nombre; encabezado «Versiones»; la lista de trabajos anuncia sus cambios; 24 px para enlaces apilados en eventos | Hallazgos de las comprobaciones automáticas |
| Comprobaciones automáticas | Código propio en `e2e/audit.ts`; no se añadió `axe-core` | No está aprobado; no sustituyen a un lector de pantalla |
| Icono | `public/favicon.svg`, propio y local | El navegador pedía `favicon.ico` |
| Capturas | `npm run captures`, aparte de las pruebas; datos inventados y rotulados en la imagen | El repositorio es público |
| Integración continua | Paso propio en el flujo manual, fuera de `ops/scripts/check.sh` | `check.sh` debe servir en equipos sin Edge; la imagen `ubuntu-latest` declara Edge instalado. El flujo no se ha ejecutado |
