# Sprint 10 — Graph Analytics

Estado: planificado, no aceptado.
## Objetivo
Construir grafos históricos y visualización táctica reproducible.
## Dependencias
S02,S03,S08. Confirmar Definition of Ready y gates con el usuario.
## Alcance
Passing networks dirigidas ponderadas, centralidad, comunidades, robustness, Graph Lab.
## Entregables
Graph engine, metrics, Graph Lab, toy tests y reporte táctico.
## Criterios de aceptación
| ID | Criterio | Evidencia esperada |
|---|---|---|
| A10-01 | Grafo reproducible | Toy A→B=2/B→C=3/A→C=1 densidad .5; idempotencia snapshot/hash. |
| A10-02 | Métricas correctas | Prueba directed weights, inverse distance, isolated/empty, seed y missing. |
| A10-03 | Escenario transparente | Remove B deja 1/6 volumen y 2 nodes, original intacto; threshold visual no altera métricas base. |
| A10-04 | Graph Lab operativo | API/UI historical labels, keyboard/table/unknown coverage; no feed live. |

## Riesgos y mitigación
Node/receiver missing, posiciones no disponibles; etiquetar cobertura.
## Documentación obligatoria
Actualizar [diseño](DESIGN.md), [backlog](BACKLOG.md), [plan de pruebas](TEST-PLAN.md), [review](REVIEW.md), [estado](../../03-project-status.md), [trazabilidad](../../quality/traceability.md), changelog, ADR, contratos y diccionario si cambian.
## Gate de salida
Todos los criterios evaluados y evidencia registrada. No iniciar siguiente sprint sin aceptación del usuario.
