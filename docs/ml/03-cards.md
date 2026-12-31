# Pronóstico de tarjetas

Estado: aprobado por el usuario el 2026-12-31. La entrega T1 está autorizada; la base principal y cada commit se autorizan por separado.

## Objetivo
Mostrar antes de cada partido de las cinco ligas cuántas amarillas se esperan y qué titulares tienen más riesgo de recibir una. Guardarlo antes del inicio para medirlo después.

## Qué se midió
Prueba exploratoria, partido a partido y sólo con fechas anteriores. Se ajusta desde 2022/23 y se mide en 2023/24 (1.752 partidos de liga). No se leyó 2024/25 ni 2025/26.

| Pregunta | Resultado |
|---|---|
| ¿El historial de los dos equipos mejora el promedio de la liga? | Sí, poco: LogLoss por equipo de 1,697 a 1,689; mejora 0,008 (IC 95 %: 0,000 a 0,016) |
| ¿Y el historial de los titulares? | Sí: 1,686; mejora 0,011 (0,004 a 0,018). Sobre el historial de equipo la ventaja no es concluyente |
| ¿Se distingue qué titular recibirá una amarilla? | Sí: el 10 % con más riesgo recibió una el 24 % de las veces (pronosticado, 24 %); el 10 % con menos, el 8 % |
| ¿El historial de rojas de un equipo ayuda a prever otra? | No: empeora el promedio de la liga |
| ¿El árbitro? | Señal débil: correlación de 0,11 entre temporadas (75 árbitros) |
| ¿Qué pasa cuando expulsan a un local? | Gana el 21 % de las veces; sin diferencia de expulsados, el 45 % |

Los intervalos salen de remuestrear filas sueltas; la evaluación definitiva remuestrea por bloques de fecha. El último dato es una asociación: quien va perdiendo también recibe más rojas.

## Alcance
- Amarillas esperadas por equipo y total, con su distribución (por ejemplo, 5 o más).
- Probabilidad de amarilla de cada titular.
- Rojas: sólo la frecuencia de la liga, rotulada así. No se anuncia un expulsado ni un partido con roja.
- Fuera: árbitro (sin fuente desde 2025/26), copas, cuotas y recomendaciones de apuesta.

## Cálculo
| Pieza | Regla |
|---|---|
| Amarillas del equipo | Poisson: promedio de la liga y la localía × tendencia del equipo × tendencia que provoca el rival, llevadas al promedio cuando hay pocos partidos |
| Titular | Amarillas por minuto, llevadas al promedio de la liga cuando hay pocos minutos |
| Alineación | La anunciada, si está; si no, la última planilla del equipo, rotulada «titulares probables» |
| Dato faltante | Desconocido, nunca cero. Sin historial suficiente se usa el promedio de la liga, con aviso |
| Identidades mezcladas de 11footy | Se excluye a quien figura en dos clubes con menos de 36 horas de diferencia |

## Evaluación
1. Ajuste en 2022/23 y selección en 2023/24. Orden: promedio de la liga, equipo, titulares. Sólo se acepta una pieza si mejora a la anterior.
2. **2024/25 y 2025/26 no se abren.** La confirmación son los partidos de 2026/27 con predicción guardada antes del inicio.
3. Métricas: LogLoss, Brier y calibración, contra el promedio de la liga. Con menos de 100 partidos se dice que son pocos.

## Efecto en el pronóstico del ganador
Las tarjetas esperadas no cambian las probabilidades del campeón. Una roja influye cuando ocurre: el efecto se estima en la predicción en vivo del Sprint 09, con el marcador, el minuto y los expulsados. Requiere importar los eventos de los partidos, porque las planillas no traen el minuto de la tarjeta.

## Entregas
| Entrega | Contenido |
|---|---|
| T1 | Cálculo y evaluación en 2023/24, con informe. Sin pantalla ni base principal |
| T2 | Si T1 mejora al promedio: migración, comando, API y pantalla |
| T3 | Eventos con minuto (resto de B3) y efecto de la expulsión en vivo (Sprint 09) |

## Decisión aprobada
Amarillas por equipo y por titular; rojas sólo como frecuencia de la liga.
