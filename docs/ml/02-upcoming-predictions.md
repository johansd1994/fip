# Predicción de próximos partidos

Estado: aprobado por el usuario el 2026-12-29, con sus tres decisiones. El commit y la base principal se autorizan por separado.

## Objetivo
Mostrar, antes de cada partido de las cinco ligas, quién es favorito, los goles esperados y los marcadores más probables. Guardar cada predicción antes del inicio para medir después cuánto acierta.

## Punto de partida
| Hecho | Consecuencia |
|---|---|
| `ml.predictions` sólo admite predicciones de una evaluación cerrada, y termina en 2024/25 | Tabla nueva |
| M1, el campeón, no estima goles. M3 sí | La pantalla combina los dos y lo dice |
| En 2024/25 rindieron casi igual: LogLoss 0,988 (M1) y 0,990 (M3); sin modelo, 1,079 | Ninguno acierta siempre: el favorito gana cerca de la mitad de las veces |
| Con los hiperparámetros congelados se reproducen las 609 predicciones guardadas de abril de 2025 | Se reutiliza el cálculo existente |
| Las copas no tienen modelo | Se muestran sin predicción |

## Cálculo
- **Mismas versiones registradas**, sin elegir nada de nuevo: cambian los resultados con que se ajusta la fuerza de los equipos, no los hiperparámetros ni el método.
- Se ajusta con todos los resultados guardados desde 2022/23 y anteriores al cálculo.
- 2025/26 se usa para ajustar, nunca para medir. Su apertura única sigue pendiente.
- Se predicen los partidos de los próximos 7 días que todavía no empezaron.
- Comando manual: `python -m src.pipelines.models.cli upcoming [--write]`. Sin `--write` sólo muestra el resultado. La API no calcula.

## Datos
Migración 0016: `ml.upcoming_predictions`, sólo se agrega.

| Contenido | Regla |
|---|---|
| Partido, versión, probabilidades, goles esperados y matriz | Mismas comprobaciones que `ml.predictions` |
| Hora del cálculo | La pone la base y debe ser anterior al inicio: no se puede predecir un partido empezado |
| Último resultado usado, por liga, y hash de los datos de entrada | Permite repetir el cálculo |
| Avisos | Datos atrasados o equipo con menos de 20 partidos guardados |

Recalcular agrega otra fila. **La que cuenta para medir es la última anterior al inicio.** Si el partido se aplaza, se vuelve a predecir.

## Medición
Al llegar los resultados se comparan con esa última predicción: LogLoss y Brier contra las frecuencias de la liga, y aciertos del favorito, siempre con la cantidad de partidos. Con menos de 100 se muestra «todavía son pocos para concluir». Mide; no cambia el campeón.

## Pantalla
Página **Predicciones**, por día y con filtro de liga.

| Zona | Contenido |
|---|---|
| Partido | Hora de Bogotá, equipos, probabilidad de local, empate y visitante, goles esperados y tres marcadores más probables |
| Aviso | «Sin favorito claro» si las dos opciones más altas difieren menos de 10 puntos; «Los modelos no coinciden» si M1 y M3 favorecen a equipos distintos |
| Procedencia | De qué modelo sale cada número, hora del cálculo y último resultado usado |
| Cómo va | Aciertos y comparación con las frecuencias |

- La página de cada partido muestra la misma predicción.
- Estados: sin partidos, sin calcular, atrasada, partido ya empezado y competición sin modelo.
- Sin cuotas ni recomendaciones de apuesta.

## API
`GET /predictions/upcoming?league=` y `GET /predictions/performance`, de sólo lectura.

## Pruebas
Partido ya empezado, aplazado o recalculado; ningún resultado posterior al cálculo; reproducción de abril de 2025; probabilidades que suman 1; equipo nuevo; datos atrasados. Ensayo en una copia antes de la base principal.

## Entregas
| Entrega | Contenido |
|---|---|
| 1 | Migración 0016, cálculo, comando y API |
| 2 | Página Predicciones, página del partido y medición en pantalla |

## Estado de la entrega 2
Implementada el 2026-12-29: página `/predictions` («Predicciones» en el menú) y la misma predicción en `/fixtures/:id`. Sin cambios de backend ni dependencias.

| Tema | Decisión | Motivo |
|---|---|---|
| Lista | Se leen todas las páginas de la semana | Ningún día queda cortado |
| Partido empezado | La lista se vuelve a pedir cada minuto, al volver a la pestaña y al abrir; lo que ya empezó se rotula mientras tanto | No debe parecer pendiente |
| Filtro | `?league=` en la dirección; no cambia «Cómo va» | La medición no se filtra por liga |
| Página del partido | Sólo cuando la API añade `upcoming`; sin matriz de marcadores | Los partidos evaluados no cambian |

## Límites
No usa lesiones, alineaciones ni noticias. Depende de actualizar los resultados con `refresh` e `import-results` antes de calcular.

## Decisiones aprobadas
1. **Ganador según M1 y goles según M3**, con aviso si no coinciden. La alternativa es usar M3 para todo: más coherente, pero reemplaza al campeón sin una comparación nueva.
2. **Actualización manual** con un comando, sin tareas programadas.
3. **Próximos 7 días.**
