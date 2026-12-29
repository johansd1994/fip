# Sprint 09 — Review
Estado: EN CURSO. Sólo la entrega 2 tiene evidencia; ninguna solicitud real.
| Criterio | Evidencia real | Resultado |
|---|---|---|
| A09-01 | Entrega 2, con proveedor simulado | PARCIAL: falta uso real |
| A09-02 | Estados, correcciones y rojas de la repetición sintética | PARCIAL: falta la predicción |
| A09-03 | Por registrar | PENDING |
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

## Documentación y diseño
Pendiente. Enlazar los documentos que se actualizaron y verificar trazabilidad.
## Riesgos, deuda y acciones
- Causa sin determinar de que la 0013 figurara como aplicada sin estarlo. Tras migrar, comprobar la versión desde una conexión nueva.
- La forma de los eventos en la respuesta en vivo no está confirmada con el proveedor.
- Nada impide todavía que 2026/27 pase a ser la temporada por defecto cuando el worker guarde datos reales. Resolver antes de activarlo.
- `GET /data/quota` muestra el saldo global: puede quedar saldo aunque el cupo general esté agotado.
- Un partido añadido después de consultar el calendario del día no se sigue.
- Si PostgreSQL se reinicia, el worker termina y hay que volver a iniciarlo.
- Falta añadir `LIVE_ENABLED` y `API_FOOTBALL_LIVE_RESERVE` a `.env.example`.
## Aceptación
Pendiente de revisión del usuario; no se autoriza el siguiente sprint automáticamente.
