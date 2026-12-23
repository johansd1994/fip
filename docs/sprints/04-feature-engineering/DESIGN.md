# Sprint 04 — Diseño técnico y visual
Estado: aprobado por el usuario el 2026-12-23.

## Qué se construye
Una fila por partido con lo que se sabía de ambos equipos 60 minutos antes del inicio. La misma función sirve para armar el histórico y para predecir un partido nuevo.

```mermaid
flowchart LR
  R[(silver: resultados y calendario)] --> T[Línea de tiempo por disponibilidad]
  T --> B[Constructor de features]
  F[Partido + cutoff] --> B
  B --> G[(gold.match_features)]
  G --> D[Dataset + manifest]
  L[(gold.team_match_metrics)] -->|sólo etiquetas| D
```

## Población y división
| Uso | Temporada | Partidos | Ambos equipos con 5 previos |
|---|---|---|---|
| Train | 2022/23 | 1.826 | 1.580 (86,5%) |
| Validación | 2023/24 | 1.752 | 1.687 (96,3%) |
| Test sellado | 2024/25 | 1.752 | no medido |

- Se construyen filas sólo para la fase regular de las cinco ligas. Champions y Europa League aportan fechas para descanso y congestión, no filas ni resultados.
- **2024/25 no se construye en este sprint.** Sus features de forma y Elo exigen leer sus resultados. Se genera una sola vez, con el mismo código, en la evaluación final. El constructor rechaza temporadas selladas.
- Validación walk-forward: bloques por mes calendario de 2023/24; cada bloque se predice con todo lo anterior. Cada partido pertenece a un solo bloque.

## Cuándo se conoce un resultado
Los datos se descargaron el 2026-12-23, por lo que `available_at` es posterior a todos los partidos. Regla propuesta en [ADR 011](../../adr/011-historical-availability.md):

- Un resultado histórico se considera conocido 24 horas después del inicio del partido.
- Una corrección posterior se considera conocida cuando se observó.
- Si después se corrige la fecha del partido, el resultado no se da por conocido antes de la fecha corregida.
- La regla es prudente y no pierde información propia: el menor intervalo entre dos partidos de un mismo equipo es de 64 horas.

## Features v1 (`pre_match-1`)
Para cada equipo (local y visitante) salvo que se indique. Un valor sin datos suficientes es nulo y nunca cero.

| Feature | Definición | Nulo cuando |
|---|---|---|
| `goals_for_avg_5`, `_10` | media de goles a favor en los últimos 5 o 10 partidos de liga | hay menos de 5 o 10 |
| `goals_against_avg_5`, `_10` | media de goles en contra | igual |
| `points_avg_5`, `_10` | puntos por partido | igual |
| `venue_points_avg_5` | puntos por partido jugando en la misma condición | hay menos de 5 |
| `matches_known` | partidos de liga conocidos al corte | nunca |
| `elo` | fuerza previa al partido | nunca |
| `elo_diff` (una por partido) | Elo local menos Elo visitante, sin ventaja de localía | nunca |
| `rest_days` | días desde el partido anterior, incluidas copas | no hay anterior o supera 30 días |
| `matches_14d` | partidos en los 14 días previos, incluidas copas | nunca |

Las ventanas cruzan de una temporada a otra. Los ascendidos empiezan sin historial porque no se ingieren segundas divisiones.

**Elo:** todos inician en 1500 en 2022/23; K = 20 y ventaja local de 60 puntos. Son valores de partida sin ajustar: S05 los ajusta sólo con train. Un equipo sin historial en una temporada posterior recibe el promedio de los que dejaron esa liga. Sólo cuentan partidos de liga, así que los Elo de ligas distintas no son comparables entre sí.

## Lo que queda fuera y por qué
| Grupo | Motivo |
|---|---|
| Lesiones | La fuente no informa cuándo se publicó cada baja |
| Alineaciones | Sólo hay 4 partidos y falta la hora de publicación |
| Tiros, posesión y xG | 4 partidos |
| Tabla de posiciones | Es derivable, pero repite puntos y fuerza; se evalúa si S05 lo justifica |
| Enfrentamientos directos | Con dos temporadas hay como máximo unos pocos por pareja |

El esquema las registra como excluidas, con motivo. T04-03 se reduce a eso y a probar que una alineación o lesión nueva no altera las features.

**Descanso y congestión** cuentan sólo partidos ya jugados y conocidos al cutoff, con su fecha real. Un partido reprogramado no introduce información futura.

## Etiquetas
Separadas de las features: `result_90` (H/D/A), `goals_home_90` y `goals_away_90`. Total de goles y ambos marcan se derivan de ellas. Sólo tiempo reglamentario.

## Implementación
| Pieza | Responsabilidad |
|---|---|
| `src/domain/features.py` | Línea de tiempo, ventanas y Elo; puro, sin base de datos |
| `configs/features/pre_match-1.json` | Esquema: tipo, unidad, nulabilidad, ventana, rango, fuente y estado |
| `src/adapters/db/feature_store.py` | Lectura as-of y escritura |
| `src/pipelines/features/cli.py` | `build` y `dataset` |
| Migración 0009 | `gold.match_features`: fixture, cutoff, versión, hash de entrada y valores; sólo agrega filas |

- **Paridad:** histórico y partido individual usan el mismo recorrido de la línea de tiempo. No hay dos implementaciones.
- **Dataset:** archivo local ignorado por Git, con manifest de versión, hashes, commit, conteos por división y cobertura por feature.
- **Imputación:** el dataset conserva los nulos. La clase que imputa se ajusta una sola vez con la temporada de train, también para los folds que entrenan con meses de validación, y la usan los modelos de S05.
- **`gold.team_ratings` se aplaza:** el Elo ya queda en cada fila y todavía no hay pantalla que lo consulte.
- Sin dependencias nuevas, llamadas al proveedor ni interfaz.

## Criterio de suficiencia (A04-04)
Una feature es apta si no es nula en al menos el 80% de los partidos de train y de validación; si no, se etiqueta exploratoria. El umbral es una convención de este proyecto, no una garantía estadística.

## Riesgos
- Una sola temporada de train, y su inicio sin historial. Se informa la cobertura y `matches_known`.
- Resultados decididos fuera de la cancha pueden figurar como finalizados normales; la fuente no permite distinguirlos aquí.

## Precisiones de implementación (2026-12-23)
- **Partidos sin resultado:** tienen fila en `gold.match_features`, pero el dataset los excluye y los cuenta en `without_result`. El dataset falla si las métricas no coinciden con silver; un partido no finalizado nunca tendrá métricas y no debe bloquearlo.
- **Features al día:** `dataset` recalcula las filas y falla si difieren de las guardadas; hay que ejecutar `build`.
- **DQ05:** queda como control de consistencia. Una fecha corregida ya no lo activa: retrasa el momento en que se conoce el resultado y no detiene el `build`.
- **Correcciones tardías:** si un resultado se corrige después de la descarga, su etiqueta se considera conocida en la fecha de la corrección y ese partido no entra en el entrenamiento de ningún fold walk-forward.
- **Piezas adicionales:** `src/domain/feature_schema.py` (validación), `src/ml/splits.py` (folds), `src/ml/imputation.py`, `src/pipelines/features/{build,dataset}.py` y `src/pipelines/manifest.py` (hash, Git y manifest, compartido con el reporte).
- **Lectura:** la vista `gold.current_match_features` da el snapshot vigente.
