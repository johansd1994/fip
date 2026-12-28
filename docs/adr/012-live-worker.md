# ADR 012-live-worker: Worker en vivo con planificador propio

Estado: aceptada por el usuario. Fecha: 2026-12-27.

## Contexto
El [ADR 006](006-quota-live.md) pide un scheduler único con presupuesto persistente. El stack preveía APScheduler 3. El intervalo entre consultas depende de la cuota disponible y de los partidos en curso, y cambia después de cada consulta. El worker de trabajos de S07 es serial: una reconstrucción de features bloquearía las consultas en vivo.

## Decisión
- Un proceso aparte para el seguimiento en vivo, con candado de sesión en PostgreSQL que impide un segundo.
- Una función pura decide la próxima acción a partir de la hora, los partidos y la cuota guardados en la base. No se usa APScheduler.
- Cupos separados en 24 horas móviles: 50 para en vivo y 40 para lo demás, dentro del tope de 90 ([ADR 010](010-rolling-quota-window.md)).
- La API detecta cambios leyendo una tabla numerada; no se añade cola de mensajes ni otro servicio.

## Alternativas descartadas
- APScheduler: aporta horarios fijos y persistencia de tareas que aquí no se usan, y su estado podría contradecir al de la cuota.
- El worker de trabajos existente: comparte la espera con tareas largas.
- `LISTEN/NOTIFY`: avisa antes, pero pierde mensajes si la API está desconectada; haría falta igual la tabla.

## Consecuencias
Son dos procesos de fondo, cada uno único en su función. APScheduler deja de ser necesario. Los avisos pueden tardar hasta 2 segundos más, irrelevante frente a consultas cada 5 minutos o más. El cupo sin usar de un propósito no pasa al otro.

## Verificación
Planificador probado sin reloj ni red; dos workers, caída del proceso y cuota agotada contra PostgreSQL, en Sprint 09.
