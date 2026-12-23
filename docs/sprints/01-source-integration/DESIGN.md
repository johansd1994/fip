# Sprint 01 — Diseño técnico y visual
Actualizado 2026-12-22 para T01-02 (ver sección final). Especificación inicial; antes de código revisar con estado existente y registrar modificaciones.

## Diseño técnico
Puertos ProviderClient y DatasetManifest; adaptador HTTPX timeout, envelope, paging y quota ledger. Crear migración metadata.ingestion_runs/quota/coverage y bronze.raw_payloads/quarantine mínimas (coordinar S02). Runner CLI "ingest discover" propuesto, dry-run default, cuenta real opt-in. StatsBomb reader por commit hash.
Flujo: cliente → reserva cuota → GET → parse → raw autorizado + manifest → coverage.
## Diseño UX / criterio visual
Data Center wireframe: coverage por liga/capability, plan y restante, estado de última ingesta. En este sprint entregar CLI/report; UI final S08.
## Integración
- Revisar [arquitectura](../../architecture/01-system.md), [módulos](../../architecture/03-modules.md), [modelo data](../../data/02-data-model.md), [contrato API](../../api/01-contract.md), [UX/UI](../../design/01-ux-ui.md) y ADR relevantes.
- Fuente/versión/cutoff explícitos, errores visibles, no datos inventados. Cambios de esquema con migración, cambios de features con versión y cambios de contrato con pruebas.
- Diseño visual base: [prototipo](../../design/prototype.html). Cuando aplique UI, actualizar pantallas y capturas; si sprint no tiene UI, entregar esquema CLI/reporte y no fingir dashboard listo.

## Riesgos
Plan gratuito puede no cubrir seasons; no ampliar por cuenta propia.
## Validación del diseño
Registrar cambios respecto a esta propuesta, diagramas/decisiones y ejemplos de contratos antes de implementar. Revisar dependencias de S00, pruebas y cobertura.

## Control de cuota implementado (T01-02)
Decisión en [ADR 010](../../adr/010-rolling-quota-window.md); condiciones en [términos](../../data/05-provider-terms.md).

```mermaid
sequenceDiagram
  participant C as ApiFootballClient
  participant L as PostgresQuotaLedger
  participant P as API-Football
  C->>L: reserve(endpoint)
  Note over L: lock por cuenta, reglas y commit
  alt sin cuota
    L-->>C: QuotaExceeded(reason, retry_at)
  else reservado
    C->>P: GET
    P-->>C: respuesta, error o timeout
    C->>L: complete(resultado, saldo, bloqueo)
  end
```

- Reglas puras en `src/domain/quota.py`; puerto `QuotaLedgerPort`; adaptadores en `src/adapters/db/quota_ledger.py` y `src/adapters/providers/api_football.py`.
- Reintenta sólo timeout, transporte y 5xx, y cada reintento reserva de nuevo. 401, 403, 429 y otros 4xx no se reintentan.
- Endpoints en allowlist; host fijo por HTTPS; sin redirecciones; clave ausente de errores.
- La migración 0002 sólo crea `metadata.quota_ledger`. Runs, coverage y bronze corresponden a tareas posteriores.

## Lector StatsBomb implementado (T01-03)
- `src/adapters/providers/statsbomb.py`; commit de 40 caracteres hexadecimales, nunca una rama.
- Archivos sin modificar en `data/external/statsbomb/<commit>/`, ignorados por Git, con `manifest.json` (SHA-256, tamaño, fecha y URL).
- Si el archivo existe y coincide se lee sin red. Si fue alterado o no figura en el manifest, falla sin sobrescribir.
- Campos opcionales ausentes son `None`. Un pase sin `outcome` se considera completado, según la convención de StatsBomb.
- Uso en un solo proceso.

## Comando de ingesta implementado (T01-04, primera parte)
```bash
uv run python -m src.pipelines.ingestion.cli seasons              # simulación, no gasta cuota
uv run python -m src.pipelines.ingestion.cli seasons --execute    # requiere API_FOOTBALL_ENABLED=true
uv run python -m src.pipelines.ingestion.cli import-local --dir data/raw/api_football
```

- Alcance leído de `configs/policies.yaml`; sólo se piden temporadas que no estén guardadas.
- Espera por límite de minuto; se detiene ante límite diario o 429 y continúa en la ejecución siguiente.
- Valida página única, número de filas, liga, temporada e IDs únicos antes de guardar. Cada temporada se confirma por separado.
- Una temporada rechazada por plan o contrato se informa y no frena a las demás; tres rechazos seguidos detienen la ejecución para no gastar cuota. Autenticación, red y base de datos la detienen de inmediato.
- El contenido que PostgreSQL no puede guardar (números infinitos, NUL, sustitutos sueltos, más de 100 niveles) se trata como inválido.
- Contenido idéntico no se duplica; contenido distinto se agrega como fila nueva.
- Códigos de salida: 0 completo, 1 fallo, 2 configuración, 3 detenido por cuota.
- Alias de cuenta único: `default`.
- `pyyaml` pasa a dependencia explícita; ya estaba bloqueada como transitiva.
