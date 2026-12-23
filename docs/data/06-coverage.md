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

El catálogo declara eventos, alineaciones, estadísticas, jugadores y lesiones para la temporada actual de las siete. Esto no se ha comprobado con datos.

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

## StatsBomb, partido de muestra
Premier League 2015/16, partido 3754078: 380 partidos en la temporada, 3.352 eventos, 932 pases (718 completados, todos con receptor), 26 tiros con xG. Siete pases tienen resultado `Unknown` y no se cuentan como completados; decidir su tratamiento en S10. Un partido no demuestra la cobertura de la temporada.

## Consecuencias
- Detalle por partido: cuatro solicitudes por partido. Una temporada de Premier League requiere unos 17 días a 90/día; las cinco ligas en tres temporadas, unos 237 días.
- Las temporadas completas de StatsBomb (2015/16) no coinciden con 2022–2024. Sólo hay coincidencia parcial en Ligue 1 2022/23 y Bundesliga 2023/24.
- Sin 2025/26 ni el inicio de 2026/27, un modelo aplicado a partidos actuales tendría información desactualizada. Medir el efecto antes de publicar predicciones.

## Desconocido
- Alcance en días de `date=` y acceso al detalle de partidos actuales.
- Lesiones: cobertura, latencia y nulos, sin medir.
- Nulos por estadística y por jugador, sin medir.
- Los datos descargados ahora no prueban cuándo estuvieron disponibles.
