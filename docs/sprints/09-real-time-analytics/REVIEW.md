# Sprint 09 — Review
Estado: EN CURSO. Sólo la entrega 2 tiene evidencia; medición real hecha con 11 solicitudes, sin ejecutar el worker contra el proveedor.
| Criterio | Evidencia real | Resultado |
|---|---|---|
| A09-01 | Entrega 2, con proveedor simulado | PARCIAL: falta uso real |
| A09-02 | Estados, correcciones, rojas y predicción recalculada en la repetición sintética | PARCIAL: falta uso real |
| A09-03 | API en vivo y WebSocket: huecos, reconexión, atraso y base caída | PARCIAL: falta la pantalla |
| A09-04 | Por registrar | PENDING |
## Implementación y cambios
Entrega 2, en commits locales (b0246f8 diseño, b128a18 cuota y estados, feb887a worker, y el que añade la repetición sintética): cuota por propósito (50 en vivo, 40 general), migración 0014, lectura de `live=` y `date=`, planificador puro, worker único (`python -m src.pipelines.live.cli run`, apagado por defecto) y repetición sintética (`replay`, sólo en bases `_test`). Decisión en el [ADR 012](../../adr/012-live-worker.md).
## Pruebas y demo
Entrega 2, 2026-12-27, equipo local:

- `pytest tests/unit`: 1.115 pasan. `pytest -m integration tests/integration`: 390 pasan, en cuatro bases de prueba. Ruff, Black y mypy sin errores.
- Seis fallos introducidos en copias aisladas sobre cuota, orden de las observaciones, rojas desconocidas y goles anulados: en las tres copias fallaron pruebas.
- `replay --speed 300` con reloj real: 38 solicitudes en vivo (33 correctas, 2 errores HTTP, 1 límite, 2 sin respuesta) y 2 generales. Los ocho partidos terminaron en el estado previsto y un gol quedó marcado como corregido.
- Un segundo worker lanzado a la vez terminó con código 1. `replay` contra la base principal y `run` sin habilitar terminaron con código 2, sin consultar.

Ajustes posteriores a la revisión: sólo los errores de conexión se reintentan; el código de un fallo de la base se borra al recuperarse; la reserva en vivo sin definir se ajusta a un presupuesto menor; `--speed` debe ser finito; documentado el estado en juego del calendario; y pruebas de concurrencia, de la guarda de `replay`, del reloj acelerado y de independencia del orden. Con ellos pasan 1.130 unitarias y 393 de integración, y un worker lanzado contra una base sin la 0014 termina con código 1 en 3 segundos.

Los commits de cuota y de worker se probaron además por separado: 1.081 y 1.115 unitarias, 353 y 374 de integración.

Sin ejecutar: solicitudes reales, `run` contra el proveedor y Ctrl+C en una terminal.
### Migración de la base principal (2026-12-28, autorizada)
Respaldo completo restaurado en una copia idéntica (38 tablas, filas y hash del contenido). Ensayo de 0013 y 0014 en la copia y después en la base principal: mismo esquema y contenido en ambas, datos anteriores sin cambios y seis tablas nuevas vacías. Versión 0014 comprobada desde una conexión nueva. La API respondió 200 en las cinco rutas probadas y `POST /jobs` sigue en 403.

### Medición con partidos reales (2026-12-28 y 2026-12-29, autorizada)
11 de 12 solicitudes, guardadas sólo en bronze. Partidos: Hull City–Leeds, Tottenham–Brighton y Everton–Manchester City.

| Consulta | Resultado |
|---|---|
| `live=all`, cuatro veces | 48 a 50 partidos, de 0,28 a 0,78 s. Trae marcador, minuto, goles, tarjetas y cambios |
| `live=39` | Rechazada por el proveedor |
| `live=39-140-135-78-61` | 3 partidos, los mismos datos que `live=all` |
| `fixtures/events` de un partido | Los mismos 7 eventos que ya traía la consulta en vivo |
| Lesiones de Hull City–Leeds | 15 filas la víspera y 12 durante el partido: una pasó de duda a baja segura y tres dejaron de figurar |

- Tres consultas separadas por unos cinco minutos avanzaron 5 y 6 minutos de juego, sin retrocesos ni eventos retirados.
- Sin medir: el retraso exacto entre un hecho y su aparición (sólo se sabe que una tarjeta del minuto 52 apareció en la consulta siguiente), goles anulados, expulsiones y la hora de publicación de las bajas.

### Predicción en vivo, cálculo de T3b (2026-12-31, equipo local, datos sintéticos)
`in_play.cli register` y cálculo en el worker ([diseño](../../ml/04-in-play.md#diseño-de-t3b)). `pytest` unitario en tres grupos: 1.504 pasan. Integración de los archivos que mencionan en vivo, repetición, registro o próximos partidos, en tres bases de prueba: 351 pasan. Tras el último ajuste (importación diferida del modelo) se repitieron sólo las pruebas en vivo. Ruff, Black y mypy (módulos tocados) sin errores. `register --write` ejecutado en una base de prueba con el modelo y la evaluación reales; la base principal no se tocó y no hubo solicitudes al proveedor.

Después de la revisión se corrigieron cuatro casos: un cálculo fallido al reiniciar se reintenta en la vuelta siguiente, un partido con error no frena a los demás, y un modelo alterado o incompleto no se usa. Además, una prueba del worker cerraba el candado de cualquier base del servidor, también el de un worker real: ahora sólo el de la suya. Integración completa antes de esas correcciones: 555 pasan; después se repitieron las pruebas en vivo.

### API en vivo, T3b (2026-12-31, equipo local, datos sintéticos)
`GET /live`, `GET /fixtures/{id}/live` y `WS /ws/live` ([contrato](../../api/01-contract.md#en-vivo-s09)). Servidor real (uvicorn en el puerto 8765, base `_test`) alimentado por `replay --speed 600`: 170 avisos `changed` y 2 `heartbeat`; `reset` sin posición y con una posterior a la base; 403 con `Origin` ajeno o ausente y con `Host` ajeno; cierre 1009 con un mensaje grande; al detener el servidor con un canal abierto, cierre 1012. Resultados de las suites en el [plan de pruebas](TEST-PLAN.md).

- Sin eventos en la API: sólo están en bronze.
- Sin medir: demora hasta la pantalla y proveedor real.

### Pantalla En vivo (2026-12-31, equipo local, datos sintéticos)
`/live` reemplaza el aviso pendiente: estado (conexión, worker, última observación, próxima consulta y cuota), partidos por fase y partido elegido en la dirección (`?match=`), con gráfico y tabla de su evolución. Relee `GET /live` y la evolución abierta cada 30 segundos y cuando el canal avisa; sin canal, reintenta con espera creciente. Sin dependencias nuevas.

| Decisión | Motivo |
|---|---|
| «Antes» usa el pronóstico previo de M3, o el campeón si falta | M3 es el punto de partida del cálculo en vivo: la diferencia muestra el efecto del partido, no el cambio de modelo |
| El partido elegido sólo puede ser uno de los del día | La lectura del historial no trae equipos; los demás tienen su página |
| Se anuncian en voz sólo los cambios de marcador y la conexión perdida | Evitar ruido en lectores de pantalla |

Comprobado en Edge contra `replay --speed 60` en una base `_test`, a 1366 y 375 px: sin desplazamiento lateral, reconexión tras detener y reiniciar la API, y como único error de consola el del propio navegador al rechazarse la conexión con la API detenida. Sin probar: lectores de pantalla, demora p95 y proveedor real.
La revisión aprobó la pantalla con tres observaciones, corregidas con una prueba que fallaba antes: el resultado a los 90 minutos ya no se anuncia como un marcador nuevo, un canal 45 segundos sin mensajes se da por perdido y se reconecta, y recargar la página no mueve el foco. Después: 250 pruebas web y 65 en navegador pasan.

El 2026-12-31 se ensayó con una copia de la base principal (borrada después) y un partido real con datos en vivo simulados: el calendario de API-Football se unió al partido ya guardado sin duplicarlo, y la predicción respondió al gol y a la roja. El 2027-01-01 se registró `in_play-261a26697bc2` en la base principal, con respaldo previo verificado.

## Documentación y diseño
Pendiente. Enlazar los documentos que se actualizaron y verificar trazabilidad.
## Riesgos, deuda y acciones
- Causa sin determinar de que la 0013 figurara como aplicada sin estarlo. Tras migrar, comprobar la versión desde una conexión nueva.
- La forma de los eventos en vivo está confirmada para goles, amarillas y cambios; falta ver una expulsión y un gol anulado.
- Nada impide todavía que 2026/27 pase a ser la temporada por defecto cuando el worker guarde datos reales. Resolver antes de activarlo.
- `GET /data/quota` muestra el saldo global: puede quedar saldo aunque el cupo general esté agotado.
- Un partido añadido después de consultar el calendario del día no se sigue.
- Si PostgreSQL se reinicia, el worker termina y hay que volver a iniciarlo.
- Falta añadir `LIVE_ENABLED` y `API_FOOTBALL_LIVE_RESERVE` a `.env.example`.
## Aceptación
Pendiente de revisión del usuario; no se autoriza el siguiente sprint automáticamente.
