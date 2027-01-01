# Pronóstico de tarjetas

Estado: aprobado por el usuario el 2026-12-31. T1 implementada, medida ([resultados](#evaluación-de-t1)) y revisada; T2 implementada y revisada, con la carga en la base principal autorizada. Cada commit y cada carga se autorizan por separado.

## Objetivo
Mostrar antes de cada partido de las cinco ligas cuántas amarillas se esperan y qué titulares tienen más riesgo de recibir una. Guardarlo antes del inicio para medirlo después.

## Qué se midió
Prueba exploratoria, partido a partido y sólo con fechas anteriores. Se ajusta desde 2022/23 y se mide en 2023/24 (1.752 partidos de liga). No se leyó 2024/25 ni 2025/26.

| Pregunta | Resultado |
|---|---|
| ¿El historial de los dos equipos mejora el promedio de la liga? | Sí, poco: LogLoss por equipo de 1,697 a 1,689; mejora 0,008 (IC 95 %: 0,000 a 0,016) |
| ¿Y el historial de los titulares? | Sí: 1,686; mejora 0,011 (0,004 a 0,018). Sobre el historial de equipo la ventaja no es concluyente |
| ¿Se distingue qué titular recibirá una amarilla? | Sí: el 10 % con más riesgo recibió una el 24 % de las veces (pronosticado, 24 %); el 10 % con menos, el 8 % |
| ¿El historial de rojas de un equipo ayuda a prever otra? | No: empeora el promedio de la liga |
| ¿El árbitro? | Señal débil: correlación de 0,11 entre temporadas (75 árbitros) |
| ¿Qué pasa cuando expulsan a un local? | Gana el 21 % de las veces; sin diferencia de expulsados, el 45 % |

Los intervalos salen de remuestrear filas sueltas; la evaluación definitiva remuestrea por bloques de fecha. El último dato es una asociación: quien va perdiendo también recibe más rojas.

## Alcance
- Amarillas esperadas por equipo y total, con su distribución (por ejemplo, 5 o más).
- Probabilidad de amarilla de cada titular.
- Rojas: sólo la frecuencia de la liga, rotulada así. No se anuncia un expulsado ni un partido con roja.
- Fuera: árbitro (sin fuente desde 2025/26), copas, cuotas y recomendaciones de apuesta.

## Cálculo
| Pieza | Regla |
|---|---|
| Amarillas del equipo | Poisson: promedio de la liga y la localía × tendencia del equipo × tendencia que provoca el rival, llevadas al promedio cuando hay pocos partidos |
| Titular | Amarillas por minuto, llevadas al promedio de la liga cuando hay pocos minutos |
| Alineación | La anunciada, si está; si no, la última planilla del equipo, rotulada «titulares probables» |
| Dato faltante | Desconocido, nunca cero. Sin historial suficiente se usa el promedio de la liga, con aviso |
| Identidades mezcladas de 11footy | Se excluye a quien figura en dos clubes con menos de 36 horas de diferencia |

## Evaluación
1. Ajuste en 2022/23 y selección en 2023/24. Orden: promedio de la liga, equipo, titulares. Sólo se acepta una pieza si mejora a la anterior.
2. **2024/25 y 2025/26 no se abren.** La confirmación son los partidos de 2026/27 con predicción guardada antes del inicio.
3. Métricas: LogLoss, Brier y calibración, contra el promedio de la liga. Con menos de 100 partidos se dice que son pocos.

## Efecto en el pronóstico del ganador
Las tarjetas esperadas no cambian las probabilidades del campeón. Una roja influye cuando ocurre: el efecto se estima en la predicción en vivo del Sprint 09, con el marcador, el minuto y los expulsados. Requiere importar los eventos de los partidos, porque las planillas no traen el minuto de la tarjeta.

## Entregas
| Entrega | Contenido |
|---|---|
| T1 | Cálculo y evaluación en 2023/24, con informe. Sin pantalla ni base principal |
| T2 | Si T1 mejora al promedio: migración, comando, API y pantalla |
| T3 | Eventos con minuto (resto de B3) y efecto de la expulsión en vivo (Sprint 09) |

## Decisión aprobada
Amarillas por equipo y por titular; rojas sólo como frecuencia de la liga.

## Diseño de T2
Mismas reglas que [la predicción de próximos partidos](02-upcoming-predictions.md): se calcula con un comando, se guarda antes del inicio, no se modifica y la API sólo lee.

| Tema | Decisión |
|---|---|
| Parámetros | Los elegidos en T1, congelados en el código con su versión `c1`. No se vuelve a elegir nada |
| Datos de ajuste | Todas las planillas desde 2022/23 conocidas al calcular. 2025/26 se usa para ajustar, nunca para medir |
| Partidos | Los mismos que predice `upcoming`: fase regular de las cinco ligas, próximos 7 días |
| Tabla | Migración 0018, `ml.upcoming_cards`, sólo se agrega: un partido por fila, con amarillas esperadas por equipo, promedio de la liga, frecuencia de rojas y los titulares probables con su probabilidad |
| Comando | `python -m src.pipelines.cards.cli upcoming [--write]` |
| Total del partido | Suma de dos Poisson; «5 o más» sale de ella |
| Titulares probables | La última planilla de liga conocida del equipo, con su fecha. Se muestran los tres con más riesgo de cada equipo |
| Pantalla | Bloque «Tarjetas» en Predicciones y en la página del partido |
| Medición | Contra el promedio de la liga: LogLoss del total por equipo y Brier de cada titular que fue titular. Con menos de 100 partidos se dice que son pocos |

Avisos: datos atrasados (la última planilla conocida es anterior al último partido terminado del equipo), equipo con menos de 20 partidos y Ligue 1, donde la mejora por equipo no fue concluyente.

## Evaluación de T1
Comando: `python -m src.pipelines.cards.cli evaluate` (sólo lectura). Informe en `artifacts/cards/` (ignorado por Git). Semilla 42, huella de datos `66e32978b6c2`; dos corridas dan archivos idénticos.

### Reglas
- Sólo 2022/23 y 2023/24; la consulta lo impone y la carga rechaza otra temporada.
- Partidos de fase regular de las cinco ligas. El corte es 60 minutos antes del inicio y las tarjetas de un partido se conocen cuando su resultado ([ADR 011](../adr/011-historical-availability.md)): inicio más 24 horas. Ningún partido del mismo día entra.
- La fuente no cuenta la segunda amarilla: queda como 1 amarilla y 1 roja (comprobado con los eventos de la Premier League). El total de un equipo son sus **jugadores amonestados**.
- Un equipo-partido con alguien que jugó sin dato de tarjetas es desconocido y se excluye.
- Un ID visto en dos clubes con menos de 36 horas queda fuera desde que eso se conoce; las copas cuentan para detectarlo.
- Titulares probables: los de la última planilla **de liga** del equipo.

### Candidatos, fijados antes de medir
| Pieza | Candidatos | Elegido en 2022/23 |
|---|---|---|
| Equipo: fuerza del promedio | 5, 10, 20, 40, 80 partidos | 20 |
| Equipo: vida media | sin decaimiento, 180 días | 180 días |
| Titular: fuerza del promedio | 450, 900, 1.800, 3.600, 7.200 minutos | 3.600 |
| Titular: vida media | sin decaimiento, 180 días | sin decaimiento |
| Titular: promedio de partida | liga, posición | posición |
| Titular: peso de la alineación frente al equipo | 0, 0,5, 1 | 0,5 |
| Total del equipo: ese peso | 0, 0,5, 1 | 0 |

El ajuste usa titulares probables y los partidos con al menos 100 equipos-partido previos en su liga (3.104 equipos-partido y 26.000 titulares).

El promedio por posición no estaba en la tabla de Cálculo aprobada: entró como candidato y ganó (LogLoss del titular en 2022/23: 0,4150 frente a 0,4185).

### Resultados en 2023/24
2023/24 se midió con una sola configuración. LogLoss; ganancia positiva es mejor; IC 95 % por bloques de fecha.

| Objetivo (titulares probables) | n | Liga | Equipo | Titulares | Ganancia aceptada (IC 95 %) |
|---|---|---|---|---|---|
| Amarillas por equipo | 3.497 | 1,6955 | 1,6791 | 1,6791 | equipo sobre liga: 0,0163 (0,0110 a 0,0215) |
| Total del partido | 1.745 | 2,1463 | 2,1277 | 2,1277 | equipo sobre liga: 0,0186 (0,0097 a 0,0276) |
| 5 o más en el partido | 1.745 | 0,6809 | 0,6689 | 0,6689 | equipo sobre liga: 0,0120 (0,0060 a 0,0192) |
| Amarilla de cada titular | 29.206 | 0,4454 | 0,4440 | 0,4325 | titulares sobre equipo: 0,0115 (0,0100 a 0,0130) |

Con la alineación anunciada (38.449 titulares): 0,4432, 0,4419 y 0,4313; titulares sobre equipo 0,0106 (0,0093 a 0,0119).

| Brier (titulares probables) | Liga | Equipo | Titulares |
|---|---|---|---|
| Amarilla de cada titular (n = 29.206) | 0,1367 | 0,1364 | 0,1335 |
| 5 o más en el partido (n = 1.745) | 0,2436 | 0,2378 | 0,2378 |

### Decisión
- **Equipo: aceptado** para las amarillas esperadas y el total.
- **Titulares: aceptado** para la probabilidad de cada titular, con titulares probables y con la alineación anunciada. La ganancia incluye la posición: en un desglose posterior, sólo descriptivo, la posición sola gana 0,0075 (0,0063 a 0,0086) sobre el equipo y el historial propio suma 0,0040 (0,0030 a 0,0050), con n = 29.206.
- **Alineación en el total del equipo: no aceptada.** En 2022/23 ganó peso 0 (por 0,00002 frente a 0,5), así que las piezas «equipo» y «titulares» del total son iguales y en 2023/24 la alineación no se probó aparte. No se probó otra variante.

### Calibración y límites
- Titulares: por décimas, pronosticado de 5,4 % a 25,8 % y observado de 5,8 % a 26,3 %.
- La probabilidad es **si el jugador es titular**. De 38.306 titulares probables, 29.206 lo fueron; contando a los 38.306 se observa 13,3 % frente a 16,3 % pronosticado.
- Amarillas por equipo: pronosticado 2,10 y observado 2,11; dispersión de Pearson 0,87 (algo menos dispersas que Poisson).
- Total: dispersión 1,02. Los dos equipos de un partido están correlacionados (0,16) y la suma de dos Poisson no lo recoge.
- «5 o más»: pronosticado 41,1 % y observado 42,1 %; en la décima más baja, 23 % frente a 30 %.
- Por liga, la ganancia del equipo no es concluyente en Ligue 1 (0,0053; -0,0042 a 0,0147, n = 609), que además queda por debajo (1,76 esperadas y 1,91 observadas). La del titular es concluyente en las cinco.
- Rojas: frecuencia de la liga 9,4 % y observado 9,0 % (n = 3.497 equipos-partido).
- Excluidos: 26 equipos-partido sin tarjetas (ambas temporadas), 56 del arranque de 2022/23 y 18 titulares de 2023/24 con ID mezclado. 327 titulares sin historial usan el promedio; 13 equipos-partido no tenían planilla anterior.
- Los titulares probables usan el mismo corte que la alineación anunciada. Calcular días antes usa además algo menos de historial; no se midió.

## Estado de T2, parte 1
Implementado el 2026-12-31 el backend: migración 0018, cálculo, comando y API ([contrato](../api/01-contract.md#tarjetas-ml03)). La pantalla es la [parte 2](#estado-de-t2-parte-2).

| Tema | Decisión | Motivo |
|---|---|---|
| Titulares guardados | Las dos alineaciones probables completas, en `jsonb` | Se escriben y leen enteras; una tabla hija repetiría las defensas de sólo inserción |
| Alineación anunciada | No se usa | El diseño de T2 pide la última planilla de liga; las anunciadas no se descargan antes del partido |
| Jugador en los dos once | Queda en el equipo de la planilla más reciente | Cambió de club entre ambas |
| «Menos de 20 partidos» | Partidos de liga del equipo con tarjetas conocidas desde 2022/23 | Son los que informan su tendencia |
| Avisos | `stale_sheets`, `no_sheet` (sin planilla de liga, o con más de once titulares), `low_history`, `ligue1_inconclusive`; son del partido | |
| Medición | Un equipo-partido desconocido excluye también a sus titulares | Igual que en la evaluación de T1 |
| API | Bloque `cards` en las rutas existentes y ruta propia para la medición | La pantalla no necesita una segunda petición |

Ensayo en una copia de la base principal (2026-12-31):

| Comprobación | Resultado |
|---|---|
| Migración y escritura | 0017 a 0018; 56 partidos por corrida, ninguno omitido; sólo cambió `ml.upcoming_cards` |
| Tiempo del comando | 29 a 36 s |
| Amarillas esperadas frente a la liga | Entre 0,66 y 1,27 veces el promedio; titulares entre 2 % y 33 %, media 15 % |
| Tres con más riesgo | Ninguno visto después en otro club ni como portero; 325 de 336 con 3 o más titularidades en 2026/27 |
| Titulares sin planilla anterior a 2026/27 | 108 de 1.230: parten del promedio de la liga y, si se conoce, de su posición |
| Alineaciones incompletas | 2 de 112, con 10 titulares (ID mezclado) |
| Fuga | Quitando 283.119 filas de planilla observadas después del instante, el resultado es idéntico |
| API | Lista 100 a 260 ms, partido 90 ms, medición 30 a 40 ms |
| Downgrade con filas | Se niega |
| Evaluación de T1 tras el cambio | Informe idéntico (huella `66e32978b6c2`) |

No medido: la calidad de `c1` fuera de 2023/24. Se medirá sólo con los partidos de 2026/27 guardados antes de su inicio.

## Estado de T2, parte 2
Implementada el 2026-12-31 la pantalla. Sin cambios en el backend ni dependencias nuevas.

| Pantalla | Qué muestra |
|---|---|
| Predicciones, cada partido | Bloque «Tarjetas»: amarillas esperadas por equipo frente a la liga, total, «5 o más», rojas rotuladas como promedio de la liga y avisos. Los titulares probables van plegados |
| Página del partido | El mismo bloque, todo abierto, con o sin pronóstico del ganador |
| «Cómo va» | LogLoss de las amarillas por equipo y Brier del titular, contra la liga, con casos, excluidos y aviso de pocos partidos. Se lee aparte: si falla, la tabla de resultados sigue |

- Con pronóstico del ganador pero sin tarjetas, la lista lo dice en una línea; el partido no dice nada. Las competiciones sin modelo no dicen nada.
- Los avisos empiezan por «Tarjetas:» para no confundirlos con los del ganador.
- Comprobado en Edge contra la copia del ensayo (escritorio, 375 y 320 px): sin errores de consola ni desplazamiento horizontal. La copia no tiene partidos medidos en tarjetas: la tabla con cifras sólo se vio con datos inventados.

## Carga en la base principal
2026-12-31, con autorización del usuario. Respaldo restaurado y comparado (47 tablas idénticas) antes de migrar. La 0018 y `cards.cli upcoming --write` guardaron 59 partidos, del 1 al 7 de enero de 2027; sólo cambió `ml.upcoming_cards` y los pronósticos coinciden con el ensayo. La medición empieza cuando se jueguen y se actualicen los resultados.
