# Predicción en vivo con expulsiones

Estado: aprobado por el usuario el 2026-12-31, sin implementar. Es la entrega T3 de las [tarjetas](03-cards.md) y la entrega 3 del [Sprint 09](../sprints/09-real-time-analytics/DESIGN.md#predicción-en-vivo). Cambia decisiones de ese diseño, indicadas abajo.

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

## Límites
- El proveedor tarda unos minutos y el plan permite una consulta cada cinco: la predicción llega después de la expulsión.
- El efecto es un promedio. No distingue quién fue expulsado ni los cambios del entrenador.
