# Diseño UX/UI

## Dirección visual
Aplicación original, orientada a análisis y no a marketing. Desktop-first, adaptable a móvil. Sidebar izquierda (240 px, colapsable), topbar con filtros contextuales, contenido en grid 12 columnas, fuente system/Inter si disponible localmente, densidad media. Tema oscuro petróleo/verde menta; tema claro blanco grisáceo. No recargar con badges; identidad FIP tipográfica. Usar iconos accesibles y gráficos editables/alternativa tabla.

| Token | Dark | Light |
|---|---|---|
| canvas | #101A25 | #F3F6F5 |
| surface | #172533 | #FFFFFF |
| border | #314654 | #D6E0DD |
| control-border | #5F7A8A | #71878E |
| text | #F1F5F4 | #172A35 |
| secondary | #B1C3C8 | #53666D |
| accent | #66D9AD | #147653 |
| warning | #F5C76E | #92530A |
| error | #F29CA2 | #B5273C |
| blue-series | #75ABF5 | #265C9A |

Spacing 4/8/12/16/24/32 px; radius 10–14 px; cards sin exceso de sombras. Contraste AA a verificar con herramientas (no afirmado). H/D/A con color + texto, sin depender sólo de color. Focus visible; inputs label y teclado. Layout móvil una columna, tabla scroll horizontal con cabeceras, nav collapsible.

`border` separa superficies y es decorativo. `control-border` (Sprint 08) delimita los controles cuyo único límite es el borde (campos, selectores y botones), que WCAG 1.4.11 pide a 3:1: medido en las pantallas, mínimo 3,88:1 en tema oscuro y 3,47:1 en claro (antes 1,78:1 y 1,24:1). El texto mide como mínimo 5,41:1 (oscuro) y 5,16:1 (claro). Las pruebas de extremo a extremo comprueban ambos. No se ha probado con lectores de pantalla.

## Navegación y pantallas
| Ruta | Elementos y acciones | Estados especiales |
|---|---|---|
| /dashboard | Filtros liga/season/date, próximos partidos, tendencias, métricas y actualización | sin cobertura, no hay partidos |
| /live | Partidos watchlist, timeline eventos, score/minuto, evolución probabilidades, stats | no partidos, cuota agotada, stale, corrected |
| /predictions | Próximos 7 días por día, filtro de competición, H/D/A, goles esperados, tres marcadores, más de 2,5, procedencia y «Cómo va» ([ml/02](../ml/02-upcoming-predictions.md)) | sin partidos, sin calcular, atrasada, empezado, sin modelo |
| /teams | comparar equipos, rolling form, radar + tabla de unidades, local/visitante, plantilla actual (sin filtros) | sample insuficiente, sin planillas en la temporada |
| /players | equipo actual y fecha de su última planilla, historial aparte, métricas per90/minutos, tendencia, observaciones bajas, comparación | minutos cero, injury unknown, sin partidos esta temporada |
| /models | runs, LogLoss/Brier/MAE, calibración, cohort/split, promover (confirmación) | sin runs, job failed, no mejora |
| /data | runs, cobertura, cuota, mappings pendientes, jobs autorizados | permission unknown, stopped, retry |
| /graphs | partido/ventana/equipo, passing pitch, centralidad/table, umbral visual, ausencia simulada | grafo histórico sólo, huecos, OOV |

Flujos: Dashboard → selección fixture → Predictions → detalle de datos/versión; Live → timeline → recalculo; Data → run detail → error/redacted → reintento explícito; Graph → snapshot → sensibilidad → comparación model lab. Persistir filtros en URL/local state no secreto; invalidar queries por datos/versiones. S08 integra TanStack Query, router y chart library después de lock. Las gráficas deben exponer units y fuente/as-of. Etiquetar demo/synthetic siempre.
## Prototipo
Abrir prototype.html offline. Incluye ocho pantallas navegables, selector de tema y simulación visual de grafo; contenido ficticio, sin endpoints ni entrenamiento. Las implementaciones por sprint ajustan contratos, estados y evidencias.
