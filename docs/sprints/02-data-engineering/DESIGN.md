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

Bronze no guarda dos veces un contenido idéntico. Si el proveedor corrige una temporada y luego vuelve al contenido anterior, ese regreso no se registra. Resolver en T02-04.
