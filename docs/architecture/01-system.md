# Arquitectura de sistema

## Contexto (C4 nivel 1)
```mermaid
flowchart LR
  U[Johan / Analista local] --> FIP[Football Intelligence Platform]
  AF[API-Football REST] -->|Fixture, lesión reportada, evento| FIP
  SB[StatsBomb Open Data] -->|Archivos JSON autorizados| FIP
  FIP -->|Análisis y probabilidades propias| U
```

## Contenedores y flujo (C4 nivel 2)
```mermaid
flowchart TB
  AF[API-Football] --> IN
  SB[StatsBomb commit fijado] --> IN
  subgraph Local[Equipo local]
    subgraph Python[Python - monolito modular; procesos separados]
      IN[Worker único / Ingesta HTTP y batch]
      ETL[ETL + Data Quality]
      AN[Analytics]
      FE[Features point-in-time]
      ML[ML training/inference]
      GR[Graph Intelligence]
      API[FastAPI REST + WebSocket]
    end
    subgraph DB[PostgreSQL]
      B[(bronze)]
      S[(silver)]
      G[(gold)]
      D[(graph)]
      M[(ml)]
      META[(metadata)]
    end
    A[(Artefactos modelos locales)]
    UI[React + Vite · ECharts]
    IN --> B
    IN --> META
    B --> ETL --> S
    S --> AN --> G
    S --> GR --> D
    S --> FE
    D --> FE --> G --> ML
    ML --> M
    ML --> A
    META --> API
    S --> API
    G --> API
    D --> API
    M --> API
    API <-->|HTTP local / WebSocket| UI
  end
```

MLflow se habilita S06 con tracking local y DB/artefactos independientes lógicamente; no se despliega servicio cloud. El registro de promociones de aplicación reside en ml.model_versions; MLflow conserva runs y sus URIs. No se usa FastAPI BackgroundTasks para trabajo duradero ni se aloja scheduler en cada worker HTTP. En S01–S08, worker manual/CLI; S09 scheduler en proceso separado con lock advisory PostgreSQL y tabla persistente de jobs (no broker).

## Hexagonal (C4 nivel 3)
```mermaid
flowchart LR
  HTTP[HTTP routes] --> USE[Casos de uso]
  CLI[CLI jobs] --> USE
  USE --> DOM[Domain]
  USE --> P[Puertos Protocol]
  AD[Adaptadores DB y HTTP] -. implementan .-> P
  AD --> PG[(PostgreSQL)]
  AD --> EXT[Fuentes]
  ROOT[Composition root] --> AD
  ROOT --> USE
```
Interfaces de entrada: API REST, CLI y scheduling. Interfaces de salida: repositories, provider client, clock, quota store, model store. Regla de dependencia: dominio puro; aplicación depende de dominio/puertos; adaptadores dependen hacia dentro. ML/pipelines/analytics/grafos son módulos del mismo monolito, no servicios de red.

## Despliegue local
```mermaid
flowchart LR
  Browser[Browser local] -->|5173 Vite proxy| API[127.0.0.1:8000 FastAPI]
  API -->|127.0.0.1:5432| DB[(Docker postgres)]
  WORKER[uv run worker local] --> DB
  WORKER -->|HTTPS permitido| PROVIDERS[API-Football / StatsBomb]
  TRAIN[CLI training local] --> DB
  TRAIN --> DISK[(models/artifacts)]
```
Sólo PostgreSQL en Compose inicialmente. Backend y frontend nativos (depuración fácil Windows). No Docker app images obligatorias; opcionales tras reproducibilidad, sin cloud. El API no llama al proveedor para cada vista. FastAPI read-only en el scaffold; escrituras administrativas autorizadas en S07. CORS limitado; live SSE/WS local tras S09. Backups fuera del volumen, protegido.

## Secuencia pre-match
```mermaid
sequenceDiagram
  participant W as Worker
  participant P as Provider
  participant D as DB
  participant F as Feature builder
  participant M as Modelo
  participant U as UI
  W->>P: Pull limitado por cobertura y cuota
  P-->>W: Payload y headers
  W->>D: Raw + observed_at/cursor
  W->>D: Silver, DQ y commit
  W->>F: Construir snapshot con cutoff
  F->>D: Consultar versiones available_at <= cutoff
  F->>M: Feature snapshot versionado
  M->>D: Predicción + versión + timestamp
  U->>D: (mediante FastAPI) consultar última válida
```
## Retos
Cuotas/latencia, licencias, resolución de IDs, datos ausentes y correcciones, model drift y diferencia histórica/live. Ver ADR y runbook. No se cambia diseño sin revisar impactos y criterios de aceptación.
