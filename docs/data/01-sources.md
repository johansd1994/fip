# Fuentes, cobertura y derecho de uso

| Fuente | Uso | Limitación |
|---|---|---|
| API-Football v3 | Calendarios, resultados, eventos, estadísticas, lesiones, alineaciones, tablas, transferencias | Cobertura por liga/temporada; clave, cuota, no garantía inmediata. Free no es licencia abierta. |
| StatsBomb Open Data | Entrenamiento histórico, pases con receptor, tiros/xG, alineaciones, 360 seleccionados | Competiciones seleccionadas; no live ni tracking continuo. Atribución, revisar licencia/uso y distribución. |

URLs: https://www.api-football.com/documentation_v3 ; https://www.api-football.com/pricing ; https://dashboard.api-football.com/ ; https://github.com/hudl/open-data .

## Inventario API-Football (validar parámetros exactos con Swagger/doc)
| Endpoint | Criterio de ingesta |
|---|---|
| /leagues | Resolver cobertura por season; conservar flags |
| /fixtures?league=&season= | Calendario/resultados y estado |
| /fixtures?live=all | Lote de fixtures en curso, filtrar watchlist |
| /fixtures/events?fixture= | Eventos disponibles, reconciliar VAR/correcciones |
| /fixtures/statistics?fixture= | Estadísticas si coverage true |
| /fixtures/lineups?fixture= | Alineaciones y instante observado |
| /fixtures/players?fixture= | Rendimiento por jugador |
| /injuries?league=&season= | Bajas reportadas; no confundir con diagnóstico o lesión en directo |
| /sidelined?player= | Histórico de ausencias, según cobertura |
| /teams, /players | Referencias y paginación |
| /standings?league=&season= | Snapshots de clasificación |
| /transfers?player= | Transferencias; opcional |
| /predictions | Excluido del entrenamiento; opcional comparador externo aislado |

Headers: x-apisports-key (server-only); revisar headers diarios y por minuto. Plan Free publicado: 100 solicitudes/día y 10/min; presupuesto interno 90/día, 8/min configurable. Prioridad: calendario y lesiones antes de partido, reservar 50 de las 90 para live de un conjunto piloto. Ejemplo 180 min/5 min = 36 polls del endpoint agregado (sin otros endpoints). Las llamadas auxiliares se deducen del mismo presupuesto; si no alcanza, aumentar intervalo o reducir alcance. Presupuesto de cuenta prevalece sobre contador local. No supongas hora de reset sin confirmar headers/dashboard: se aplican ventanas móviles ([ADR 010](../adr/010-rolling-quota-window.md)). Condiciones revisadas en [términos](05-provider-terms.md).

## StatsBomb
Fijar commit SHA y licencia al iniciar; manifest paths/hashes, competitions.json → matches/{competition}/{season}.json → events/{match}.json → lineups/{match}.json → three-sixty opcional. No asumir que todo partido tiene 360. Mantener exportación como archivos JSON en data/external sólo tras verificar permiso, ingesta raw referenciada y versionada. Al publicar análisis con StatsBomb, incluir atribución y marca conforme a sus términos. No se incluye ningún dato original en este ZIP.

## Checklist de aceptación S01
- [ ] Leer y registrar términos y permisos de retención, uso derivado y entrenamiento; no persistir datos reales si no está permitido.
- [ ] Validar plan y cuota real. Key sólo .env.
- [ ] Construir coverage matrix por provider, season, league, tipo (fixtures, lineups, injuries, events, passing, xG, 360), min/max fecha, conteos, null rates, freshness.
- [ ] Elegir competición piloto con volumen y acceso suficiente; preferir solapamiento entre fuentes, no forzar ligas.
- [ ] Registrar timestamp original y fecha de adquisición. Datos históricos descargados ahora no tienen automáticamente 'available_at' antiguo; sólo aplicar disponibilidad reconstructible con evidencia. Caso desconocido: excluir de backtest histórico.
- [ ] Verificar/medir latencia observada de lesiones sin prometer inmediatez; distingue reportado, confirmado si fuente lo afirma, desconocido y recuperado.
