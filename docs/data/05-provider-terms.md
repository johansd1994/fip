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
Fuente: texto de https://www.api-football.com/terms aportado por el usuario el 2026-12-22 (traducción al español; prevalece el original). El usuario lo leyó y confirmó el uso local.

| Tema | Condición | Efecto en FIP |
|---|---|---|
| Canal de suscripción | Dashboard propio: no es posible exceder la cuota. RapidAPI: **puede cobrar excedentes** | Usar sólo dashboard.api-football.com. El cliente sólo acepta el host `v3.football.api-sports.io` |
| Cuota diaria agotada | Cuenta suspendida por el resto del día | Tope interno de 90 |
| Restablecimiento (dashboard) | 00:00:00 UTC | Las ventanas móviles siguen siendo válidas y más estrictas (ADR 010) |
| Límite por minuto | Incumplirlo es falta sustancial: bloqueo por firewall o cancelación sin aviso | Tope interno de 8; un 429 nunca se reintenta |
| Cuentas | Individuales; prohibido tener varias para ampliar el plan gratuito | Una cuenta y una clave |
| Reventa | Prohibida sin permiso | No aplica |
| Publicar datos | No se otorga licencia de uso y publicación en aplicaciones, sitios o productos; corresponde al usuario obtenerla | Uso local; nunca subir datos a GitHub |
| Logos e imágenes | Sólo identificación; pueden tener derechos de terceros | No publicarlos |
| Apuestas, TV, fantasy y medios masivos | Pueden requerir licencias adicionales | Fuera de alcance |
| Plan gratuito | Todos los endpoints, con datos limitados y modificables sin aviso | Medir temporadas y cobertura reales |
| Calidad | Datos "tal cual", con posibles errores | Reglas de calidad de datos |
| Almacenamiento local y ML | **No mencionados**: ni autorizados ni prohibidos expresamente | Interpretación: uso personal local. Revisar antes de publicar datos o modelos |

Comprobado el 2026-12-22 (ver [cobertura](06-coverage.md)): 100/día, cabeceras de saldo y `ids` no disponible en Free. Datos previos de resúmenes de búsqueda: 100 solicitudes/día y 10/min; cabeceras `x-ratelimit-requests-remaining` (día) y `X-RateLimit-Remaining` (minuto); `/status` no consumiría cuota diaria, aunque FIP lo cuenta; `/fixtures?ids=` aceptaría hasta 20 partidos con detalle, según plan.

## Estado
- StatsBomb: revisado; uso local, no comercial y sin redistribución.
- API-Football: términos revisados; uso local, sin publicación de datos. Las llamadas reales requieren clave y autorización del usuario.
- Aceptadas en el [ADR 013](../adr/013-season-datasets.md), revisadas el 2026-12-28:
  - 11footy: CC BY-NC 4.0; uso no comercial con atribución. No declara el origen de sus datos.
  - Open Matchday: uso no comercial con atribución; se aplican además los términos de cada fuente que reúne. En uso desde la entrega C1 para resultados de 2026/27, sólo en local; la pantalla lo nombra como fuente.
  - openfootball: CC0, dominio público.
