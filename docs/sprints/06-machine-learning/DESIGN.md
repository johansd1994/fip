# Sprint 06 — Diseño técnico
Estado: aprobado por el usuario el 2026-12-23. La apertura de 2024/25 exige una autorización aparte.

## Pregunta
¿Un modelo de boosting mejora a M1 Elo (LogLoss 0,9829 en 1.752 partidos de 2023/24)? «No» es un resultado válido: S05 mostró que tres modelos más complejos no lo superaron.

## Candidatos
| Modelo | Entrada | Observación |
|---|---|---|
| M5 XGBoost | Las 15 features con cobertura suficiente, como M4 | Árboles poco profundos |
| M6 LightGBM | Las mismas | Árboles poco profundos |

Los faltantes se pasan como faltantes: no se imputan ni se convierten en cero. CatBoost y Random Forest quedan fuera.

**Ablación, sólo informativa:** los mismos hiperparámetros con tres conjuntos: sólo Elo, 15 features y las 23. Muestra qué aporta cada grupo y no decide.

## Protocolo, fijado antes de ver resultados
- Mismos bloques, partidos, cortes y métricas de S05. Los hiperparámetros se eligen sólo con enero a junio de 2023.
- Grilla de ambos: 100, 200 o 400 árboles; tasa 0,03; profundidad 2 o 3 (3 o 7 hojas en LightGBM); mínimo por hoja 20 o 60. Son 12 combinaciones por modelo. Semilla 42 y un hilo por ajuste. Sin parada temprana, que exigiría otra partición.
- Si la elección queda en un borde de la grilla, se informa; la grilla no se amplía.
- Comparación oficial sin calibrar; la calibrada por temperatura es secundaria.
- **Regla de promoción:** se compara en orden M1 → M5 → M6. Un candidato reemplaza al elegido sólo si su LogLoss es menor y el IC del 95 % de la diferencia pareada excluye el cero. Si ninguno lo logra, M1 es el campeón.

## Evaluación final con 2024/25
La temporada sigue sellada durante todo el desarrollo. El comando `final` se construye y se prueba con datos sintéticos, y exige una autorización explícita del usuario para usarse con datos reales.

- Se abre **una vez**, con código, hiperparámetros y campeón ya congelados y subidos.
- Usa bloques mensuales, reajustando con lo conocido a cada corte, e informa todos los modelos.
- Sirve para medir, no para elegir: si otro modelo resulta mejor allí, se informa sin cambiar el campeón. Si el campeón no mejora a M0 con un IC que excluya el cero, se retira y M0 ocupa su lugar.
- Antes de abrir hay que ampliar las features y los controles de temporada a 2024/25; esa apertura queda registrada.
- **Consecuencia:** después no queda una temporada limpia. S11 y S12 sólo podrían comparar en forma exploratoria. Hoy el costo es bajo, porque las temporadas completas de StatsBomb no coinciden con 2022/23 a 2024/25.
- La exposición previa documentada en S03 (medias de goles y proporciones de 2024/25) se declara en el reporte.

## Registro de modelos
Migración 0010, esquema `ml`:

| Tabla | Contenido |
|---|---|
| `ml.model_versions` | Familia, objetivo, fase, estado (candidate, champion, retired), hashes de dataset, esquema y artefacto, commit y run de MLflow |
| `ml.model_metrics` | Métrica por versión, split y segmento, con n e intervalo |
| `ml.model_promotions` | Historial append-only: quién reemplaza a quién, fecha y motivo |

- Un índice único parcial permite un solo campeón por objetivo y fase.
- Promover y volver atrás son manuales y transaccionales. Antes de promover se verifican hashes, esquema de features y que el modelo cargado reproduzca sus predicciones.
- `predict` usa el campeón. Si el artefacto falta o no coincide, usa M0 con aviso visible.
- `ml.predictions` se aplaza a S07, su primer consumidor.

## MLflow
- Registra parámetros, métricas y artefactos de cada corrida en una base SQLite local bajo `artifacts/mlflow`, ignorada por Git. El campeón lo decide PostgreSQL, no MLflow.
- MLflow envía estadísticas de uso por defecto desde la 3.2. El código las desactiva antes de importarlo (`MLFLOW_DISABLE_TELEMETRY` y `DO_NOT_TRACK`) y una prueba lo comprueba.
- Los modelos se guardan en JSON (XGBoost) y texto (LightGBM), nunca en pickle.
- La interfaz de MLflow es opcional y sólo escucha en `127.0.0.1`.

## Dependencias
Grupo `ml` ya declarado, sin servicios de pago. Prueba con datos sintéticos (3.500 filas, 23 columnas, 200 árboles) en un entorno aparte con Python 3.12:

| Librería | Resultado |
|---|---|
| XGBoost 3.5.0 | 2,7 s por ajuste, repetible, mismo resultado al recargar |
| LightGBM 4.7.0 | 1,0 s por ajuste, repetible, mismo resultado al recargar |
| MLflow 3.19.0 | Funciona con SQLite; el primer uso tardó 21 s |

`mlflow` se importa sólo al registrar, para no demorar los demás comandos.

## Fuera de alcance
Interfaz Model Lab (S08), API (S07), modelos en vivo (S09) y llamadas al proveedor. El plan Free no incluye la temporada actual, así que todavía no se predicen partidos futuros.

También se corrige el pendiente de S05: el aviso de versión de `predict` comparará el código de los modelos, no cualquier commit.

## Entregas
1. Boosting, ablación y comparación con datos reales de 2023/24.
2. MLflow, migración 0010, registro, promoción y vuelta atrás.
3. Comando `final` probado con datos sintéticos. **Pausa: autorización para abrir 2024/25.**
4. Evaluación final, reporte y fichas.

## Riesgos
- Unos 1.800 partidos de entrenamiento son pocos para boosting: puede sobreajustar. Por eso los árboles son chicos y la grilla corta.
- 2023/24 ya se usó para elegir M1; seguir comparando allí favorece un poco al ganador. 2024/25 da la medida limpia.

## Precisiones de implementación (entrega 1)
- **Árboles:** 100, 200 o 400 son rondas de boosting; en tres clases cada ronda crea tres árboles. LightGBM fija a la vez `max_depth` (2 o 3) y `num_leaves` (3 o 7). El resto son valores por defecto de cada librería.
- **Mínimo por hoja en XGBoost:** `min_child_weight` es una suma de hessianos, no de filas. Se usa `filas × media de 2p(1−p)` con las proporciones de las clases de train, que equivale a 20 o 60 filas al inicio del boosting y se aleja a medida que las probabilidades se afinan. No es lo mismo que el `min_data_in_leaf` de LightGBM.
- **Faltantes en LightGBM:** si una feature no faltó nunca en train, el árbol no tiene rama para el faltante y la librería lo leería como 0. Cuando los árboles usan esa feature y falta en un partido, se predice con M0 y se marca `fallback_m0`.
- **Probabilidades de XGBoost:** se calculan en doble precisión desde los márgenes, porque las de la librería no suman 1 con tolerancia 1e-9.
- **Ablación:** «sólo Elo» usa la `elo_diff` guardada en las features, no el K ni la ventaja local elegidos para M1; «15 features» es el candidato mismo.
- **Procesos:** los ajustes de boosting corren en hasta 8 procesos de un hilo; los resultados se asignan en el orden pedido. M0 y M1 se ajustan en el proceso principal.
- **Archivos:** `reports/generated/boosting` y `artifacts/boosting`. Los tiempos van en `runtime.md`, fuera del contenido con hash.
- **Aviso de `predict`:** el manifest guarda el hash de `src/ml/**`, `src/domain/features.py` y `src/pipelines/models/data.py`, que son el código que convierte datos y parámetros guardados en una predicción.

## Precisiones de implementación (entrega 2)
- **Versión:** `version_id` es `<modelo>-<12 primeros caracteres del hash de contenido de la evaluación>`, texto legible en vez del UUID previsto en el modelo lógico. Cada versión copia a `artifacts/registry/<version_id>/` sus parámetros, los de M0, una muestra de predicciones y un manifest propio. La ruta guardada es relativa a `artifacts/registry`.
- **Modelos registrados:** los que comparó la regla de decisión más M0; nunca la ablación. Como `evaluate` y `evaluate-boosting` comparan M1, registrar ambas deja dos versiones de M0 y de M1, una por evaluación.
- **Métricas:** el manifest de las dos evaluaciones incluye la lista `metrics` (cambia su hash de contenido, no el reporte, los parámetros ni las predicciones). Las evaluaciones anteriores no se pueden registrar: hay que repetirlas.
- **Verificación al promover y volver atrás:** hashes del manifest y de todos los archivos, hashes actuales de esquema y dataset, y reproducción bit a bit del primer, medio y último partido de cada bloque, del modelo y de M0.
- **Vuelta atrás:** el historial funciona como una pila. Cada `rollback` retrocede un campeón más; dos seguidos no se deshacen entre sí. Si no queda un campeón anterior, se informa. Si cambiaron los datos, un campeón anterior ya no sirve: hay que promover otra versión de la evaluación actual.
- **Historial:** un trigger impide `UPDATE`, `DELETE` y `TRUNCATE` en `ml.model_promotions`. El downgrade de 0010 se niega a borrar un historial con filas.
- **`predict`:** usa el campeón salvo que se pase `--model`, `--out` o `--artifacts`. Si cambiaron los datos o el esquema, se niega (como con una carpeta de evaluación); el reemplazo por M0 es sólo para un artefacto faltante o alterado. Con el manifest intacto usa el M0 guardado; si no, lo reajusta con los hiperparámetros registrados.
- **MLflow:** `models track` no lee la base. Descarta toda variable `MLFLOW_*` del entorno antes de importar y usa sólo `artifacts/mlflow`. `runs.json`, en esa carpeta, permite que `register` enlace la corrida sin importar `mlflow`; registrar de nuevo después de `track` completa el enlace que faltaba. Registrar de nuevo sólo reescribe los artefactos faltantes o alterados.

## Precisiones de implementación (entrega 3)
- **Apertura acotada:** `COHORT` sigue declarando 2024/25 como sellada. Las funciones que leen, construyen y ensamblan features aceptan un valor `Opening`; sin él sólo admiten las temporadas abiertas. El único lugar que lo crea es `src/pipelines/models/final.py`. Una temporada no declarada sigue cerrada.
- **En memoria:** una lectura `REPEATABLE READ` calcula las temporadas abiertas y 2024/25 sin escribir en `gold`. Si los partidos abiertos cambian al incluir 2024/25, la corrida se detiene sin publicar.
- **Ensayo:** además de `check_version`, reajusta los bloques de ajuste y comparación con los hiperparámetros registrados y exige parámetros y temperaturas idénticos a los guardados. Así un fallo de reproducción aparece antes de abrir.
- **Versiones:** M0 a M4 salen de la evaluación del campeón (un campeón M5 o M6 no permite la corrida); M5 y M6, de una misma evaluación con igual dataset y esquema. Ambas deben haber usado el mismo M0.
- **Configuración congelada:** hash del campeón, versiones y hashes de artefactos, hiperparámetros, features, dataset abierto, esquema, `src/**/*.py` y versiones de librerías. El commit se guarda en la apertura pero no entra: un commit de documentación no cambia la configuración.
- **Registro:** `ml.season_openings` y `ml.season_opening_results` (migración 0011) sólo admiten inserciones. La apertura se confirma antes de leer; el resultado es otra fila. Un resultado distinto para la misma configuración es un error: no se publica y esa apertura queda sin terminar. Si la causa es una corrección legítima de los datos, `--repeat-reason` permite medir de nuevo y queda en el reporte. Los archivos se escriben completos en carpetas `.partial-<apertura>` antes de registrar el resultado; si falla la copia final, siguen ahí.
- **Aperturas en el reporte:** para que repetir una configuración dé el mismo contenido, `report.md` lista las configuraciones distintas y las repeticiones justificadas hasta la propia, con sus motivos. Todas las filas, repeticiones incluidas, van en `openings.md`, fuera del contenido con hash.
- **Métricas de test:** se guardan sólo si la versión no tiene filas `test`; si las tiene y difieren, se conservan y el comando lo dice.
- **Retiro:** el comando impreso usa `--against-rule`, porque la regla de su evaluación no eligió M0.
- **Avisos de `predict`:** esta entrega cambia `src/ml`, así que `predict` avisará que el código de los modelos cambió desde la evaluación. Las predicciones se siguen reproduciendo.
