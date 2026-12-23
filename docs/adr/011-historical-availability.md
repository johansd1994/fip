# ADR 011-historical-availability: Disponibilidad de resultados históricos

Estado: aceptada por el usuario. Fecha: 2026-12-23.

## Contexto
Los históricos se descargaron después de jugados: su `available_at` real es posterior a cualquier cutoff y dejaría todas las features vacías. La fuente no informa cuándo se publicó cada resultado.

## Decisión
Para construir features, un resultado se considera conocido en:
- inicio del partido + 24 horas, si es la primera versión finalizada que recibió el sistema y se observó después de ese momento;
- su `available_at` real en los demás casos, incluidas las correcciones.

Ningún resultado se considera conocido antes de 90 minutos después del último inicio informado para ese partido desde su primer resultado. Si la fecha se corrige más tarde, las 24 horas se cuentan desde la fecha corregida.

La regla vive en el cálculo de features y no modifica `available_at` en silver.

## Alternativas descartadas
Fin estimado del partido (2 a 3 horas): más ajustado, sin beneficio porque el menor intervalo entre partidos de un equipo es de 64 horas. Usar la fecha de descarga: impide todo análisis histórico.

## Consecuencias
La versión inicial de un histórico puede incluir correcciones hechas después del partido, que no se pueden detectar. Un partido suspendido y completado más de 24 horas después se daría por conocido antes de tiempo.

## Verificación
Pruebas con resultados a ambos lados del cutoff y con correcciones tardías, en Sprint 04.
