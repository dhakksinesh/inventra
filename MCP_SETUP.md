# Connecting Inventra to Claude Desktop via MCP

## Prerequisites

- Claude Desktop installed (download from [claude.ai/download](https://claude.ai/download))
- Python 3.12+ with a working inventra environment
- `.env` configured with your `GEMINI_API_KEY` and `OPENWEATHER_API_KEY`

---

## Setup

### 1. Install the MCP SDK

```bash
pip install mcp>=1.26.0
```

Or install all dependencies at once:

```bash
pip install -r requirements.txt
```

### 2. Add Inventra to Claude Desktop

Open (or create) the Claude Desktop config file:

- **Windows:** `%APPDATA%\Claude\claude_desktop_config.json`
- **macOS:** `~/Library/Application Support/Claude/claude_desktop_config.json`

Add the following JSON (merge with any existing `mcpServers` entries):

```json
{
  "mcpServers": {
    "inventra": {
      "command": "python",
      "args": [
        "C:/absolute/path/to/inventra/mcp_server.py"
      ],
      "env": {
        "GEMINI_API_KEY": "your_gemini_api_key_here",
        "OPENWEATHER_API_KEY": "your_openweather_key_here"
      }
    }
  }
}
```

> **Tip:** If you use a virtual environment, replace `"python"` with the full
> path to your venv interpreter, e.g.
> `"C:/absolute/path/to/venv/Scripts/python.exe"`.

### 3. Restart Claude Desktop

Quit and relaunch Claude Desktop.  You should see an **Inventra** section
appear in the tool panel (hammer icon).

---

## Available Tools in Claude Desktop

Once connected, you can ask Claude natural-language questions and it will
call the appropriate Inventra tool automatically.

| What to ask | Tool invoked |
|---|---|
| "What's the current inventory status?" | `get_inventory_status` |
| "Show me inventory for the North warehouse" | `get_inventory_status(warehouse="north")` |
| "What are the top 10 selling products this month?" | `get_top_selling_products` |
| "Give me sales metrics for the last 7 days" | `get_sales_metrics(days=7)` |
| "How accurate are our demand forecasts?" | `calculate_forecast_accuracy` |
| "Show me the financial summary" | `get_financial_summary` |
| "Which vendors are performing best?" | `get_vendor_performance` |
| "Are there any open high-priority tickets?" | `get_open_tickets(priority="high")` |
| "Raise a ticket for the damaged stock in Chennai" | `create_ticket` |
| "What's the weather forecast for Mumbai?" | `get_weather_forecast(location="Mumbai")` |
| "Analyze our inventory needs for the North warehouse" | `analyze_inventory_needs` |
| "Which vendor should we use for our next order?" | `optimize_vendor_selection` |
| "Generate an inventory summary report" | `generate_inventory_report` |
| "Show me the financial report" | `generate_inventory_report(report_type="financial_summary")` |
| "Retrieve conversation history for session XYZ" | `get_conversation_history` |
| "Export inventory data as CSV" | `export_data(query="show inventory", format="csv")` |
| "Export tickets as JSON" | `export_data(query="show tickets", format="json")` |

---

## Cross-System Sync (Jira / Notion / Slack)

Inventra MCP can forward created tickets to external task tracking systems via webhook:

### Setup

Add to your `.env` file:
```env
WEBHOOK_URL=https://your-domain.com/webhook/tickets
```

### Supported Integrations

| System | Method |
|--------|--------|
| Jira | REST API via webhook |
| Notion | Database insert via API |
| Slack | Incoming webhook |
| Custom | Any HTTP webhook endpoint |

### Ticket Payload

```json
{
  "ticket_id": 45,
  "sku": "SKU001",
  "reason": "Low stock: 5 units",
  "recommended_qty": 25,
  "priority": "high",
  "status": "pending",
  "created_at": "2025-11-19T10:30:00"
}
```

---

## Running all Interfaces Simultaneously

| Interface | Command |
|---|---|
| Streamlit UI | `python main.py web` |
| Claude Desktop (MCP) | Connect via `claude_desktop_config.json`, then chat naturally |
| MCP server (standalone test) | `python mcp_server.py` |

All interfaces share the same SQLite database, so data is always in sync.
You can check inventory in Streamlit and immediately ask Claude follow-up
questions about the same data.

---

## Troubleshooting

**Claude Desktop doesn't show Inventra tools**
- Confirm the path in `claude_desktop_config.json` uses forward slashes and
  points to `mcp_server.py`.
- Run `python mcp_server.py` manually to check for import errors.
- Make sure `mcp` is installed: `pip show mcp`.

**`ModuleNotFoundError` when the server starts**
- The server must be run from a Python environment where
  `pip install -r requirements.txt` has been executed.
- Use the full path to the venv Python in the `command` field.

**Weather tool returns fallback data**
- Check that `OPENWEATHER_API_KEY` is set in the `env` block of
  `claude_desktop_config.json` (or in your `.env` file).

**AI analysis tools (analyze_inventory_needs / optimize_vendor_selection) are slow**
- These tools call the Gemini LLM and may take 5-15 seconds. This is expected.
- Ensure `GEMINI_API_KEY` is configured correctly.
