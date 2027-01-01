# Sprint 09 — Diseño técnico y visual
Estado: aprobado por el usuario el 2026-12-27, con sus cinco decisiones. La medición real se autoriza por separado. Reemplaza la especificación inicial.

## Objetivo
Mostrar los partidos en curso de las siete competiciones con su última observación, y una probabilidad condicionada al marcador y al tiempo restante, dentro de la cuota gratuita. Es **actualización cada varios minutos**, no tiempo real.

## Punto de partida
| Hecho | Consecuencia |
|---|---|
| Free permite `/fixtures?live=all` y `/fixtures?date=`, y rechaza la temporada 2026 por liga ([cobertura](../../data/06-coverage.md)) | El calendario del día sale de `date=`. Falta confirmar que incluya las siete competiciones |
| 90 solicitudes en 24 horas; 50 previstas para en vivo, sin aplicar en el código | Hay que implementar la reserva y calcular el intervalo |
| El campeón, M1 Elo, no estima goles | La predicción en vivo parte de las intensidades de M3 o de promedios de liga |
| Los datos terminan en mayo de 2025 | Cualquier fuerza de equipo tiene unos 19 meses de atraso. Se mide antes de usarla |
| Los 6.667 partidos guardados traen el marcador al descanso, que hoy no se procesa | La predicción en vivo se puede evaluar en el minuto 45 sin solicitudes |
| Sólo 4 partidos tienen eventos | No se puede evaluar otro minuto ni medir el efecto de una expulsión con datos propios |
| `ml.predictions` exige un corte anterior al inicio, y `ml.model_versions` sólo admite `pre_match` | Tabla nueva para lo publicado en vivo y migración del registro |
| La frescura actual considera vigente un partido abierto hasta 24 horas después del inicio | En vivo necesita su propia regla |
| La protección de `Host` sólo cubre HTTP | El WebSocket comprueba `Host` y `Origin` por su cuenta |

## Alcance
**Incluye:** calendario del día, estado en curso, eventos si vienen en la misma respuesta, correcciones, lesiones previas al partido, predicción en vivo, pantalla, repetición sintética, medición de demora y prueba de restauración.

**No incluye:** estadísticas en vivo por partido (una solicitud por partido y consulta), alineaciones, prórroga en la predicción, reentrenar o cambiar el campeón, redes de pases en vivo y planes de pago.

## Medición previa (entrega 1)
Decide si el resto se apoya en datos reales o sólo en la repetición sintética. **Máximo 12 solicitudes, con autorización aparte**, en un día con partidos de las siete competiciones.

| Pregunta | Solicitudes |
|---|---|
| ¿`date=` trae las siete competiciones? ¿Con cuántos días de anticipación? | 3 |
| ¿`live=` trae esos partidos y acepta filtrar por competición? | 2 |
| ¿Trae los eventos en la misma respuesta? ¿Avanzan minuto y marcador? | 3, separadas 5 minutos |
| ¿Se accede al detalle de un partido actual? | 1 de eventos |
| ¿Hay lesiones de partidos futuros? ¿Con qué anticipación? | 2 |
| Margen | 1 |

| Resultado | Qué se hace |
|---|---|
| Trae las competiciones | Diseño completo |
| Trae partidos sin eventos | Sin línea de tiempo; no se ven las expulsiones y la predicción lo avisa |
| No trae las competiciones | Todo se construye y prueba con la repetición sintética; la pantalla dice que el plan no las cubre |

## Cuota
Una solicitud de `live` devuelve todos los partidos en curso: el gasto depende de las horas, no de los partidos.

| Uso | Tope en 24 h móviles |
|---|---|
| En vivo | 50 |
| Calendario, cierre, lesiones e ingestas manuales | 40 |

- Cada reserva registra su propósito, y ninguno puede usar el cupo del otro. El tope global (90 y 8/min) y los bloqueos por 429 no cambian.
- **Intervalo = máximo entre 5 minutos y (tiempo que queda por cubrir ÷ solicitudes en vivo disponibles).** 50 solicitudes cubren unas 4 horas cada 5 minutos; una jornada de 9 horas y media, cada 11 o 12 minutos.
- Sólo se consulta si hay un partido vigilado entre su inicio y su cierre. Sin partidos, cero solicitudes en vivo.
- El cierre usa `date=`: una solicitud confirma los resultados del día.
- Un reintento gasta del mismo cupo.

## Worker
Comando aparte: `python -m src.pipelines.live.cli run`, apagado por defecto (`LIVE_ENABLED=false`).

```mermaid
flowchart LR
  P[Planificador puro] -->|qué pedir y cuándo| W[Worker en vivo]
  W -->|reserva con propósito| Q[(Cuota)]
  W -->|HTTPS| A[API-Football]
  R[Repetición sintética] -.mismo puerto.-> W
  W --> B[(bronze)] --> S[(estado en vivo)]
  S --> M[Predicción en vivo] --> L[(ml.live_predictions)]
  S --> C[(cambios numerados)]
  L --> C
  C --> API[FastAPI] -->|aviso por WebSocket| UI[En vivo]
  UI -->|vuelve a leer por REST| API
```

- **Uno solo:** candado de sesión en PostgreSQL. Un segundo worker termina con un mensaje. Si el proceso muere, el candado se libera.
- **Sin cursor propio:** el plan se recalcula desde la base (calendario, última observación, cuota). Reiniciar no repite lo ya guardado.
- **Planificador puro:** recibe hora, partidos y cuota, y devuelve la próxima acción. Se prueba sin reloj ni red.
- **Separado del worker de trabajos:** aquel es serial, y reconstruir features bloquearía las consultas en vivo.
- **Sin APScheduler:** el intervalo cambia según la cuota y los partidos, y no hay horarios fijos. Cambia el [stack](../../architecture/02-stack.md) previsto ([ADR 012](../../adr/012-live-worker.md)).

## Datos
Migración 0014, con respaldo previo y prueba en otra base antes de la principal.

| Objeto | Contenido |
|---|---|
| Registro de cuota | Columna `purpose` (`live` o `general`) |
| `metadata.live_worker` | Latido, estado (activo, en pausa, sin cuota) y próxima consulta |
| `silver.live_states` | Partido, observación, periodo, minuto, marcador, rojas por equipo (nulo si se desconoce) y revisión. Sólo se agrega, cuando algo cambia |
| `silver.live_observations` | Cada vez que se vio un partido, aunque nada cambiara: base de la frescura |
| `ml.live_predictions` | Estado del que sale, versión, probabilidades o motivo de ausencia. Sólo se agrega |
| `metadata.live_changes` | Número creciente, partido, tipo e instante: lo que anuncia el WebSocket |
| `ml.model_versions` | Admite la fase `in_play` |

- Lo recibido se guarda en bronze con nombres propios (`fixtures/live`, `fixtures/date`): con el nombre `fixtures` lo tomaría el lector de temporadas y fallaría.
- Sólo se procesan las siete competiciones.
- El calendario y el resultado final entran por el camino actual de silver, con un lector nuevo para `date=`. Los estados intermedios quedan aparte y nunca alimentan entrenamiento prepartido.
- (Reemplazada el 2026-12-28 por el [diseño de importación](../../data/07-season-import.md): 2026/27 será la temporada por defecto, rotulada «En curso».) La temporada 2026/27 quedará incompleta: no será la temporada por defecto ni mostrará indicadores como si estuviera completa. Los modelos y features existentes no la usan.

## Correcciones
| Caso | Tratamiento |
|---|---|
| Gol anulado | Revisión nueva con el marcador menor, rótulo «Marcador corregido» y nueva predicción. La anterior se conserva |
| Observación atrasada | Se guarda, pero no reemplaza a una más reciente |
| Minuto menor que el anterior, sin cambio de periodo | Se guarda y se marca; no se predice con ella |
| Partido que desaparece de la respuesta | «Sin confirmar», no «terminado», hasta el cierre |
| Suspendido, interrumpido o aplazado | Se muestra el estado; sin predicción |

## Predicción en vivo
> Actualizada el 2026-12-31 por el [diseño con expulsiones](../../ml/04-in-play.md): minutos de evaluación, fuerza de los equipos y tratamiento de la expulsión.

Goles restantes de cada equipo como Poisson independientes, sumados al marcador observado:

`goles finales = goles actuales + Poisson(λ × proporción de goles que falta)`

- La proporción sale de los goles por mitad de 2022/23 y se reparte de forma uniforme dentro de cada mitad.
- Es una versión nueva del registro, en fase `in_play` y como candidata. No toca al campeón prepartido.

| Situación | Resultado |
|---|---|
| Primer tiempo, descanso o segundo tiempo antes del 90 | Probabilidades |
| Minuto 90 o más, sin terminar | Sin predicción: no se conoce el descuento |
| Expulsión | Sin predicción desde ese momento: no hay datos propios para medir su efecto |
| Rojas desconocidas | Probabilidades con aviso |
| Terminados los 90 minutos | Resultado a 90 minutos; la prórroga queda fuera |
| Datos atrasados | La última predicción, con su hora y marcada como atrasada |

### Evaluación, con la regla escrita antes de medir
Con 2022/23 para ajustar y 2023/24 para validar. **2024/25 no se vuelve a abrir.**

1. **¿Sirve en vivo?** En el descanso, comparar con la frecuencia de resultados según el marcador al descanso de 2022/23 y con la predicción prepartido. Se publica sólo si mejora el LogLoss de la prepartido con un intervalo del 95 % de la diferencia que excluye el cero. La primera comparación se informa siempre, aunque la gane la frecuencia simple.
2. **¿Sirven fuerzas viejas?** Ajustar M3 sólo con la primera mitad de 2022/23 y predecir el final de 2023/24, unos 17 meses después. Si no mejora a los promedios de liga con ese mismo criterio, los partidos actuales usan sólo promedios de liga y localía. Si mejora, se usa M3 con el aviso «fuerza de los equipos a mayo de 2025».

Límites que se mostrarán: evaluado sólo en el minuto 45; el atraso real supera al medido, y los equipos sin historial usan el promedio. Las copas no tienen modelo: sus partidos se muestran sin predicción.

## API
Sólo lectura. REST entrega los datos; el WebSocket sólo avisa.

| Ruta | Contenido |
|---|---|
| `GET /live` | Partidos del día, último estado y predicción, estado del worker, cuota y próxima consulta |
| `GET /fixtures/{id}/live` | Estados, eventos, correcciones y predicciones del partido, paginados |
| `WS /ws/live?last_sequence=` | `changed` (partido y tipo), `heartbeat` y `reset` |

- **Un canal para todos los partidos**, en lugar de `WS /ws/fixtures/{id}`, previsto en el [contrato](../../api/01-contract.md) y nunca implementado: la pantalla sigue varios a la vez.
- La API lee los cambios nuevos cada 2 segundos, sólo con alguien conectado. No necesita otro servicio.
- Si falta un número o es muy antiguo, `reset`: el navegador vuelve a leer todo por REST.
- `Host` y `Origin` exactos, máximo de conexiones y mensajes entrantes ignorados.
- **Frescura:** atrasado si pasó más del doble del intervalo vigente desde la última observación.

## Pantalla
`/live` reemplaza el aviso actual.

| Zona | Contenido |
|---|---|
| Estado | Conexión, última observación, próxima consulta y cuota en vivo |
| Partidos | En curso, por jugar y terminados, con minuto «al momento de la observación» |
| Partido elegido | Marcador, eventos, evolución de probabilidades con tabla equivalente y avisos |

- Estados: sin partidos, worker apagado, sin cuota, atrasado, corregido, sin conexión, competición no cubierta.
- El minuto no avanza solo: un reloj simulado aparentaría datos que no existen.
- Si cae el WebSocket, consulta a la API local cada 30 segundos y reintenta con espera creciente. Nunca al proveedor.
- Con la repetición, rótulo permanente «Datos sintéticos». La repetición sólo se ejecuta contra una base de pruebas.

## Entregas
| Entrega | Contenido | Tareas |
|---|---|---|
| 1 | Medición previa, con autorización aparte | T09-02 |
| 2 | Cuota por propósito, migración 0014, planificador, worker y repetición sintética | T09-01, T09-02 |
| 3 | Predicción en vivo y sus dos evaluaciones | T09-03 |
| 4 | Rutas, WebSocket y pantalla | T09-04 |
| 5 | Pruebas de extremo a extremo, demora medida, restauración, runbook y cierre | T09-05 |

La entrega 1 depende de que haya partidos; las demás no la esperan, salvo la lectura definitiva de `live`.

## Pruebas
- **Planificador:** jornada larga, cuota agotada, sin partidos, reinicio a mitad y cambio de día.
- **Cuota y candado**, en PostgreSQL: dos workers, reservas simultáneas, 429, timeout y muerte del proceso.
- **Repetición sintética:** gol, gol anulado, expulsión, descuento, prórroga, suspensión, respuesta atrasada y corte del proveedor.
- **Predicción:** suma 1, marcador ya logrado respetado, sin información posterior y casos calculados a mano.
- **WebSocket:** salto de número, reconexión, `Origin` ajeno y base caída.
- **Demora:** p95 desde la observación hasta la pantalla. La demora del proveedor sólo se estima con el minuto que informa.
- **Restauración:** respaldo restaurado en una base nueva, con conteos y versión comparados.

## Riesgos
| Riesgo | Mitigación |
|---|---|
| El plan gratuito no cubre las competiciones o cambia sin aviso | Medir primero; repetición sintética |
| Confundir varios minutos de atraso con tiempo real | Hora de observación siempre visible; minuto sin avance simulado |
| Predicción con equipos desactualizados | Regla de evaluación previa y aviso en pantalla |
| Agotar la cuota de ingestas manuales | Cupos separados |
| Datos reales en capturas públicas | Sólo repetición sintética |

## Decisiones aprobadas
1. Worker aparte, sin APScheduler ([ADR 012](../../adr/012-live-worker.md)).
2. Cupos de 50 en vivo y 40 para el resto, con intervalo variable desde 5 minutos.
3. Suspender la predicción tras una expulsión y desde el minuto 90. La alternativa para las expulsiones es medir su efecto con StatsBomb 2015/16: exige descargar los eventos de unos 1.500 partidos y queda fuera de este sprint.
4. Un solo WebSocket para todos los partidos.
5. Las dos reglas de evaluación, fijadas antes de medir.

La medición real de la entrega 1 se autoriza por separado.
