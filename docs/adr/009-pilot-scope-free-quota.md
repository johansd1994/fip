# ADR 009-pilot-scope-free-quota: Competiciones iniciales y uso exclusivamente gratuito

Estado: aceptada por el usuario. Fecha: 2026-12-22.

## Contexto
API-Football Free publica 100 solicitudes/día y 10/min. StatsBomb Open Data no cubre por igual las competiciones elegidas.

## Decisión
1. Competiciones iniciales: Premier League, La Liga, Serie A, Ligue 1, Bundesliga, UEFA Champions League y UEFA Europa League.
2. Sólo plan gratuito: nunca contratar planes, pagar excedentes ni superar la cuota. Al agotar el presupuesto interno (90/día, 8/min) la ingesta se detiene y continúa al restablecerse la cuota. La cuenta se crea sólo en dashboard.api-football.com: RapidAPI puede cobrar excedentes.
3. Carga por etapas: primero calendario y resultados de las siete competiciones; después detalle por partido, comenzando por Premier League.

## Cobertura StatsBomb observada (2026-12-22, rama master; fijar commit en S01)
| Competición | Temporada | Partidos |
|---|---|---|
| Premier League | 2015/16 | 380 |
| La Liga | 2015/16 | 380 |
| Serie A | 2015/16 | 380 |
| Ligue 1 | 2015/16 | 377 |
| Bundesliga | 2015/16 | 34, todos de Bayer Leverkusen |
| Bundesliga | 2023/24 | 34 |
| Champions League | 2015/16, 2017/18, 2018/19 | 1 por temporada |
| Europa League | 1988/89 | 3 |

## Consecuencias
- Grafos de pases a escala de liga: Inglaterra, España, Italia y Francia 2015/16. Bundesliga, Champions League y Europa League no tienen volumen suficiente para entrenarlos.
- Una temporada de las cinco ligas son unos 1.750 partidos. Con cuatro solicitudes por partido serían unas 7.000, cerca de 78 días a 90/día. Buscar en S01 consultas agrupadas y priorizar temporadas.

## Verificación
Pendiente en S01: IDs de proveedor, temporadas accesibles en Free, cobertura por endpoint, términos de uso y comportamiento de la cuenta al agotar la cuota.
