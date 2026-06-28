# Inventra System Architecture

## Overview

Inventra is an AI-powered multi-agent inventory and financial management system that enables natural-language interaction with business data. It uses a **LangGraph orchestration layer** to classify user intent, route queries to specialized report and decision agents, and generate context-grounded responses via **Google Gemini**.

The system provides two interfaces:
- **Streamlit Web UI** — interactive dashboard with tabs for inventory, sales, financials, tickets, and forecasts
- **Claude Desktop (MCP)** — exposes tools via the Model Context Protocol for conversational AI workflows

Data is stored in a **pre-seeded SQLite database** with inventory, sales, financial, vendor, and ticket records.

---

## Key Features

### Auto Ticket Generation on Low-Stock Detection

When an `inventory_status` query detects low-stock items and condition:

1. **Detection** — `gather_data()` checks `low_stock_items` from inventory result
2. **Auto-Ticket Creation** — `auto_generate_tickets()` creates tickets with:
   - Priority based on stock level (`high` if < 50% of threshold, else `medium`)
   - Recommended reorder quantity based on threshold analysis
   - Vendor assignment from inventory data
3. **User Feedback** — Response includes ticket count and IDs:
   ```
   AUTO-TICKETS CREATED: 3 ticket(s) generated for low-stock items.
   Ticket IDs: #45, #46, #47
   ```

### Weather-Adjusted Budget Impact

Financial reports include weather-based predictions:

| Weather Condition | Demand Impact |
|------------------|---------------|
| Temperature > 35°C | +12% demand |
| Temperature > 30°C | +6% demand |
| Temperature < 15°C | -8% demand |
| Heavy rainfall (> 50mm) | -5% demand |
| Storm/Cyclone | -15% demand |
| Clear/Sunny | +3% demand |

Budget response includes:
- Expected change percentage
- Adjusted sales estimate
- Budget impact in currency (₹)

### Structured Output Export

Export query results for external integration:

- **JSON Export** — Structured data with intent, query, response, timestamp
- **CSV Export** — Tabular data for inventory and ticket queries
- **MCP Tool** — `export_data(query, format)` exposes export to Claude Desktop

---

## System Diagram

```mermaid
graph TB
    subgraph UI["User Interfaces"]
        WEB["Streamlit Web UI<br>ui/streamlit_app.py<br>Dashboard with tabs"]
        CLI["CLI Mode<br>main.py cli<br>Interactive terminal"]
        MCP["Claude Desktop<br>mcp_server.py<br>MCP Tools"]
    end

    subgraph CORE["Core Orchestration Layer"]
        COORD["Coordinator<br>agents/coordinator.py<br>LangGraph Workflow"]
        REPORT["Report Agent<br>agents/report_agent.py<br>Data Retrieval"]
        DECISION["Decision Agent<br>agents/decision_agent.py<br>LLM-powered Analysis"]
    end

    subgraph SVC["Service Layer"]
        PIPELINE["Data Pipeline<br>services/data_pipeline.py<br>Aggregation and Metrics"]
        TICKET["Ticket Manager<br>services/ticket_manager.py<br>CRUD Operations"]
        FORECAST["Forecast Updater<br>services/forecast_updater.py<br>Accuracy Tracking"]
    end

    subgraph DATA["Data and Tools Layer"]
        DB["Database<br>database/inventra.db<br>SQLite"]
        DB_MGR["DB Manager<br>database/db_manager.py<br>Query and Connection"]
        DB_QRY["DB Queries<br>database/db_queries.py<br>Shared Queries"]
        MEM["Memory Manager<br>database/memory_manager.py<br>Conversation History"]
        VECTOR["Vector Store<br>services/vector_store.py<br>Pinecone Semantic Search"]
        FIN["Finance Tools<br>tools/finance.py<br>Calculations"]
        WTH["Weather Tools<br>tools/weather.py<br>OpenWeather API"]
    end

    subgraph EXT["External Services"]
        GEMINI["Google Gemini<br>LLM"]
        OWM["OpenWeatherMap<br>Weather Data"]
        PINECONE["Pinecone<br>Vector Database"]
    end

    WEB --> COORD
    CLI --> COORD
    MCP --> COORD

    COORD --> REPORT
    COORD --> DECISION
    COORD --> MEM

    REPORT --> DB_MGR
    REPORT --> DB_QRY
    REPORT --> FIN
    REPORT --> PIPELINE

    DECISION --> REPORT
    DECISION --> PIPELINE
    DECISION --> WTH
    DECISION --> GEMINI

    PIPELINE --> DB_MGR
    TICKET --> DB_MGR
    FORECAST --> DB_MGR

    DB_MGR --> DB
    DB_QRY --> DB
    MEM --> DB

    COORD --> VECTOR
    VECTOR --> PINECONE

    WTH --> OWM
```

---

## Data Flow

```mermaid
sequenceDiagram
    participant User
    participant UI as Streamlit/CLI/MCP
    participant Coord as Coordinator
    participant LLM as Gemini
    participant Report as Report Agent
    participant Decision as Decision Agent
    participant DB as SQLite Database

    User->>UI: Enter natural language query
    UI->>Coord: process_query(query, session_id)
    Coord->>LLM: Classify intent + extract parameters
    LLM-->>Coord: JSON intent, region, category, sku

    alt Data Intent (inventory, sales, financial, tickets)
        Coord->>Report: gather_data(intent, region, sku)
        Report->>DB: Execute SQL queries
        DB-->>Report: Result rows
        Report-->>Coord: Structured data dict
    end

    alt Decision Intent (reorder, sales_opportunity, vendor_selection)
        Coord->>Decision: make_decision(intent, region, category, sku)
        Decision->>LLM: Analyze with context
        LLM-->>Decision: Analysis result
        Decision-->>Coord: Decision result dict
    end

    Coord->>Coord: Format response based on intent
    Coord->>DB: Save conversation to memory
    Coord-->>UI: Final formatted response
    UI-->>User: Display answer
```

---

## LangGraph Workflow

Inventra uses a four-node LangGraph state machine for query orchestration:

```mermaid
flowchart TD
    START([User Query]) --> CLASSIFY[classify]
    CLASSIFY -->|intent + params| ROUTE1{route_after_classify}
    ROUTE1 -->|data/decision intents| GATHER[gather]
    ROUTE1 -->|general| RESPOND[respond]
    GATHER --> ROUTE2{route_after_gather}
    ROUTE2 -->|decision intents| DECIDE[decide]
    ROUTE2 -->|data intents| RESPOND
    DECIDE --> RESPOND
    RESPOND --> END([Final Response])
```

### Node Descriptions

| Node | Function | Description |
|------|----------|-------------|
| `classify` | `classify_intent()` | Uses Gemini to parse user query into structured intent (inventory_status, sales_analysis, financial_report, reorder_recommendation, sales_opportunity, vendor_selection, ticket_status, general) plus extracted parameters (region, category, sku) |
| `gather` | `gather_data()` | Retrieves data from SQLite via Report Agent based on intent |
| `decide` | `make_decision()` | Invokes LLM-powered analysis via Decision Agent for decision intents |
| `respond` | `format_response()` | Formats data/decision output into human-readable response |

### Routing Logic

- **After classify:** If intent requires data or decision → `gather`. If general → `respond` directly.
- **After gather:** If intent requires LLM analysis → `decide`. Otherwise → `respond`.

---

## Component Descriptions

### Entry Points

| Component | File | Responsibility |
|-----------|------|----------------|
| Main Entry | `main.py` | CLI argument parsing, launches web/cli/stats/setup modes |
| Web UI | `ui/streamlit_app.py` | Multi-tab dashboard: Chat, Inventory, Sales, Financials, Tickets, Forecasts |
| MCP Server | `mcp_server.py` | Exposes 14 tools to Claude Desktop via MCP protocol including export and ticketing |

### Agent Layer

| Component | File | Responsibility |
|-----------|------|----------------|
| Coordinator | `agents/coordinator.py` | LangGraph workflow orchestration, intent classification, response formatting, auto-ticket generation, weather-adjusted budget, |
| Report Agent | `agents/report_agent.py` | Pure data retrieval functions: inventory, sales, financials, vendors |
| Decision Agent | `agents/decision_agent.py` | LLM-powered analysis: reorder needs, sales opportunities, vendor selection |

### Service Layer

| Component | File | Responsibility |
|-----------|------|----------------|
| Data Pipeline | `services/data_pipeline.py` | Sales aggregation, regional performance, top products, vendor performance |
| Ticket Manager | `services/ticket_manager.py` | CRUD for reorder tickets, ticket statistics, auto-generate tickets from low-stock analysis |
| Forecast Updater | `services/forecast_updater.py` | Updates forecasts with actual data, calculates accuracy |

### Data Layer

| Component | File | Responsibility |
|-----------|------|----------------|
| DB Manager | `database/db_manager.py` | Connection management, query execution, DataFrame conversion |
| DB Queries | `database/db_queries.py` | Shared parameterized queries (e.g., inventory by region) |
| Memory Manager | `database/memory_manager.py` | Conversation history CRUD, forecast recording, accuracy stats |
| Vector Store | `services/vector_store.py` | Pinecone embeddings (llama-text-embed-v2 via /embed API) + BM25 keyword search with RRF hybrid ranking |
| Seed DB | `database/seed_db.py` | Seeds SQLite database from CSV source files |

### Tools

| Component | File | Responsibility |
|-----------|------|----------------|
| Finance Tools | `tools/finance.py` | Financial summaries, profit margin, revenue by region, transactions by SKU, weather-adjusted budget impact |
| Weather Tools | `tools/weather.py` | OpenWeatherMap integration, region-based forecasts, fallback data |

### Configuration

| Component | File | Responsibility |
|-----------|------|----------------|
| Settings | `config/settings.py` | Pydantic-validated environment config (API keys, DB path, cache TTL) |
| Logger | `config/logger.py` | Centralized logging configuration |

---

## MCP-Enabled Cross-System Sync

Inventra uses the Model Context Protocol (MCP) to enable cross-system interoperability. When tickets are created (either manually or auto-generated), they can be routed to external task tracking systems:

### How It Works

1. **Ticket Created** — `create_ticket()` generates a ticket in SQLite
2. **MCP Webhook Forward** — Ticket data is POSTed to a configurable webhook URL
3. **External System** — Jira, Notion, Slack, or any webhook-compatible system receives the ticket

### Configuration

Add webhook URL to `.env`:
```env
WEBHOOK_URL=https://your-domain.com/webhook/tickets
```

### Supported Integrations

| System | Integration Method |
|--------|-------------------|
| **Jira** | REST API via webhook |
| **Notion** | Database insert via API |
| **Slack** | Channel message via incoming webhook |
| **Custom** | Any HTTP webhook endpoint |

### Ticket Payload

```json
{
  "ticket_id": 45,
  "sku": "SKU-1",
  "reason": "Low stock: 5 units below threshold 10",
  "recommended_qty": 25,
  "priority": "high",
  "status": "pending",
  "created_at": "2025-11-19T10:30:00"
}
```

---

## Database Schema

Inventra uses a SQLite database (`database/inventra.db`) with the following tables:

| Table | Description |
|-------|-------------|
| `inventory` | Product stock levels with reorder thresholds, vendor links, and regional data |
| `sales` | Transaction records with date, SKU, qty, revenue, weather condition, and region |
| `finance` | Financial transactions (sales/purchases) with amount, type, region, and SKU |
| `vendors` | Supplier profiles with quality scores, reliability ratings, and lead times |
| `tickets` | Reorder tickets with priority, status, recommended quantity, and reason |
| `conversations` | Conversation history with session tracking and intent metadata |
| `forecasts` | Forecast records with predicted vs actual demand and accuracy scores |

---

## RAG (Retrieval-Augmented Generation)

Inventra uses Pinecone as a vector database for semantic search on unstructured data:

### How It Works

1. **Indexing** — Vendor profiles, climate advisories, and product descriptions are embedded using Pinecone's llama-text-embed-v2 and stored in Pinecone
2. **Retrieval** — General queries are embedded and matched against stored vectors
3. **Augmentation** — Retrieved context is injected into LLM responses

### Architecture

```
User Query
    |
    v
Embed Query (Pinecone llama-text-embed-v2)
    |
    v
Pinecone Vector Search (cosine similarity)
    |
    v
Top-K Results → Context → LLM Response
```

### Indexed Data

| Source | Content |
|--------|---------|
| Vendor Notes | Supplier profiles, product descriptions, reliability ratings |
| Climate Advisories | Seasonal forecasts, weather impact assessments |

---

## Dual Interface Architecture

### Streamlit Web UI

The web interface (`ui/streamlit_app.py`) provides four tabs:

1. **Chat** — Natural language query interface using the Coordinator
2. **Data Explorer** — Inventory overview, sales trends, regional performance
3. **Tickets** — Pending reorder tickets, status updates
4. **Forecast Accuracy** — Forecast tracking, accuracy metrics

### Claude Desktop (MCP)

The MCP server (`mcp_server.py`) exposes 14 tools to Claude Desktop:

| Tool | Description |
|------|-------------|
| `get_inventory_status` | Current inventory levels with regional filtering |
| `get_top_selling_products` | Top N products by sales volume |
| `get_sales_metrics` | Sales metrics for last N days |
| `calculate_forecast_accuracy` | Forecast accuracy statistics |
| `get_financial_summary` | Financial summary with profit/loss |
| `get_vendor_performance` | Vendor performance rankings |
| `get_open_tickets` | Pending tickets with priority filtering |
| `create_ticket` | Create a new reorder ticket |
| `get_weather_forecast` | Weather forecast for a region |
| `analyze_inventory_needs` | LLM analysis of reorder needs |
| `optimize_vendor_selection` | LLM-powered vendor recommendations |
| `generate_inventory_report` | Inventory or financial report generation |
| `get_conversation_history` | Retrieve past conversation by session |
| `export_data` | Export query results as JSON or CSV |

Both interfaces share the same SQLite database, ensuring data consistency.

---

## Startup Behaviour

On application launch:

1. **Settings loaded** — `get_settings()` validates `.env` variables (Gemini API key, OpenWeather API key, DB path)
2. **Database verified** — Connects to `database/inventra.db` (pre-seeded with sample data)
3. **LLM initialized** — Gemini client created with configured model (default: gemini-2.5-flash)
4. **Workflow built** — LangGraph workflow compiled with classify → gather → decide → respond nodes
5. **Vector store initialized** — Pinecone index connected for semantic search (llama-text-embed-v2 embeddings)
6. **Conversation memory loaded** — Previous sessions available for context (if any)
