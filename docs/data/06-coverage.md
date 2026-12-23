# Cobertura real observada

Medición: 2026-12-22 (Bogotá), plan Free de API-Football y StatsBomb `4b73468`. Todas las solicitudes pasaron por el control de cuota. Los datos originales permanecen en `data/`, ignorado por Git.

## API-Football Free
| Consulta | Resultado |
|---|---|
| `/leagues` | 1.254 ligas en una solicitud; las siete competiciones existen |
| `/fixtures?league&season` 2022–2024 | Permitido; una solicitud por temporada |
| `/fixtures?league&season` 2026 | Rechazado: "try from 2022 to 2024" |
| `/fixtures?ids=` | Rechazado: no disponible en Free |
| `/fixtures?date=` del 2026-12-24 | Permitido: 64 partidos, ninguno de las siete competiciones |
| `/fixtures?live=all` | Permitido; 0 partidos en ese momento |

| Competición | ID | Temporadas en catálogo |
|---|---|---|
| Premier League | 39 | 2010–2026 |
| La Liga | 140 | 2010–2026 |
| Serie A | 135 | 2010–2026 |
| Ligue 1 | 61 | 2010–2026 |
| Bundesliga | 78 | 2010–2026 |
| Champions League | 2 | 2011–2026 |
| Europa League | 3 | 2014–2026 |

El catálogo declara eventos, alineaciones, estadísticas, jugadores y lesiones para la temporada actual de las siete. Sólo se ha comprobado con la muestra de 2024/25 descrita abajo.

## Calendarios y resultados descargados
| Competición | 2022/23 | 2023/24 | 2024/25 |
|---|---|---|---|
| Premier League | 380 | 380 | 380 |
| La Liga | 380 | 380 | 380 |
| Serie A | 380 + 1 | 380 | 380 |
| Ligue 1 | 380 | 306 + 2 | 306 + 2 |
| Bundesliga | 306 + 2 | 306 + 2 | 306 + 2 |
| Champions League | 214 | 214 | 279 |
| Europa League | 175 | 175 | 269 |

Total: 6.667 partidos, sin IDs duplicados, todos finalizados y con marcador a los 90 minutos. En ligas, el segundo número son partidos fuera de la temporada regular (desempates y promoción), que deben excluirse o marcarse al calcular la tabla. Las copas incluyen fases previas. Hay partidos con prórroga o penaltis: usar `score.fulltime` como resultado a 90 minutos.

## Lesiones y ausencias 2024/25
Una solicitud por competición, una sola página.

| Competición | Filas | Partidos con datos |
|---|---|---|
| Premier League | 3.168 | 371 / 380 |
| La Liga | 2.424 | 370 / 380 |
| Serie A | 3.036 | 371 / 380 |
| Ligue 1 | 2.460 | 298 / 308 |
| Bundesliga | 2.638 | 299 / 308 |
| Champions League | 1.687 | 209 / 279 |
| Europa League | 1.542 | 188 / 269 |

- **No hay fecha de publicación.** `fixture.date` es la hora del partido, no el momento en que se conoció la ausencia. No sirven como variable prepartido en backtest.
- Incluyen sanciones (`Yellow Cards`) e inactivos, no sólo lesiones. Tipos: `Missing Fixture` y `Questionable`.
- Sin motivos ni jugadores vacíos. Una fila repetida en La Liga.
- En ligas, casi todos los partidos sin datos son de septiembre de 2024; en copas, de las fases previas. Un partido sin filas es desconocido, no "sin bajas".
- Algunas filas de partidos del 2024-10-27 tienen la hora corrida 60 minutos respecto del calendario (coincide con el cambio de hora europeo). Usar siempre la hora de `/fixtures`.

## Detalle por partido, muestra de 2024/25
Cuatro partidos: 1208213 (Premier League), 1224129 (Bundesliga), 1299034 (Champions League) y 1299184 (Europa League). Confirman qué campos existen, no su cobertura en toda la temporada.

- Eventos, estadísticas, alineaciones y jugadores presentes en los cuatro, con xG por equipo, formación, 11 titulares y posición en la cuadrícula.
- `Red Cards` llega vacío en tres partidos y como 0 en el cuarto. En los tres, los eventos no registran rojas: verificar siempre contra eventos, no convertir el vacío en cero.
- `goals_prevented` trae el mismo valor para ambos equipos en los cuatro partidos: no usar.
- Por jugador faltan muchos valores (por ejemplo, tiros en 14 a 23 de unos 32 jugadores con minutos). En tiros al arco, faltas, fueras de juego, atajadas y pases, tratar el vacío como cero reproduce el total del equipo en los 8 casos comparados. Es un indicio fuerte en cuatro partidos, no una garantía: se guarda como nulo y la imputación se decide en S04.
- No hay xG por jugador.
- Tiempo de respuesta del proveedor: entre 0,2 y 0,8 segundos en 23 solicitudes. No mide la demora de publicación en vivo.

## StatsBomb, partido de muestra
Premier League 2015/16, partido 3754078: 380 partidos en la temporada, 3.352 eventos, 932 pases (718 completados, todos con receptor), 26 tiros con xG. Siete pases tienen resultado `Unknown` y no se cuentan como completados; decidir su tratamiento en S10. Un partido no demuestra la cobertura de la temporada.

## Consecuencias
- Detalle por partido: cuatro solicitudes por partido. Una temporada de Premier League requiere unos 17 días a 90/día; las cinco ligas en tres temporadas, unos 237 días.
- Sólo estadísticas por equipo, incluido xG: una solicitud por partido; unos 5 días por temporada de Premier League.
- Lesiones: excluidas de los modelos hasta registrar `observed_at` propio antes de cada partido.
- Las temporadas completas de StatsBomb (2015/16) no coinciden con 2022–2024. Sólo hay coincidencia parcial en Ligue 1 2022/23 y Bundesliga 2023/24.
- Sin 2025/26 ni el inicio de 2026/27, un modelo aplicado a partidos actuales tendría información desactualizada. Medir el efecto antes de publicar predicciones.

## Desconocido
- Alcance en días de `date=` y acceso al detalle de partidos actuales.
- Lesiones: con cuánta anticipación se publican. Requiere observar partidos futuros.
- Cobertura del detalle en una temporada completa.
- Demora de publicación en vivo.
- Los datos descargados ahora no prueban cuándo estuvieron disponibles.
