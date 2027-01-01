# ADR 013-season-datasets: Conjuntos de datos para 2025/26, 2026/27 y jugadores

Estado: aceptada por el usuario. Fecha: 2026-12-28. Amplía el [ADR 003](003-sources.md).

## Contexto
El plan gratuito de API-Football sólo entrega por temporada 2022 a 2024 y cobra una solicitud por partido y tipo de detalle. Los datos terminan en mayo de 2025 y sólo cuatro partidos tienen estadísticas de jugadores. Las fuentes evaluadas y sus medidas están en el [diseño](../data/07-season-import.md).

## Decisión
- **11footy**: fuente principal de 2025/26, de 2026/27 hasta su fecha de publicación y del detalle por jugador desde 2022/23. Se usa una publicación fija, verificada con SHA-256.
- **Open Matchday**: resultados y jugadores de 2026/27 posteriores a esa publicación. Se fija el commit de cada descarga.
- **openfootball**: control de resultados de liga de 2025/26. No publica datos en silver.
- **API-Football** conserva los resultados de 2022 a 2024, el calendario diario, el seguimiento en vivo y las lesiones.
- Un solo proveedor manda sobre cada dato de un partido. Las diferencias se registran; no se promedian ni se resuelven por orden de llegada.
- 2025/26 se reserva como test sellado, con una única apertura.

## Alternativas descartadas
- Flashscore, directo o por MCP: sus condiciones prohíben extraer datos sin permiso.
- football-data.org: sin Europa League ni jugadores en el plan gratuito.
- Sólo openfootball: 2026/27 se detiene el 20 de septiembre y no hay copas ni estadísticas de jugadores.
- Reunir el detalle con API-Football: miles de solicitudes con un cupo general de 40 diarias.

## Consecuencias
- 11footy no declara el origen de sus datos y tiene una sola publicación. Puede desaparecer o no actualizarse; se conserva la copia local.
- Open Matchday combina ESPN, Flashscore y FotMob, entre otras. Se excluyen las columnas que atribuye a Flashscore o FotMob y todas las cuotas de apuestas.
- Licencias: uso personal y no comercial, con atribución. Los datos no se suben al repositorio.
- Se añade una tarea de emparejamiento de equipos y jugadores, con revisión manual de los casos dudosos.
- El alcance de fuentes de `AGENTS.md` incluye estos conjuntos de datos.

## Verificación
Comparación con los 6.667 partidos guardados, ensayo completo en una copia de la base y huella de los datos de 2022 a 2024 idéntica antes y después.

## Ampliación del 2026-12-31
Aprobada por el usuario. Los eventos de 11footy de las temporadas 2010/11 a 2021/22, incluidos en los mismos archivos fijados, se usan sólo para medir el perfil de goles por minuto y el efecto de una expulsión ([diseño](../ml/04-in-play.md)). No entran en la base ni en los modelos previos al partido.
