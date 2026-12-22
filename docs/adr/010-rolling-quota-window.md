# ADR 010-rolling-quota-window: Cuota por ventanas móviles

Estado: aceptada por el usuario. Fecha: 2026-12-22.

## Contexto
ADR 009 exige no superar nunca el plan gratuito. Las páginas del proveedor se contradicen sobre la hora de restablecimiento, y un contador por día calendario podría permitir hasta el doble de solicitudes alrededor de un corte mal supuesto.

Actualización 2026-12-22: los términos aclaran que la cuenta del dashboard restablece a las 00:00 UTC y que la hora de suscripción corresponde a RapidAPI. La decisión se mantiene: no depende de la hora y protege también el límite por minuto, cuyo incumplimiento puede cancelar la cuenta.

## Decisión
- Máximo 90 intentos en cualquier ventana móvil de 24 horas y 8 en cualquier ventana de 60 segundos.
- Reserva atómica en PostgreSQL antes de cada HTTP, incluidos reintentos, páginas y `/status`. Las reservas no se devuelven.
- Sin base de datos no hay solicitud. Un 429 bloquea nuevos intentos hasta `Retry-After`.
- La configuración rechaza presupuestos superiores a 100/día o 10/min.
- El saldo informado por el proveedor prevalece cuando es menor que el local.

## Alternativas descartadas
Contador por día UTC: depende de una hora sin confirmar. Contador en memoria: se pierde al reiniciar.

## Consecuencias
Puede esperar más de lo estrictamente necesario tras un restablecimiento. La garantía cubre las solicitudes hechas por FIP; usar la misma clave en otra herramienta sólo se detecta mediante las cabeceras. La reserva de 50 solicitudes para live se aplaza a S09, cuando exista ese consumo.

## Verificación
Simulación de cortes, concurrencia sobre PostgreSQL y errores HTTP simulados. Ver [review](../sprints/01-source-integration/REVIEW.md).
