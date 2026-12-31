# Diseño — Importación de temporadas y jugadores

Estado: aprobado por el usuario el 2026-12-28. Decisión de fuentes: [ADR 013](../adr/013-season-datasets.md). Sin código ni datos cargados.

## Objetivo
Cargar 2025/26 y 2026/27 de las siete competiciones, y estadísticas por jugador desde 2022/23, sin alterar los datos con los que se evaluaron los modelos.

Fuera de alcance: temporadas anteriores a 2022/23, cuotas de apuestas, xG de terceros en los modelos y otras competiciones.

## Qué se midió
Muestras del 2026-12-28, leídas en una carpeta temporal.

| Comprobación | Resultado |
|---|---|
| 11footy contra la base, ligas 2022–2024 | 5.330 de 5.341 iguales; faltan 10 partidos; 1 distinto |
| 11footy contra la base, copas 2022–2024 | 1.326 de 1.326 por fecha y marcador a 90 minutos |
| 11footy contra openfootball, ligas 2025/26 | 1.751 de 1.751; un partido sin resultado en openfootball figura 0-0 en 11footy |
| Open Matchday contra openfootball, hasta el 2026-09-20 | 250 de 250 por fecha y marcador |
| Equipos emparejados por calendario | 260 de 263 |
| Jugadores con lesión reportada, candidato único en su plantilla | 2.379 de 2.656; 8 ambiguos; 269 sin candidato |

El partido distinto es Union Berlin–Bochum (2024-12-14): 1-1 en cancha y 0-2 por decisión posterior. 11footy guarda los dos; la base conserva el de cancha.

**Límite de esta evidencia:** en los jugadores comunes, 11footy y Open Matchday coinciden cerca del 100 %, salvo en minutos. Probablemente comparten origen, así que no se confirman entre sí. El candidato único de un jugador tampoco prueba que sea el correcto.

### Cobertura
| Dato | 2025/26 | 2026/27 |
|---|---|---|
| Resultados de liga | 11footy: 1.752 de 1.752; uno figura cancelado en openfootball | 11footy: 501, hasta el 8 de noviembre. Open Matchday: 754, hasta el 27 de diciembre |
| Champions con jugadores | 11footy: 207 de 281 | 11footy: 162, con fase previa. Open Matchday: 108 de 114, sin fase previa |
| Europa League con jugadores | 11footy: 189 de 271 | 11footy: 152, con fase previa. Open Matchday: 108 de 114, sin fase previa |
| Lesiones reportadas | No | Sólo API-Football |

Las ausencias de 11footy son deducidas de las planillas. No se importan como lesiones.

## Quién manda en cada dato
| Dato | 2022/23 a 2024/25 | 2025/26 | 2026/27 |
|---|---|---|---|
| Fecha, estado y resultado | API-Football | 11footy | API-Football, luego 11footy, luego Open Matchday |
| Alineaciones, eventos y estadísticas | 11footy, salvo los 4 partidos ya cargados | 11footy | 11footy, luego Open Matchday |
| Lesiones | API-Football | Sin datos | API-Football |

- Una fuente escribe una revisión si la mayor prioridad que observó la vigente es la suya o una menor. Cada observación se juzga contra lo que había en su momento, aunque se procese tarde; si es un resultado final, las posteriores de menor prioridad se vuelven a juzgar contra él y se agrega una revisión en su posición, sin adelantar `available_at`. Excepción: un resultado final de una fuente menor reemplaza a un partido que la mayor todavía muestra sin terminar, y un estado sin terminar nunca reemplaza al resultado final de otra fuente.
- Límite conocido: si API-Football nunca dio un resultado final y su observación sin terminar, más reciente, ya se procesó, un resultado de otra fuente observado antes y procesado después queda como historia. El detalle de las discrepancias también puede variar con el orden de llegada.
- Antes de importar se publican los calendarios pendientes de API-Football, para que el orden de llegada no cambie el resultado.
- En 2022/23 a 2024/25, ninguna fuente nueva escribe partidos ni resultados. Union Berlin–Bochum conserva su 1-1.
- Una diferencia de resultado se guarda como discrepancia y se muestra en el informe de importación.
- El detalle de un partido viene de **un solo** proveedor; no se mezclan jugadores de dos.

Hoy la vista `current_fixture_revisions` elige la última observación, sin mirar el proveedor, y la consulta de jugadores no lo filtra. Sin estas reglas, importar cambiaría resultados evaluados y contaría dos veces los partidos con dos fuentes.

## Flujo
```mermaid
flowchart LR
  A[Archivo fijado y SHA-256] --> B[bronze, local_import]
  B --> C[Validación]
  C -->|falla| Q[Cuarentena]
  C --> D[Emparejar equipos, partidos y jugadores]
  D -->|dudoso| R[Revisión manual]
  D --> E[Prioridad por dato]
  E --> F[silver]
  F --> G[Métricas y features]
```

- Archivos en `data/external/`, ignorado por Git, con manifiesto: origen, versión o commit, hash y hora de descarga.
- Descarga por comando manual, nunca desde la interfaz, sin clave y con tamaño máximo.
- SQLite se abre en modo de sólo lectura. El contenido es dato, nunca se ejecuta.
- `observed_at` es la hora de importación. La disponibilidad para features sigue el [ADR 011](../adr/011-historical-availability.md).
- Repetir la importación del mismo archivo no cambia nada.

## Emparejamiento
**Equipos.** Por coincidencia de calendario en varios partidos y relación uno a uno; el nombre sólo ayuda. Los que queden sin pareja pasan a revisión. Un equipo ya conocido conserva su nombre actual. Cuando API-Football trae un equipo que otra fuente ya creó en esa liga y temporada, se vincula si el nombre coincide sin ambigüedad; si no, el partido va a cuarentena en lugar de duplicarse.

**Partidos.** Misma temporada, mismo local, mismo visitante y fecha a no más de tres días. En la fase regular de una liga ese cruce es único, así que la fecha no limita. En los demás casos, si no cumple, pasa a cuarentena. Sólo se crea uno nuevo si no hay candidato. Esto se aplica también al calendario de API-Football, para que el seguimiento en vivo no duplique 2026/27.

**Jugadores.** Se une a un jugador existente sólo si:
1. hay un único candidato en el mismo equipo y temporada, por nombre completo o por inicial y apellido; y
2. ese candidato no jugó ningún partido para el que se lo reportó como baja segura.

En cualquier otro caso se crea un jugador aparte y se abre una revisión. Es preferible un duplicado visible a mezclar dos personas. Antes de aplicar la regla se revisa a mano una muestra de 100 uniones; con más de un error, no se unen automáticamente.

Cada vínculo guarda método, evidencia y fecha, y se puede deshacer.

**Jugadores de Open Matchday.** Se vinculan con los de 11footy por nombre completo dentro del mismo equipo y temporada. En los archivos del 2026-12-28, entre el 98 % y el 99 % de los nombres de cada liga coincide exactamente con un único jugador de 11footy, sin comprobar todavía el equipo. El resto se crea aparte con una revisión abierta.

## Equipo actual de un jugador
Hoy la lista de jugadores muestra todos los equipos vistos en cualquier dato, y casi todos salen de reportes de lesiones de 2024/25. Según las planillas de 11footy, de 3.322 jugadores de las cinco ligas en 2024/25, en 2026/27 (hasta el 8 de noviembre) 921 siguen en el mismo club, 668 están en otro club de esas ligas y 1.733 no aparecen en ellas.

- El equipo actual es el de su **planilla más reciente de la temporada en curso**, titular o suplente, de liga o copa europea, y se muestra con la fecha de ese partido.
- Un reporte de lesión nunca define el equipo actual.
- Sin planillas en la temporada en curso: «Sin partidos esta temporada en las competiciones cargadas». Sus equipos anteriores aparecen como historial, con temporada.
- La plantilla de un equipo son los jugadores cuyo equipo actual es ese.
- Límites: un fichaje aparece cuando figura en su primera planilla; quien no fue convocado no aparece. Open Matchday sólo trae a quienes jugaron, no a los suplentes sin minutos. No hay una fuente de fichajes.

### Implementación (2026-12-29)
- La temporada en curso sale del reloj: «Y» del 1 de julio de Y al 30 de junio de Y+1, en Bogotá (la misma definición de las predicciones y de la web). Entre temporadas, desde el 1 de julio nadie tiene equipo actual hasta que haya una planilla de la nueva.
- Desempate: con dos partidos al mismo inicio gana el de id mayor.
- El historial son los demás equipos vistos en planillas, estadísticas o reportes de lesiones. Un reporte posterior a la última planilla en otro club aparece ahí, no como equipo actual. Quien vuelve de una cesión no figura en el historial con su club actual.
- Contrato: [Equipo actual y plantilla](../api/01-contract.md#equipo-actual-y-plantilla-adr-013). Sin migración: las consultas leen primero las filas del jugador y después aplican `silver.preferred_fixture_detail`.

## Reglas de lectura
- **Marcador:** se usa el resultado en cancha, no el otorgado después. Los goles totales de 11footy incluyen la prórroga. En las copas se usa el marcador a los 90 minutos; si falta en un partido con prórroga, cuarentena.
- **Open Matchday en eliminatorias:** no separa la prórroga. Esos resultados no se publican hasta tener el marcador a 90 minutos de otra fuente.
- **Hora de Open Matchday:** usa una convención fija que puede desviarse una hora. Si difiere hasta 2 horas de la guardada, se conserva la guardada. Si difiere más, el partido se movió y vale la suya.
- **Open Matchday sólo termina partidos que ya existen:** no crea partidos, equipos ni competiciones, y conserva la jornada, la fase y el estadio guardados. Una fila que no corresponde a un único partido queda en cuarentena.
- **Marcador antes del inicio:** si el partido no había empezado al descargar, la fila va a cuarentena (`DQ_NOT_STARTED`).
- **Cambio de fecha sin hora:** a más de un día de la guardada y sin ninguna fila con hora, va a cuarentena (`DQ_MOVED_NO_TIME`); no se inventa la hora.
- **Nombres de Open Matchday:** no trae IDs. Cada nombre se vincula por competición con el calendario y los marcadores comunes. Un mismo equipo puede venir escrito de dos formas, según la fuente de la fila; se vincula una sola y la fila repetida con la otra queda en cuarentena. Dos filas de un mismo partido con el mismo marcador son un resultado; si difieren, no se publica ninguna.
- **Minutos jugados:** las dos fuentes difieren a menudo. No se combinan en un mismo total sin indicarlo.
- **Vacío:** desconocido, nunca cero. Un partido sin jugar no publica marcador aunque el archivo lo traiga (ocurre en uno de marzo de 2027). Si openfootball contradice un resultado de 2025/26, el partido va a cuarentena (Nantes–Toulouse, 2026-05-17).
- **Tiros por equipo:** 11footy tiene dos conteos. Se usa el del informe oficial en ligas y el del seguimiento en copas, con la definición guardada.
- **xG de 11footy:** modelo propio de la fuente. Se guarda identificado y no se mezcla con el de API-Football ni entra en los modelos.
- **Excluido de Open Matchday:** xG, xGOT, xA, ocasiones claras, tiros y toques en el área, córners por tiempo y cuotas.

## Cambios en la base
Migración 0015, reversible mientras no haya datos importados:

| Cambio | Para qué |
|---|---|
| `metadata.entity_links` | Método y evidencia de cada emparejamiento |
| `metadata.source_discrepancies` | Diferencias entre fuentes por partido y campo |
| Vista de detalle preferido por partido | Un solo proveedor en pantallas y totales |

`team_match_metrics-1` sigue leyendo tiros y xG sólo de API-Football, así que las métricas de 2022 a 2024 no cambian. En las temporadas nuevas esos dos campos quedan vacíos hasta una versión 2, que se decidirá aparte.

## Modelos
- 2025/26 se declara **test sellado**. Las importaciones y pantallas pueden usar sus resultados; ningún análisis ni elección de modelo puede leerlos antes de la apertura.
- La apertura es única y queda registrada, con modelos, hiperparámetros y criterios congelados antes.
- 2024/25 ya se abrió: no vuelve a servir como test ni para elegir.
- 2026/27 no se usa para evaluar mientras esté en curso.
- El código actual supone una sola temporada sellada; hay que adaptarlo y probar que 2024/25 no se pueda reabrir por accidente.

La evaluación en vivo del Sprint 09 mantiene sus reglas: ajuste con 2022/23 y validación con 2023/24. Lo que cambia es la predicción de partidos actuales, porque la fuerza de los equipos incluirá los resultados posteriores a mayo de 2025.

## Pantallas
- 2026/27 pasa a ser la temporada por defecto, con el rótulo «En curso» y la fecha del último dato.
- Cada bloque muestra su fuente. Se añade la atribución a 11footy y Open Matchday.
- Los partidos sin estadísticas de jugadores aparecen como «sin datos», no con ceros.

## Entregas
| Entrega | Contenido | Depende de |
|---|---|---|
| A | Lectores de 11footy y openfootball, migración 0015, equipos y resultados de 2025/26 y 2026/27 | — |
| B1 | Regla de vínculo de jugadores y muestra de 100 para revisar, sin escribir en la base | A |
| B2 | Jugadores, alineaciones y estadísticas de 2025/26 y 2026/27 con 11footy y, desde el 8 de noviembre, Open Matchday (incluye C2); equipo actual en la API y en las pantallas de jugadores y equipos | B1 |
| B3 | Lo mismo para 2022/23 a 2024/25 (jugadores cargados), y eventos de todas las temporadas | B2 |
| C1 | Resultados de 2026/27 con Open Matchday: comando que baja la última versión y anota su commit y SHA-256 | A |
| D | Resto de las pantallas y atribución | B3 |
| F | Prueba de variables de jugadores en los modelos, con 2022/23 y 2023/24 | B3 y diseño aparte |
| E | Apertura única de 2025/26 | A y autorización aparte |

### Ensayo de la entrega A (2026-12-28)
En una copia de la base principal, con los archivos descargados por el comando:

| Medida | Resultado |
|---|---|
| Partidos creados | 4.510 (2.303 de 2025/26 y 2.207 de 2026/27) |
| Vínculos | 260 equipos, 9 códigos de competición y 3 partidos que API-Football ya había publicado |
| Cuarentena | 1: Nantes–Toulouse 2026-05-17, contradicho por openfootball |
| Resultados de fase regular de 2025/26 sin control | 0 |
| 2022/23 a 2024/25 | Métricas, features, revisiones y nombres de equipo idénticos a los de la base principal |
| Segunda importación | Ningún cambio en silver |
| Tiempo y tamaño | Alrededor de 1 minuto; unos 4 MB más |

Un primer ensayo creó cuatro equipos repetidos (Hull City, Hamburgo, Elversberg y Levadia) y un partido duplicado. Hull City se reconoce ahora por el calendario de la temporada en curso; los otros tres están fijados en `configs/datasets.yaml`. La simulación avisa de equipos nuevos con el mismo nombre que uno existente, pero no de los que se escriben distinto.

### Carga de la entrega A en la base principal (2026-12-29)
Respaldo completo restaurado antes en una copia idéntica. Mismos conteos que en el ensayo: 4.510 partidos nuevos, 272 vínculos y 1 partido en cuarentena. Las métricas suman 6.234 filas.

- 2022/23 a 2024/25: partidos, revisiones, métricas, features, predicciones y nombres de equipos idénticos a los del respaldo.
- Sin partidos duplicados ni equipos con el mismo nombre.
- 2026/27 tiene 2.210 partidos, 814 de ellos terminados. El último resultado es del 2026-11-08 en las ligas, del 2026-11-04 en la Champions League y del 2026-11-05 en la Europa League.

Cada entrega se ensaya en una copia de la base. Cargar la base principal requiere respaldo y autorización aparte. No se carga 2026/27 en la principal antes de que la pantalla la rotule «En curso».

A se hace antes de la entrega 3 del Sprint 09, porque actualiza la fuerza de los equipos que usa la predicción.

El 2026-12-29 el usuario adelantó C1 y las predicciones de próximos partidos a la entrega B: sin los resultados posteriores al 8 de noviembre, la fuerza de los equipos queda atrasada.

### Comprobación previa a C1 (2026-12-29)
Archivos de resultados del commit `78c68c6`, comparados con la base principal en modo de sólo lectura: 644 partidos comunes con el mismo marcador y ninguno distinto. Con 326 resultados nuevos no queda pendiente ningún partido anterior a ese día. Los dos archivos de copas repiten seis partidos cada uno, con otros nombres de equipo y fuente `espn`.

### Carga de C1 en la base principal (2026-12-29)
Con respaldo restaurado y comparado antes: 326 resultados nuevos, 644 ya iguales, ninguna discrepancia y 12 filas repetidas de copas en cuarentena. Las temporadas 2022/23 a 2025/26, las features y las predicciones quedaron idénticas. Sin partidos duplicados ni pendientes anteriores a ese día.

### Ensayo de la entrega B2, datos (2026-12-29)
`import-players` en una copia nueva de la base principal (`football_players_rehearsal_test`), con los archivos fijados de 11footy. La base principal no se cargó.

Alcance de esta parte: sólo 11footy. Open Matchday se ensayó después (sección siguiente). El equipo actual y las pantallas se implementaron después ([Equipo actual de un jugador](#equipo-actual-de-un-jugador)).

| Medida | Resultado |
|---|---|
| Partidos con planilla | 3.116 (2.303 de 2025/26 y 813 de 2026/27) |
| Jugadores de API-Football vinculados | 2.440 de 2.723 |
| Jugadores nuevos | 6.337 |
| Vinculados que pasan de inicial a nombre completo | 2.171 |
| Revisiones de jugadores abiertas por duda | 30 |
| Cuarentena | 3: `DQ_FIXTURE_MATCH` 1 y `DQ_UNPLAYED` 1 en Ligue 1, `DQ_BOTH_TEAMS` 1 en Serie A |
| Partidos con dos proveedores, jugadores repetidos o en dos equipos | 0 |
| Resultados, partidos, features, métricas y predicciones | Idénticos a los de antes de importar |
| Segunda importación | Ningún cambio en ninguna tabla |
| Participantes por equipo y partido | De 11 a 17; 135 con 17 (seis cambios) |
| Goles de jugadores más autogoles contra el marcador | 7 no cuadran de 2.960 partidos con dato de goles; 156 sin dato (140 de clasificación europea 2025 con goles en el marcador) |
| Tiempo | Unos 2 minutos la simulación y la carga; 40 segundos la repetición |
| Lista de jugadores sin búsqueda | Unos 2,4 s en la copia; antes de importar no se midió. Con el equipo actual, mediana de unos 0,1 s |

Ceros que no son datos:
- `shots_faced` vale 0 en todos los partidos: la fuente no lo recoge y no se importa.
- Si un equipo suma 0 tiros, 0 faltas cometidas y 0 recibidas en un partido, quedan desconocidos sus tiros, tiros a puerta, faltas, pases clave, fueras de juego y paradas. Pasa en 196 equipos-partido de clasificación europea 2026. Sus goles, asistencias, autogoles, goles encajados y tarjetas sí se conservan: en los 98 partidos el máximo de goles encajados coincide con el marcador, y los goles cuadran en 87 de los 89 con goles.
- En las copas europeas `key_passes` viene vacío: no tiene filas.
- No hay otra estadística en 0 en toda una competición y temporada.

Nombres y cobertura:
- Un jugador vinculado cuyo nombre guardado lleva inicial se muestra con el nombre completo de 11footy; se puede buscar por los dos y `unlink-player` lo revierte. También cambia en las respuestas de 2022-2024.
- Los 7 partidos que no cuadran se dejan como los trae la fuente; el comando informa cuántos son.
- Sólo quienes jugaron tienen estadísticas. En las copas europeas 11footy trae suplentes que entraron sin fila de estadística: quedan sin datos, no en cero.

### Ensayo de la entrega B2, Open Matchday (2026-12-29)
`import-players` con los archivos del commit `1ff0131` en una copia nueva de la base principal (`football_om_reh_test`, migrada a 0017), que carga 11footy y Open Matchday en la misma transacción. También se ensayó sobre la copia que ya tenía 11footy. La base principal no se cargó.

Reglas:
- Sólo entra un partido que no tenga planilla ni estadísticas de API-Football o 11footy. Si 11footy lo cubre después, se lee 11footy.
- El equipo de cada fila sale de `side` con `home` y `away`, que usan la grafía de los resultados. La columna `team` usa otra grafía y no se lee.
- Ocho grafías de copas europeas sin vínculo están revisadas en `open_matchday.aliases`, cada una con una fila repetida de resultados (misma fecha, marcador y rival).
- El cruce con el partido guardado es el de `import-results`. Los archivos no traen marcador: los goles se cuentan contra el guardado.
- Un jugador se une a uno de 11footy por nombre completo en el mismo equipo en 2026/27, con un único candidato que nadie más reclama. Un homónimo dudoso, también de 2025/26 en ese equipo, abre una revisión sin unir.
- No se importan xG ni `shots_faced` (0 en todas las filas). Las paradas sólo se guardan para porteros o si no son 0; los goles encajados, para todos, como en 11footy.

| Medida | Resultado |
|---|---|
| Partidos con planilla de Open Matchday | 327 (del 2026-11-20 al 2026-12-27, más uno de Serie A del 2026-09-06 que 11footy tiene en cuarentena) |
| Partidos de sus archivos que quedan con otra fuente | 643 de 970 |
| Partidos terminados de 2026/27 sin planilla | 0 |
| Jugadores vinculados a 11footy | 2.738 |
| Jugadores nuevos | 44; 9 con revisión abierta |
| Jugadores de Open Matchday vinculados con revisión de jugador abierta | 16 (revisiones anteriores de 11footy) |
| Cuarentena y nombres de equipo sin vincular | 0 |
| Goles que no cuadran | 0 |
| Equipos-partido sin ningún tiro ni falta | 0 |
| Jugadores dos veces en un partido, en dos equipos o partidos con dos proveedores | 0 |
| Partidos, revisiones, equipos, features, métricas y predicciones | Idénticos a los de antes |
| Segunda importación | Ningún cambio en ninguna tabla |
| Tiempo | Alrededor de 1,5 minutos la carga completa; 40 segundos la repetición |

Se leyó una muestra de 40 uniones (`artifacts/player_links/`, ignorada por Git). Los nombres de ambas fuentes coinciden en todas y no se vio ninguna errónea; esto no prueba que sean la misma persona.

Límites:
- Con una descarga nueva, sólo se guarda el partido cuyas filas cambiaron.
- De los 44 nuevos, 9 tienen un homónimo en su equipo y son duplicados probables o dudosos; Pedrinho (Shakhtar) queda como un tercer ID.
- Quien debute en Open Matchday y aparezca después en una versión nueva de 11footy tendrá dos fichas, sin revisión automática.
- Si API-Football publica sólo la alineación de un partido ya cargado, se sigue leyendo Open Matchday: primero va quien tiene estadísticas.
- El partido Rayo Vallecano–Athletic Club del 2026-12-09 trae 19 jugadores de Athletic; se deja como viene.

### Carga de la entrega B2 en la base principal (2026-12-29)
Autorizada por el usuario. Respaldo restaurado antes en una copia idéntica (47 tablas) y ensayo completo sobre esa copia; la carga dio el mismo informe y los mismos conteos.

- Migración 0017 y unos 4 minutos de carga. La base pasa de 63 a 283 MB.
- 6.381 jugadores nuevos (9.104 en total), 3.443 partidos con planilla importada y 3 en cuarentena.
- Todos los partidos terminados de 2026/27 tienen planilla. Ningún jugador repetido en un partido.
- Sólo cambiaron las tablas de jugadores, planillas, estadísticas de jugadores y registro de la carga. Partidos, resultados, equipos, métricas, features y predicciones quedaron idénticos.

### Ensayo de la entrega B3, jugadores (2026-12-29)
`import-players` con los archivos fijados de 11footy en una copia nueva de la base principal (`football_b3t4_test`, ya con B2). La base principal no se cargó. Los eventos quedan para otra parte de B3.

Reglas:
- Un partido de 2022/23 a 2024/25 sólo gana el ID de 11footy, con método y evidencia en `metadata.entity_links`. Se busca por competición, temporada, equipos vinculados y fecha (como en los demás emparejamientos), uno a uno, y sólo si la planilla coincide en equipos y marcador. No se crea ni cambia ningún partido, resultado, equipo ni revisión.
- Un partido con estadísticas de API-Football conserva sólo las suyas: gana el ID y no se guarda la planilla de 11footy.
- Tres clubes de fase previa sin vínculo (La Fiorita, Tre Penne y Atlètic Club d'Escaldes) se añadieron a las parejas revisadas de `configs/datasets.yaml`: cada uno jugó un solo partido, contra un rival vinculado, con la misma fecha y marcador. `import-players` aplica esas parejas.

Ceros que no son datos (por equipo y partido):
- En 2022/23 las paradas están sin recoger en muchos partidos: un equipo suma 0 aunque el rival tuvo tiros a puerta que no fueron gol. Se dejan desconocidas. Con la misma regla en 2023/24 y 2024/25 casi no cambia nada.
- Si un equipo suma 0 goles encajados y el rival marcó, quedan desconocidos.
- La regla también vale para planillas nuevas de 2025/26 y 2026/27. Las ya cargadas no se reescriben, así que una base cargada desde cero difiere en unos pocos equipos-partido.
- No hay otra estadística en 0 en toda una competición y temporada. `key_passes` viene vacío en las copas.

| Medida | Resultado |
|---|---|
| Partidos terminados de 2022/23, 2023/24 y 2024/25 | 2.218, 2.145 y 2.304 |
| Con planilla de 11footy | 2.216, 2.139 y 2.294 |
| Con el detalle de API-Football | 4 (2024/25) |
| Sin planilla | 14: 10 promociones de Bundesliga y Ligue 1 que 11footy no tiene y 4 en cuarentena |
| Partidos vinculados | 6.653 (incluye los 4 de API-Football) |
| Cuarentena nueva | `DQ_BOTH_TEAMS` 4: Maccabi Haifa–Young Boys (ida y vuelta, 2023) y Monza–Venezia (ida y vuelta, 2024/25) |
| Jugadores nuevos | 5.026 (14.130 en total); ningún vínculo nuevo con API-Football |
| Revisiones de jugadores nuevas | 7 |
| Titulares | 11 en todos los equipos-partido salvo 2 de 2022/23, con 10 |
| Jugadores dos veces o en dos equipos en un partido; partidos con dos proveedores leídos | 0 |
| Goles que no cuadran en 2022-2024 | 3 (La Liga 2022, Ligue 1 2023 y Champions 2024) |
| Equipos-partido sin estadísticas de la fuente (casi todos de fase previa; 10 de La Liga 2022) | Sólo tienen minutos |
| Paradas conocidas, sobre los equipos-partido con datos | 76 % en 2022/23, 96 % en 2023/24 y 95 % en 2024/25 |
| Partidos, revisiones, equipos, nombres de equipo, features, métricas y predicciones | Idénticos a los de antes |
| Segunda importación | Ningún cambio en ninguna tabla |
| Tiempo y memoria | Unos 5 minutos la simulación y 6 la carga; de 40 segundos a 2 minutos la repetición; pico de 1,1 GB |
| Tamaño | De 285 a unos 720 MB compactada |

Cambiaron sólo: `bronze` (payloads, observaciones y cuarentena); en `metadata`, cobertura, calidad, ejecuciones, vínculos y revisiones; en `silver`, los ID externos de partidos, equipos y jugadores, los jugadores y sus nombres, las planillas, las estadísticas y sus snapshots.

Con tres veces más partidos con detalle, las consultas de jugadores tardaban hasta 3 s. Ahora leen primero las filas del jugador y sólo resuelven el proveedor de sus partidos. En la copia, las medianas quedan en unos 0,15 s la lista, 0,1 s el detalle y la plantilla, y 0,3 s la búsqueda de dos letras; antes de esta carga eran 0,15, de 0,5 a 0,8, 0,15 y 0,7 s. No hay migración.

Límites:
- 11footy a veces da un mismo ID a dos personas: aparecen en dos clubes en días casi iguales. Se vieron 8 casos (entre ellos Andrea Carboni, Mohamed Ali Camara e Ibrahima Sissoko), y puede haber más sin partidos tan cercanos. `unlink-player` separa fuentes, no esas dos personas.
- Jugadores con el mismo nombre en el mismo equipo y temporada: de 9 pares antes a 16 después; 4 tienen revisión abierta.
- Se leyó el historial de 40 jugadores con planillas a ambos lados de 2025 (`artifacts/player_links/`, ignorada por Git): los recorridos son verosímiles; esto no prueba que cada unión sea correcta.

### Carga de la entrega B3, jugadores, en la base principal (2026-12-31)
Autorizada por el usuario. Respaldo restaurado antes en una copia idéntica (47 tablas) y ensayo completo sobre esa copia; la carga dio el mismo informe y los mismos conteos.

- 5.026 jugadores nuevos (14.130 en total) y 6.653 partidos vinculados. La base pasa de 283 a 715 MB.
- Partidos, revisiones, equipos, métricas, features y predicciones quedaron idénticos, igual que el equipo actual de los 5.271 jugadores que tienen uno.
- Una planilla de 11footy que contradice a un partido cubierto por API-Football queda en cuarentena, con su motivo. No hubo ningún caso.
- Con el servidor real: lista y búsqueda por nombre en unos 0,3 s, detalle y plantilla en 0,2 s, y búsqueda de dos letras en 0,6 s.

## Pruebas
- Lectores con archivos sintéticos: columnas faltantes, vacíos, prórroga, penales, partido suspendido y archivo alterado.
- Emparejamiento: homónimos, cambio de club a mitad de temporada, partido aplazado y dos cruces iguales en una copa.
- Prioridad: una fuente menor no reemplaza a una mayor, en cualquier orden de llegada.
- Repetición de la importación sin cambios y fallo a mitad sin datos parciales.
- Huella de resultados, métricas y features de 2022 a 2024 idéntica antes y después.
- Suma de goles por jugador y propia puerta contra el marcador.
- Calendario en vivo de API-Football sobre un partido ya importado: sin duplicado.

## Riesgos
| Riesgo | Respuesta |
|---|---|
| 11footy no declara su origen | Copia fija, comparación con la base y openfootball; uso local |
| Una fuente deja de actualizarse | Fecha del último dato visible; API-Football sigue con el calendario |
| Unir a dos jugadores distintos | Doble condición, muestra manual y vínculo reversible |
| Mirar 2025/26 antes de la apertura | Lista de temporadas permitidas y registro de aperturas |
| Volumen mayor en la base | Medir tamaño y tiempos en el ensayo antes de la principal |

## Decisiones aprobadas
1. Usar 11footy aunque no declare de dónde obtiene los datos, sólo en local.
2. Prioridad por dato de la tabla anterior, sin tocar los resultados de 2022/23 a 2024/25.
3. 2025/26 como test sellado con una única apertura.
4. 2026/27 como temporada por defecto, rotulada «En curso». Reemplaza la regla aprobada en el [diseño de S09](../sprints/09-real-time-analytics/DESIGN.md), que lo evitaba porque la temporada iba a quedar incompleta.
5. Importar desde 2022/23 y no desde 2001.

### Medición de la entrega B1 (2026-12-29)
`python -m src.pipelines.datasets.cli link-players` sobre la base principal en modo de sólo lectura, sin escribir en ella. Tarda alrededor de 1 minuto. La muestra queda en `artifacts/player_links/`, ignorada por Git.

| Medida | Resultado |
|---|---|
| Jugadores de API-Football | 2.723 |
| Vinculados | 2.440: 2.156 por inicial y apellido, 284 por nombre completo |
| Sin candidato | 256 |
| Contradichos por una baja segura | 14 |
| Varios candidatos | 10 |
| Candidato reclamado por dos jugadores | 3 |
| Vinculados sin ninguna baja que comprobar | 184 |

Comprobaciones sobre las 2.440 uniones: de 168 que se podían cotejar con alineaciones de API-Football, ninguna la contradice; ningún otro jugador de las plantillas históricas de 11footy compite por el mismo nombre; en 21, el candidato no figura en las planillas de uno de los equipos reportados. Nada de esto prueba que una unión sea correcta: falta la revisión manual de la muestra.

Los jugadores sin candidato no aparecen en ninguna planilla de su equipo en la temporada o se conocen por otro nombre (apodo, nombre de una sola palabra, segundo apellido). La regla no se relajó.

Los nombres salen de `players.db.xz`, ahora fijado en `configs/datasets.yaml`.
