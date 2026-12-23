# Sprint 03 — Backlog
Estado inicial: todas las tareas pendientes. Cada fila es una unidad revisable; estimación inicial S/M/L a ajustar con hardware y datos.
| ID | Tarea | Depende de | Est. | Estado |
|---|---|---|---|---|
| T03-01 | Extraer perfil de cobertura y missingness por fuente/temporada, duplicados/calidad. | S02 | M | IN PROGRESS |
| T03-02 | Calcular distribuciones goles, home advantage, form/rates, sample counts y split temporal candidato. | T03-01 | L | TODO |
| T03-03 | Comparar datos solapados sin mezclar xG; detectar diferencias/edge cases ET, cancelados. | T03-02 | L | TODO |
| T03-04 | Generar notebook ejecutable y reporte markdown con gráficas y metadata. | T03-03 | L | TODO |
| T03-05 | Definir cohorte/tamaño y limitaciones para S04; actualizar contract mart. | T03-04 | M | TODO |
## Secuencia de trabajo
Una tarea a la vez; rama propuesta feat/sXX-tema, revisar diff y criterios; tests y documentación en el mismo cambio. Si bloqueo de licencia, entorno, cuota o dataset, documentar y pedir decisión antes de continuar. No hacer push automático. Vincular commit/PR local únicamente si existe.
