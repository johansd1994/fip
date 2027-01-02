# Predicción en vivo con expulsiones

Estado: aprobado por el usuario el 2026-12-31; T3a implementada y medida, con las dos reglas aceptadas ([resultados](#evaluación-de-t3a)). Es la entrega T3 de las [tarjetas](03-cards.md) y la entrega 3 del [Sprint 09](../sprints/09-real-time-analytics/DESIGN.md#predicción-en-vivo). Cambia decisiones de ese diseño, indicadas abajo.

## Objetivo
Recalcular la probabilidad de ganar, empatar o perder durante el partido con el marcador, el minuto y los expulsados.

## Qué se exploró
Eventos con minuto de 11footy, ya descargados. 23.650 partidos de las cinco ligas, de 2010/11 a 2022/23; se descartaron 53 cuyos goles no suman el marcador. Hay 4.389 con alguna roja. **2023/24, 2024/25 y 2025/26 no se leyeron.**

Goles por minuto frente a los esperados con once contra once, con la misma localía, tramo del partido, diferencia de goles y fuerza de los equipos (intervalo del 95 % por partido):

| Situación | 2010/11 a 2021/22 | 2022/23, sin ajustar con ella |
|---|---|---|
| Equipo con uno menos | × 0,57 [0,53, 0,61] | × 0,53 [0,41, 0,66] |
| Su rival | × 1,61 [1,56, 1,67] | × 1,76 [1,56, 1,98] |
| Equipo con dos menos | × 0,30 [0,17, 0,44] (con 2022/23) | |
| Su rival | × 2,02 [1,68, 2,35] (con 2022/23) | |

- Casi igual para local y visitante. Por tramos, el rival varía entre × 1,5 y × 1,9; con esta muestra no se justifica un factor por minuto.
- Un local que gana por un gol y sufre una roja entre los minutos 46 y 75 terminó ganando el 58 % de las veces (82 de 141). Sin rojas y con esa ventaja en el minuto 60, el 76 % (3.221 de 4.248).
- La fuerza de cada equipo usa toda su temporada: sirve para describir el efecto, no para predecir. La validación sólo usa datos anteriores a cada partido.

## Modelo
`goles finales = goles actuales + Poisson(λ × proporción de goles que falta × factor por expulsados)`

- `λ`: los goles esperados del pronóstico guardado antes del inicio (M3). Sin pronóstico guardado, no hay predicción en vivo.
- Proporción que falta: perfil de goles por minuto hasta 2021/22, con el descuento incluido en los minutos 45 y 90.
- Factores: los de la tabla, ajustados hasta 2021/22. Uno, o dos o más, de diferencia; con igual número de jugadores, 1.
- Es una versión nueva, en fase `in_play` y como candidata. No toca al campeón previo al partido.

## Cambios al diseño del Sprint 09
| Antes | Propuesto | Motivo |
|---|---|---|
| Sin predicción desde una expulsión | Predicción con el factor, si pasa la validación | Ahora hay datos propios para medirlo |
| Evaluación sólo en el descanso | También en los minutos 15, 30, 60 y 75 | Los eventos traen el minuto |
| Fuerza de los equipos a mayo de 2025 | La del pronóstico previo, ya con 2026/27 | Las temporadas que faltaban están cargadas |

Siguen igual: sin predicción desde el minuto 90 (no se conoce el descuento), ni en copas, ni con el partido suspendido.

## Datos
- Se usan temporadas de 11footy anteriores a 2022/23, que el [ADR 013](../adr/013-season-datasets.md) no contempla. Sólo para el perfil por minuto y los factores: no entran en la base ni en los modelos previos al partido.
- El ajuste lee los archivos ya fijados y deja un artefacto versionado con los factores, sus intervalos y el hash de las fuentes. Sin descargas ni migración.
- Una roja a alguien del cuerpo técnico o del banco no quita un jugador: sólo cuenta quien estaba en el campo. La exploración no lo separó; el ajuste sí.

## Regla de validación, escrita antes de medir
2023/24, una sola vez, con M3 ajustado antes de cada partido:

1. **¿Sirve en vivo?** En los minutos 15, 30, 45, 60 y 75, LogLoss del resultado frente a la predicción previa. Se acepta si la mejora media, con un intervalo del 95 % por partido, excluye el cero.
2. **¿Sirve el factor?** En los partidos con una roja antes del minuto 90, desde el minuto siguiente y en los cortes posteriores, frente al mismo modelo sin el factor. Con el mismo criterio. Si no pasa, se mantiene la suspensión tras una expulsión.
3. Se informan también la calibración y la comparación con la frecuencia histórica de cada marcador y minuto, gane quien gane.

## Entregas
| Entrega | Contenido |
|---|---|
| T3a | Ajuste, modelo y validación. Sin pantalla ni base |
| T3b | Cálculo en el worker en vivo y pantalla `/live` (entregas 3 y 4 del Sprint 09), sólo si T3a pasa |

### Diseño de T3b
Tres partes, cada una con sus pruebas: **cálculo** en el worker, **API** y **pantalla**. Las rutas, el WebSocket y la pantalla son los del [Sprint 09](../sprints/09-real-time-analytics/DESIGN.md#api).

| Tema | Decisión |
|---|---|
| Registro | `in_play.cli register --write` da de alta la versión de `configs/in_play.json` en `ml.model_versions`, fase `in_play`, candidata. Exige que las dos reglas estén aceptadas para esa misma versión. Sin `--write` sólo informa |
| Cuándo se calcula | Después de guardar cada estado, para el último estado de cada partido que aún no tenga predicción. Un reinicio completa lo que faltó y no repite |
| `λ` | El último pronóstico M3 de `ml.upcoming_predictions` publicado antes del inicio. Nunca uno posterior |
| Minuto | `1H` y `2H`, el informado, con 45 como máximo en el primer tiempo y 46 como mínimo en el segundo; `HT`, 45 |
| Sin predicción | Copas, sin pronóstico previo, minuto 90 o más, marcador o minuto desconocidos, minuto que retrocede, y cualquier otro estado del partido. Siempre con su motivo |
| Rojas desconocidas | Sin predicción. El Sprint 09 preveía probabilidades con aviso, pero el factor necesita el dato, y las cuatro consultas medidas siempre trajeron los eventos |
| Contador de rojas | El del proveedor en vivo, por jugador. No permite saber si un expulsado estaba en el banco: en 2010/11 a 2022/23 fueron 118 expulsiones, cerca del 3 %. Se muestra como límite |
| Falla del cálculo | No detiene el seguimiento: el estado queda guardado y el cálculo se reintenta en la vuelta siguiente, sin frenar a los demás partidos |
| Ensayo | Repetición sintética en una base `_test`. El proveedor real necesita autorización aparte |

### Estado de T3b
Cálculo en el worker y [API](../api/01-contract.md#en-vivo-s09) implementados el 2026-12-31 y probados con datos sintéticos en bases `_test`. La [pantalla](../sprints/09-real-time-analytics/DESIGN.md#pantalla) se implementó el mismo día. La versión `in_play-261a26697bc2` se registró en la base principal el 2027-01-01.

| Tema | Cómo quedó |
|---|---|
| Motivos | `cup_match`, `status_not_in_play`, `minute_regressed`, `no_pre_match_forecast`, `unknown_minute`, `minute_90_or_later`, `unknown_score`, `unknown_cards`, en ese orden de prioridad |
| Métricas del registro | LogLoss en vivo por minuto (`minute_15` a `minute_75`). La media de los cinco no se guarda como `all`: no es comparable con el LogLoss previo al partido |
| Fallback | La versión no tiene: sin sus datos no hay predicción |
| Estados anteriores al registro | La primera ejecución predice el último estado de cada partido del proveedor, aunque ya haya terminado |

## Límites
- El proveedor tarda unos minutos y el plan permite una consulta cada cinco: la predicción llega después de la expulsión.
- El efecto es un promedio. No distingue quién fue expulsado ni los cambios del entrenador.

## Evaluación de T3a

### Decisiones fijadas antes de medir
Escritas en código y aquí antes de leer eventos, pronósticos o resultados de 2023/24.

| Tema | Decisión |
|---|---|
| Corte en el minuto t | Conoce los eventos de minuto menor o igual que t; una roja en t ya cuenta |
| Minutos | El descuento queda dentro de 45 y 90; un evento del segundo tiempo vale como mínimo 46 |
| Regla 1 | Por partido, la media de los cortes 15, 30, 45, 60 y 75. Se acepta si el extremo inferior del intervalo de la mejora frente a la campeona es mayor que cero. Frente a M3 se informa |
| Regla 2 | Partidos cuya primera expulsión es anterior al 90: cortes en el minuto siguiente y en los estándar posteriores (sin repetir). Por partido, la media de esos cortes. Una roja desde el 89 no deja corte y se cuenta aparte |
| Intervalos | Remuestreo de partidos (1.000 réplicas, semilla 42), no de cortes ni de fechas |
| Frecuencia histórica | De 2010/11 a 2021/22, por corte y diferencia de goles (recortada a ±3), con un caso añadido a cada resultado |
| Calibración | Diez tramos de igual ancho por resultado, con los cinco cortes juntos |
| Partidos excluidos | Sin mapeo a 11footy, con eventos descartados o con marcador final distinto del guardado |

**Ajuste.** Exposición por minuto = goles esperados de once contra once con la misma localía, tramo (seis de 15 minutos, más 45 y 90 aparte) y diferencia de goles (recortada a ±2), por la fuerza de la temporada completa sin ese partido (encogida con 6 partidos de promedio de liga). El intervalo de cada factor remuestrea partidos con esas tasas fijas.

**Perfil.** Uno solo para local y visitante: sus perfiles difieren como máximo 1,4 puntos.

**Expulsiones.** Se unen las capas `summary` y `play_by_play`, una vez por jugador. Cuenta quien fue titular o entró, y no salió más de un minuto antes: la fuente suele cerrar al expulsado un minuto antes de la tarjeta. Un partido se descarta si una expulsión no se puede ubicar: sin minuto, sin jugador identificado, o marcada en la planilla sin evento.

**Artefacto.** `configs/in_play.json`, versionado en git. Sólo lleva números derivados (ninguna fila del proveedor), el hash de los cinco archivos y el del código; `artifacts/` está ignorado y no llegaría a producción.

### Resultados
Versión `in_play-261a26697bc2`. Ajuste: 21.720 partidos de 2010/11 a 2021/22 (3.995 con expulsión); 2022/23, 1.826, sólo como contraste. Validación en 2023/24 contra `m3-51a3e9a9f730` y `m1-51a3e9a9f730`, mirada una vez.

Se descartaron 104 partidos de 2010/11 a 2022/23: 40 cuyos goles no suman el marcador, 31 con una expulsión sin jugador identificado, 30 marcadas en la planilla sin evento, 2 con un gol inutilizable y 1 sin minuto. Además, 118 expulsiones fueron de alguien que no estaba en el campo y no cuentan. En 2023/24 se evaluaron 1.751 de 1.752 partidos; faltó 1 cuyos goles no suman.

**Factores**

| Situación | 2010/11 a 2021/22 | 2022/23 |
|---|---|---|
| Uno menos | × 0,57 [0,53, 0,60] | × 0,55 [0,43, 0,68] |
| Su rival | × 1,63 [1,58, 1,69] | × 1,79 [1,58, 2,00] |
| Dos o más menos | × 0,19 [0,08, 0,31] (9 goles, 149 partidos) | 2 goles, sin utilidad |
| Su rival | × 2,17 [1,83, 2,53] | × 3,06 [1,41, 5,27] |

La exploración daba × 0,30 con dos menos. Al contar también las rojas del banco y del cuerpo técnico, este código da × 0,29: la diferencia es ese filtro.

**Regla 1, ¿sirve en vivo? Aceptada.** LogLoss medio de los cinco minutos: en vivo 0,7974; campeona 0,9826; M3 0,9869; frecuencia histórica 0,8460.

| Minuto | En vivo | Historia | Mejora sobre la campeona |
|---|---|---|---|
| 15 | 0,9540 | 1,0317 | 0,029 [0,012, 0,046] |
| 30 | 0,9092 | 0,9697 | 0,074 [0,050, 0,097] |
| 45 | 0,8229 | 0,8731 | 0,160 [0,130, 0,190] |
| 60 | 0,7186 | 0,7500 | 0,264 [0,230, 0,303] |
| 75 | 0,5823 | 0,6056 | 0,400 [0,362, 0,443] |
| Media | 0,7974 | 0,8460 | **0,185 [0,163, 0,211]** |

Por liga la mejora va de 0,157 (Premier League) a 0,224 (Ligue 1), siempre con el intervalo sobre cero.

**Regla 2, ¿sirve el factor? Aceptada.** 230 partidos, 608 cortes (55 partidos con la primera roja desde el 89 quedaron sin corte). LogLoss 0,6360 con factor y 0,7056 sin él: mejora 0,070 [0,019, 0,117].

| Liga | Partidos | Mejora del factor |
|---|---|---|
| Serie A | 35 | 0,177 [0,066, 0,308] |
| Bundesliga | 44 | 0,097 [-0,005, 0,207] |
| La Liga | 61 | 0,063 [-0,015, 0,129] |
| Premier League | 43 | 0,050 [-0,083, 0,169] |
| Ligue 1 | 47 | -0,010 [-0,098, 0,081] |

Por liga la muestra es chica: sólo Serie A excluye el cero. La regla se fijó sobre el conjunto.

**Regla 3.** El modelo mejora a la frecuencia histórica en 0,049 [0,038, 0,059], y en cada minuto. La calibración acompaña, con exceso de confianza en los favoritos claros: cuando dio 75 %, 84 % y 97 % al local, ocurrió el 70 %, 80 % y 93 %. El detalle por tramo queda en `artifacts/in_play/`.

### Límites de la medición
- Los cortes usan el minuto del evento. En vivo, el dato del proveedor llega tarde y su «minuto 45» puede ser descuento del primer tiempo, que este perfil ya da por jugado.
- Los intervalos de los factores no incluyen la incertidumbre de las tasas de once contra once.
- Dos o más menos se apoya en muy pocos goles.
- El contador de rojas del proveedor en vivo puede incluir banco y cuerpo técnico; T3b tiene que resolverlo antes de aplicar el factor.

### Desviaciones
- La evaluación se repitió tras cambios de tipos, de la huella del código y del recuento de partidos sin corte: la versión es otra y los factores y las mejoras son idénticos. Un programa independiente dio las mismas mejoras (0,1853 y 0,0696).
- Con rojas desconocidas no hay predicción. El diseño del Sprint 09 pedía probabilidades con aviso: decidirlo en T3b.
- Dos fuerzas distintas: el ajuste usa la temporada completa, como la exploración; la validación, sólo el M3 anterior a cada partido.
