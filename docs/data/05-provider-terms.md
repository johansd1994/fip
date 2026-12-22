# Términos de los proveedores

Revisión: 2026-12-22. Resumen técnico, no asesoría legal. Uso previsto: personal, local, no comercial.

## StatsBomb Open Data
Fuente leída completa: `LICENSE.pdf` del repositorio, *StatsBomb Public Data User Agreement*, actualizado el 8 de septiembre de 2023.

| Tema | Condición | Efecto en FIP |
|---|---|---|
| Análisis e investigación | Permitido (1.1) | Uso local previsto compatible con el propósito declarado |
| Distribuir, reproducir o entregar datos a terceros | Prohibido (1.2.1, 7) | Nunca subir datos a GitHub; `data/` permanece ignorado |
| Editar o modificar los datos | Prohibido (1.2.1, 7) | Raw inmutable; las transformaciones son análisis local, no una versión redistribuida |
| Explotación comercial de datos o análisis | Prohibido (1.2.2) | Proyecto no comercial |
| Publicar análisis | Requiere logo de StatsBomb (1.4) y citar la fuente | Obligatorio en exportaciones y capturas publicadas |
| Registro | Solicitado: nombre y correo en statsbomb.com/resource-centre (2.2) | Acción pendiente del usuario |
| Entrenamiento de ML y almacenamiento local | No mencionados expresamente | Interpretación: análisis local; no publicar datos ni modelos sin revisarlo |

Commit de `master` observado: `4b73468fc5b0f1950f9f66fada70ad3a4f9327cb` (2026-09-07). Se fijará al implementar T01-03.

## API-Football
El sitio devuelve 403 a la lectura automática. Lo siguiente proviene de resúmenes de búsqueda de páginas oficiales, **no de una lectura directa**. El usuario debe leer https://www.api-football.com/terms y confirmar.

| Tema | Indicado | Estado |
|---|---|---|
| Plan Free | 100 solicitudes/día, 10/min | Confirmar en dashboard |
| Cuota agotada | Suspensión hasta terminar el período; cobro de excedentes no confirmado ni descartado | Confirmar; no registrar medio de pago |
| Restablecimiento | 00:00 UTC en unas páginas; hora de suscripción en parte de los términos | En conflicto; ver ADR 010 |
| Cabeceras | `x-ratelimit-requests-remaining` (día), `X-RateLimit-Remaining` (minuto) | Confirmar en la primera respuesta |
| `/status` | No consumiría cuota diaria | FIP lo cuenta igualmente |
| `/fixtures?ids=` | Hasta 20 partidos con eventos, alineaciones, estadísticas y jugadores; puede depender del plan | Confirmar; reduciría una temporada de cinco ligas a unas 90 solicitudes |
| Reventa | Prohibida | No aplica |
| Publicar datos | Los términos no otorgarían licencia de publicación | No publicar datos |
| Almacenamiento | Las guías recomiendan guardar en caché; no es una cláusula de licencia | Confirmar en términos |
| ML | Sin mención encontrada | Confirmar en términos |

## Estado
- StatsBomb: revisado; uso local, no comercial y sin redistribución.
- API-Football: **BLOCKED** para datos reales hasta que el usuario confirme los términos.
