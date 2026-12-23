# Sprint 02 — Diseño técnico y visual
Actualizado 2026-12-22 para la primera entrega (ver sección final). El resto es especificación inicial.

## Diseño técnico
ORM models/repos y UoW. Crear schema silver/gold/ml/graph y ampliar metadata/bronze según diccionario. Upsert references sin sobrescribir observaciones, unique payload hash + observation lineage; version event corrections. Typed mapping tables o canonical resolver con revisión. Checkpoint post commit.
Flujo: raw → parser/version → DQ → silver → gold, errors → quarantine.
## Diseño UX / criterio visual
Data Center run detail: raw count, validated, quarantined, mapping candidates y timestamps; estado con reporte CLI hasta S08.
## Integración
- Revisar [arquitectura](../../architecture/01-system.md), [módulos](../../architecture/03-modules.md), [modelo data](../../data/02-data-model.md), [contrato API](../../api/01-contract.md), [UX/UI](../../design/01-ux-ui.md) y ADR relevantes.
- Fuente/versión/cutoff explícitos, errores visibles, no datos inventados. Cambios de esquema con migración, cambios de features con versión y cambios de contrato con pruebas.
- Diseño visual base: [prototipo](../../design/prototype.html). Cuando aplique UI, actualizar pantallas y capturas; si sprint no tiene UI, entregar esquema CLI/reporte y no fingir dashboard listo.

## Riesgos
Datos incompatibles entre fuentes, no igualar códigos xG o IDs; ajustar coverage.
## Validación del diseño
Registrar cambios respecto a esta propuesta, diagramas/decisiones y ejemplos de contratos antes de implementar. Revisar dependencias de S01, pruebas y cobertura.

## Primera entrega: calendarios a silver
Alcance: ligas, temporadas, equipos, sedes, partidos y revisiones desde `bronze.raw_payloads`. Jugadores, alineaciones, eventos, estadísticas y lesiones van en la segunda entrega. No se crean esquemas gold, ml ni graph vacíos.

### Datos observados (6.667 partidos)
- 263 equipos; cuatro IDs aparecen con dos nombres (por ejemplo, `Bayern München` y `Bayern Munich`). Ningún nombre se repite entre IDs.
- 241 partidos sin ID de sede. Todos en UTC y finalizados: 6.604 FT, 33 PEN, 30 AET.
- Rondas de liga: temporada regular, `Relegation Round` y `Relegation Decider`. Copas: fases previas, grupos, fase de liga y eliminatorias.

### Tablas (migración 0004)
| Tabla | Decisión |
|---|---|
| silver.leagues, seasons, teams, venues, fixtures | PK propia; nunca el ID del proveedor |
| silver.league/team/venue/fixture_external_ids | Mapping tipado por entidad con FK real, en lugar de una tabla genérica sin FK |
| silver.team_names | Todos los nombres observados; el vigente es el del partido más reciente |
| silver.fixture_revisions | Append-only: hora, estado, ronda, fase, marcadores a 90 minutos, prórroga y penaltis por separado, `observed_at`, `available_at`, `payload_id` |
| silver.fixture_observations | Qué revisión vio cada payload, aunque no agregue ninguna; evita que un payload antiguo tardío quede como vigente |
| silver.current_fixture_revisions | Vista: la revisión vigente es la última observada, no la de número más alto |
| metadata.payload_transforms | Payload y versión de parser ya procesados (checkpoint) |
| metadata.mapping_reviews | Candidatos ambiguos; nunca se fusionan solos |
| metadata.data_quality_results | Resultado de cada regla por ejecución |
| bronze.quarantine | Fila o payload rechazado, con motivo y versión de parser |

### Reglas
- Un ID nuevo del proveedor crea siempre una entidad nueva. Si su nombre normalizado coincide con otra, se registra en `mapping_reviews` sin fusionar.
- Los payloads se procesan por `observed_at`. Sólo se agrega una revisión si cambia el contenido normalizado del partido.
- Una transacción por payload y bloqueo entre procesos. Repetir la ejecución no cambia conteos.
- Una fila inválida va a cuarentena y el resto se publica; un sobre inválido bloquea el payload completo. La ejecución lo informa y termina con código 1.
- Un partido que cambia de equipos, liga o temporada va a cuarentena, igual que los nombres de más de 200 caracteres.
- Los goles de prórroga no incluyen los de los 90 minutos; comprobado en los 63 partidos con prórroga.
- La sede pertenece a la revisión, no al partido, para conservar los cambios.
- Una ronda desconocida se guarda con fase `unknown` y advertencia; no se adivina.
- `available_at` es igual a `observed_at`. Para los históricos eso es posterior al partido: la regla que reconstruye cuándo se conocía cada resultado se decide en S04 y no se inventa aquí.

### Comando
```bash
uv run python -m src.pipelines.transformation.cli fixtures
```
Códigos de salida: 0 completo, 1 fallo o filas en cuarentena, 2 configuración.

### Limitaciones conocidas
Un payload con filas en cuarentena se marca como procesado: la ejecución siguiente termina con 0. Consultar `bronze.quarantine`; reprocesar requiere una versión nueva del parser.

Dos contenidos distintos observados en el mismo instante no tienen un orden definido. Las repeticiones descartadas antes de la migración 0007 no se pueden recuperar.

## Segunda entrega: jugadores, lesiones y detalle
Alcance: los 23 archivos locales de 2024/25 (7 de lesiones y 16 de detalle de cuatro partidos), sin llamadas nuevas. Entrenadores, planteles, traspasos y clasificaciones quedan fuera hasta que un caso de uso los necesite.

### Semántica comprobada en los cuatro partidos
- Cambios: `player` es quien sale y `assist` quien entra (38 de 38 contra las alineaciones). En goles, `assist` es el asistente.
- `passes.accuracy` por jugador es una cantidad de pases acertados, no un porcentaje: la suma coincide con el total del equipo en los 8 casos.
- `shots.total` por jugador excluye los tiros bloqueados: la diferencia con el total del equipo es igual a `Blocked Shots` en los 8 casos. No comparar ambos sin ajustar.
- Un jugador puede tener dos ausencias en el mismo partido con motivos distintos; ambas se conservan.
- Los nombres suelen llegar abreviados: 172 jugadores tienen más de una forma y 31 nombres se repiten entre IDs.

### Bronze
`import-local` acepta también `injuries_{league}_{season}.json` y `{events,statistics,lineups,players}_{fixture}.json`, con SHA-256 y run como los calendarios. Los demás archivos se ignoran.

### Tablas (migración 0005)
| Tabla | Decisión |
|---|---|
| silver.players, player_names, player_external_ids | Igual que equipos. Un ID nuevo es siempre un jugador nuevo |
| silver.snapshots | Una foto por payload; si el contenido se repite apunta a las filas anteriores. `observed_at`, `available_at` y `payload_id` viven aquí y las vistas los exponen |
| silver.injury_observations | Una fila por ausencia informada; `report_kind` y motivo tal como llegan; `reported_at` siempre nulo |
| silver.fixture_lineups | Partido, equipo, jugador, titular, posición, dorsal, cuadrícula y formación |
| silver.fixture_events | Orden dentro del payload, sin inventar un ID de evento; jugador y jugador relacionado con su papel (`assist` o `player_in`) |
| silver.fixture_statistics, player_statistics | Formato largo: código, valor nullable y unidad |
| metadata.coverage | Por proveedor, competición, temporada, capacidad y fecha: partidos con datos sobre partidos totales |

### Reglas
- Cada payload es una foto completa de un partido (o de las lesiones de una temporada). Sus filas se guardan enteras con `payload_id`, y una vista `current_*` toma la última foto observada. No se comparan eventos uno a uno: el proveedor no da un ID estable.
- Un detalle o lesión de un partido que no está en silver va a cuarentena; no crea partidos.
- Un código de estadística o tipo de evento desconocido se guarda con advertencia.
- `goals_prevented` no se publica: trae el mismo valor para ambos equipos. Queda en bronze.
- Un vacío se guarda como nulo, nunca como cero, aunque los totales sugieran que lo es.
- Las lesiones conservan `available_at = observed_at`, por lo que no pueden usarse en un backtest de 2024/25.
- Un nombre de jugador repetido abre revisión sólo si no está abreviado; en ningún caso se fusiona.
- Un partido sin filas de lesiones es desconocido, no "sin bajas".

### Comandos
```bash
uv run python -m src.pipelines.transformation.cli all       # calendarios, lesiones y detalle
uv run python -m src.pipelines.transformation.cli injuries  # calendarios pendientes y lesiones
uv run python -m src.pipelines.transformation.cli details   # calendarios pendientes y detalle
```

### Limitaciones conocidas
- Un archivo de detalle con un equipo ajeno al partido se rechaza entero, porque el ID del partido sólo está en el nombre del archivo.
- Si una foto tiene filas en cuarentena, el resto se publica y pasa a ser la vigente: consultar `bronze.quarantine` antes de usarla.
- Coverage se actualiza al publicar un payload nuevo de esa capacidad, no al agregar partidos.

### Correcciones de la primera entrega
País de la liga y ciudad de la sede se actualizan junto con el nombre; aviso cuando un partido `PEN` no trae penaltis; un sobre inválido cuenta como revisado; pruebas de cambios de nombre y de payloads tardíos.

## Cierre: historia completa en bronze (migración 0006)
- Un payload se guarda si difiere del último observado antes que él para los mismos parámetros. Si el contenido cambia y después vuelve al anterior, quedan las tres observaciones, y silver agrega la revisión o foto correspondiente.
- Revertir 0006 falla con un mensaje, sin borrar nada, si ya hay contenido repetido.
- Estadísticas, alineaciones y jugadores se publican sólo si los dos equipos tienen filas; si no, el payload entero va a cuarentena y la foto anterior sigue vigente. Sólo los eventos pueden venir vacíos.
- Un código de estadística desconocido con un valor no numérico se guarda como nulo con unidad `unknown` y advertencia.
- Las versiones de los parsers no cambian, porque lo ya guardado no contiene esos casos.

## Corrección posterior: observaciones tardías (migración 0007)
`bronze.raw_observations` registra cada observación, también las que repiten contenido y no guardan payload. Si llega tarde un contenido distinto, el contenido que interrumpe se guarda otra vez en su primera observación posterior. Así, A el día 0, A el día 3 y B del día 1 importado al final producen A, B, A, y A sigue vigente. Nada se actualiza; revertir 0007 conserva los payloads y pierde sólo ese registro.
