# GitHub Function Name Miner

Sistema dockerizado para minar repositorios de GitHub, extraer nombres de funciones/metodos en Python y Java, tokenizarlos y visualizar en tiempo real las palabras mas frecuentes.

## Arquitectura

```text
[ Miner ] ---> [ Redis Stream ] ---> [ Visualizer (Streamlit) ]
    \
     ---> [ PostgreSQL ]
```

```mermaid
flowchart LR
    A[Miner] --> B[Redis Stream word_occurrences]
    A --> C[PostgreSQL github_miner]
    B --> D[Visualizer Streamlit]
    C --> D
```

### Componentes

- Miner:
  - Productor continuo.
  - Consulta API de GitHub ordenada por estrellas y paginada.
  - Descarga repositorios y extrae funciones:
    - Python con AST.
    - Java con javalang (AST).
  - Tokeniza nombres (snake_case, camelCase, PascalCase).
  - Publica en Redis Stream.
  - Persiste historico en PostgreSQL.
  - Incluye cache de repos procesados en Redis y metrica de repos/minuto.

- Redis:
  - Canal de comunicacion en tiempo real via Streams.

- PostgreSQL:
  - Persistencia historica para analitica.

- Visualizer (Streamlit):
  - Consumidor de Redis para modo tiempo real.
  - Consulta PostgreSQL para modo historico.
  - Modo "Base de datos" para inspeccionar tablas, conteos y muestras de filas.
  - Dashboard con Top-N, barras y evolucion temporal opcional.

## Estructura del proyecto

```text
/project
  /miner
  /visualizer
  /shared
  /db
  docker-compose.yml
  README.md
```

## Modelo de datos (PostgreSQL)

Tablas:

- repositories
  - id (PK)
  - github_id (UNIQUE)
  - name
  - language
  - stars
  - created_at

- words
  - id (PK)
  - word (UNIQUE)

- occurrences
  - id (PK)
  - word_id (FK -> words.id)
  - repository_id (FK -> repositories.id)
  - count
  - extracted_at

- raw_functions (opcional implementada)
  - id (PK)
  - repository_id (FK -> repositories.id)
  - function_name
  - language
  - extracted_at

Indices:

- occurrences(word_id)
- occurrences(repository_id)
- occurrences(count DESC)
- occurrences(extracted_at DESC)
- words(word)
- raw_functions(repository_id, language)

## Ejecucion

### Requisitos

- Docker
- Docker Compose

### 1) Configurar variables (opcional)

```bash
cp .env.example .env
```

Si quieres ampliar cuota de GitHub API, agrega token personal en .env:

```env
GITHUB_TOKEN=tu_token
```

### 2) Levantar todo

```bash
docker-compose up --build
```

### 3) Abrir dashboard

- Streamlit: http://localhost:8501

## Decisiones de diseno

- Redis:
  - Ideal para flujo de eventos en tiempo real.
  - Streams permiten consumo incremental y desacoplado entre productor y consumidor.

- PostgreSQL:
  - Persistencia robusta y consultas analiticas SQL eficientes.
  - Integridad referencial y soporte de indices para ranking historico.

- Streamlit:
  - Permite construir dashboard rapido y mantenible en Python.
  - Adecuado para visualizacion de rankings y evolucion temporal.

## Supuestos

- Se minan repositorios publicos de GitHub.
- La extraccion Java por regex cubre la mayoria de firmas comunes, aunque no reemplaza un parser completo.
- El miner evita reprocesar repositorios usando cache en Redis.
- Se prioriza robustez local y simplicidad operativa sobre escalamiento distribuido.

## Calidad y robustez implementadas

- Separacion por modulos (config, cliente GitHub, extractor, persistencia, publicacion).
- Logs estructurados por componente.
- Reintentos HTTP y manejo de rate limit en GitHub.
- Persistencia transaccional en PostgreSQL con rollback ante errores.
- Filtro de archivos por extension y tamano maximo configurable.
- Stopwords configurables via variable de entorno.
- Metrica de repositorios procesados por minuto.

## Posibles mejoras

- Consumer groups en Redis Stream para multiples visualizadores.
- Scheduler adaptativo segun rate limit restante.
- Parser Java con arbol sintactico (por ejemplo, tree-sitter) para mayor precision.
- Filtros por lenguaje/repositorio/ventana temporal en dashboard.
- Alertas y observabilidad (Prometheus + Grafana).
- Pruebas unitarias/integracion y pipeline CI/CD.
