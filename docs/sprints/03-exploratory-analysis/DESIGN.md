# Sprint 03 — Diseño técnico y visual
Estado: aprobado por el usuario el 2026-12-23 e implementado. Jupyter y Matplotlib se agregan al grupo de dependencias `analysis`, sólo para desarrollo.

## Diseño técnico
Notebooks reproducibles + src/analytics queries. Gold team_match_metrics (goles regulación, tiros, xG separado por provider). Denominadores por stat/fixture y minutes. Export charts only authorized derived. Cohort manifest y hash de SQL.
## Datos disponibles (API-Football, 2022/23 a 2024/25)
| Grupo | 2022/23 | 2023/24 | 2024/25 | Total |
|---|---|---|---|---|
| Cinco ligas, temporada regular | 1.826 | 1.752 | 1.752 | 5.330 |
| Descenso o desempate de liga | 3 | 4 | 4 | 11 |
| Champions y Europa League, todas las fases | 389 | 389 | 548 | 1.326 |

- Los 6.667 partidos terminaron y tienen marcador a los 90 minutos: 6.604 en tiempo regular, 30 en prórroga y 33 en penaltis.
- Ligue 1 pasa de 380 a 306 partidos por temporada, y las copas cambian de grupos a fase de liga en 2024/25: ningún conteo se compara entre temporadas sin normalizar.
- Tiros, xG y estadísticas de jugador sólo existen en cuatro partidos: no hay distribución que estimar.

## Cohorte y split propuestos
| Conjunto | Temporada | Uso |
|---|---|---|
| Entrenamiento | 2022/23 | Ajuste inicial |
| Validación | 2023/24 | Walk-forward por fecha; hiperparámetros y calibración |
| Test | 2024/25 | Sellado hasta la evaluación final de S05/S06 |

- Cohorte principal: temporada regular de las cinco ligas. Descenso y copas se analizan aparte: tienen eliminatorias, sedes neutrales y equipos con muy pocos partidos.
- El objetivo es el resultado a los 90 minutos; prórroga y penaltis no cuentan.
- El EDA de resultados usa sólo 2022/23 y 2023/24. De 2024/25 se informan conteos y calidad, no goles ni resultados.
- Exposición previa: al preparar este diseño se consultaron las medias de goles y la proporción de local, empate y visitante de 2024/25 por competición, y en S02 los puntos de tres equipos de Premier League. Ninguna decisión de este diseño se basa en ellas; se declara porque el test ya no es completamente ciego.

## Entrega
1. `src/analytics`: funciones deterministas para tasas con denominador, intervalo de confianza y tamaño de muestra. Un valor ausente no es cero.
2. Migración `gold.team_match_metrics`: una fila por partido y equipo con goles a favor y en contra a 90 minutos, localía, puntos y banderas de fuente. Tiros y xG nulos cuando no hay dato.
3. Comando que genera el reporte y un manifest con versión de código, hash de cada consulta, hash de los payloads de origen, cohorte y conteos. Dos ejecuciones sobre los mismos datos producen los mismos hashes.
4. Notebook que lee esas funciones; no contiene lógica propia. Se versiona sin outputs.
5. Reporte en español con tablas agregadas. No incluye filas del proveedor.

### Comandos
```bash
uv sync --group dev --group analysis --group models
uv run python -m src.pipelines.transformation.cli metrics
uv run python -m src.pipelines.reporting.cli eda   # escribe en reports/generated/eda
```

### Reglas implementadas
- Sellado: sólo una consulta lee goles o puntos, no recibe la temporada como parámetro y usa una lista de temporadas permitidas. El tipo de resultado rechaza cualquier otra. Una prueba cambia todos los marcadores de la temporada sellada y obtiene un reporte idéntico.
- La media lleva intervalo sólo con 10 fechas o más; con menos, el remuestreo da un margen engañosamente estrecho. El gráfico mensual omite esos meses.
- El intervalo de Wilson supone partidos independientes; es una aproximación.
- El reporte se genera en una transacción de sólo lectura. Si gold no coincide con silver, lo avisa y termina con 1.

### KPIs iniciales
| KPI | Unidad | Denominador |
|---|---|---|
| Goles por partido | goles a 90 minutos, ambos equipos | partidos con marcador |
| Local, empate y visitante | % | partidos con marcador |
| Ventaja de local | goles por partido, local menos visitante | partidos con marcador |
| Puntos por partido | puntos del resultado a 90 minutos | partidos con marcador |
| Métrica por 90 | total × 90 / minutos | minutos conocidos y mayores que cero; función probada, sin datos suficientes para informar |

## Comparación entre fuentes (T03-03)
Las temporadas completas de StatsBomb descargables no coinciden con 2022/23 a 2024/25, y el mapping está en S10. Aquí se documentan las diferencias de definición; la comparación numérica queda bloqueada hasta S10.

## Diseño UX / criterio visual
Dashboard y Team/Player Analytics: calendario/datos, tendencias/series y comparación. Diseñar filtros y empty states; tablas accesibles.
## Integración
- Revisar [arquitectura](../../architecture/01-system.md), [módulos](../../architecture/03-modules.md), [modelo data](../../data/02-data-model.md), [contrato API](../../api/01-contract.md), [UX/UI](../../design/01-ux-ui.md) y ADR relevantes.
- Fuente/versión/cutoff explícitos, errores visibles, no datos inventados. Cambios de esquema con migración, cambios de features con versión y cambios de contrato con pruebas.
- Diseño visual base: [prototipo](../../design/prototype.html). Cuando aplique UI, actualizar pantallas y capturas; si sprint no tiene UI, entregar esquema CLI/reporte y no fingir dashboard listo.

## Riesgos
Sparse/missing data y sesgo por competiciones; no asumir extrapolación.
## Validación del diseño
Registrar cambios respecto a esta propuesta, diagramas/decisiones y ejemplos de contratos antes de implementar. Revisar dependencias de S02, pruebas y cobertura.
