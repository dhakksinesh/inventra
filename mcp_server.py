"""Inventra MCP Server - Exposes inventory management capabilities to Claude Desktop.

Run standalone:   python mcp_server.py
Connect via:      claude_desktop_config.json  (see MCP_SETUP.md)

This server coexists with the Streamlit UI — no existing files are modified.
"""

from __future__ import annotations

import os
import sys
import logging

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from mcp.server.fastmcp import FastMCP
from config.logger import get_logger

logger = get_logger(__name__)

mcp = FastMCP("Inventra - AI Inventory Management")

import pandas  # noqa: F401
import numpy  # noqa: F401
from database import db_queries, db_manager, memory_manager  # noqa: F401
from services import data_pipeline, ticket_manager, forecast_updater  # noqa: F401
from tools import weather, finance  # noqa: F401
from agents import decision_agent, report_agent  # noqa: F401



_CITY_TO_REGION: dict[str, str] = {
    "north": "north",
    "south": "south",
    "east": "east",
    "west": "west",
    "central": "central",
    "mumbai": "west",
    "delhi": "north",
    "new delhi": "north",
    "chennai": "south",
    "kolkata": "east",
    "calcutta": "east",
    "bhopal": "central",
    "hyderabad": "south",
    "bangalore": "south",
    "bengaluru": "south",
    "pune": "west",
    "ahmedabad": "west",
    "surat": "west",
    "jaipur": "north",
    "lucknow": "north",
    "kanpur": "north",
    "nagpur": "central",
    "indore": "central",
    "bhubaneswar": "east",
    "patna": "east",
    "guwahati": "east",
}


def _resolve_region(location: str) -> str:
    """Map a city name or region keyword to one of the five canonical regions."""
    return _CITY_TO_REGION.get(location.lower().strip(), "central")




@mcp.tool()
def get_inventory_status(warehouse: str = None) -> dict:
    """Get current inventory levels across all products.

    Optionally filter by warehouse / region name.
    Accepts region keywords (north, south, east, west, central) or city names
    such as 'Mumbai', 'Delhi', 'Chennai'.

    Returns stock levels, low-stock counts, category summaries, and per-region
    breakdowns.  Low-stock items include SKU, name, current qty, and reorder
    threshold.

    Args:
        warehouse: Optional region or city name to scope the query.
    """
    try:
        from database.db_queries import get_inventory_status as _get
        region = _resolve_region(warehouse) if warehouse else None
        return _get(region=region)
    except Exception as exc:
        logger.error("get_inventory_status failed: %s", exc)
        return {"error": str(exc)}


@mcp.tool()
def get_top_selling_products(limit: int = 10) -> dict:
    """Get the top-selling products by total quantity sold in the last 30 days.

    Returns a list of products sorted by sales volume (descending), each entry
    containing SKU, product name, category, total quantity sold, and revenue.

    Args:
        limit: Maximum number of products to return (default 10, max 50).
    """
    try:
        from services.data_pipeline import get_top_selling_products as _get
        limit = max(1, min(limit, 50))
        products = _get(days=30, limit=limit)
        return {"top_selling_products": products, "count": len(products)}
    except Exception as exc:
        logger.error("get_top_selling_products failed: %s", exc)
        return {"error": str(exc)}


@mcp.tool()
def get_sales_metrics(days: int = 30) -> dict:
    """Get aggregated sales metrics for the specified time window.

    Returns total units sold, total revenue, average daily sales rate,
    top-selling days, weather-based sales breakdown, and regional revenue
    performance.

    Args:
        days: Look-back window in days (default 30).  Use 7 for weekly,
              90 for quarterly, 365 for annual.
    """
    try:
        from services.data_pipeline import get_sales_patterns as _get
        return _get(days=days)
    except Exception as exc:
        logger.error("get_sales_metrics failed: %s", exc)
        return {"error": str(exc)}


@mcp.tool()
def get_inventory_by_vendor(vendor_id: str) -> dict:
    """Get all inventory items from a specific vendor.

    Returns all products in inventory that are supplied by the specified
    vendor.  Useful for assessing vendor catalog and stock levels.

    Args:
        vendor_id: Vendor identifier (e.g. 'V001').
    """
    try:
        from agents.report_agent import get_inventory_by_vendor as _get
        items = _get(vendor_id=vendor_id)
        return {"vendor_id": vendor_id, "items": items, "count": len(items)}
    except Exception as exc:
        logger.error("get_inventory_by_vendor failed: %s", exc)
        return {"error": str(exc)}


@mcp.tool()
def get_inventory_by_region(region: str) -> dict:
    """Get all inventory items in a region.

    Returns all products in inventory for the specified region
    (north, south, east, west, central).  Useful for regional stock
    assessment and planning.

    Args:
        region: Region name (north/south/east/west/central).
    """
    try:
        from agents.report_agent import get_inventory_by_region as _get
        items = _get(region=region)
        return {"region": region, "items": items, "count": len(items)}
    except Exception as exc:
        logger.error("get_inventory_by_region failed: %s", exc)
        return {"error": str(exc)}


@mcp.tool()
def calculate_forecast_accuracy() -> dict:
    """Calculate forecast accuracy comparing predicted demand against actuals.

    Returns overall accuracy statistics (average, min, max), per-SKU breakdown,
    and total number of evaluated forecasts.  Forecasts without actual data yet
    are excluded from accuracy calculations.
    """
    try:
        from database.memory_manager import get_accuracy_stats as _get
        return _get()
    except Exception as exc:
        logger.error("calculate_forecast_accuracy failed: %s", exc)
        return {"error": str(exc)}




@mcp.tool()
def get_financial_summary() -> dict:
    """Get a financial overview of the business.

    Returns total sales revenue, total purchase costs, net profit, transaction
    count, and average transaction value across all time (or the last 365 days
    when recent data is available).
    """
    try:
        from tools.finance import get_financial_summary as _get
        return _get()
    except Exception as exc:
        logger.error("get_financial_summary failed: %s", exc)
        return {"error": str(exc)}


@mcp.tool()
def get_vendor_performance() -> dict:
    """Get performance metrics for all vendors.

    Returns vendors sorted by quality score (descending), each with vendor ID,
    name, quality score (out of 5.0), reliability rating, and average lead time
    in days.  Use this to compare suppliers before raising a purchase order.
    """
    try:
        from services.data_pipeline import get_vendor_performance as _get
        vendors = _get()
        return {"vendors": vendors, "count": len(vendors)}
    except Exception as exc:
        logger.error("get_vendor_performance failed: %s", exc)
        return {"error": str(exc)}




@mcp.tool()
def get_open_tickets(priority: str = None) -> dict:
    """Get open (pending) support / reorder tickets.

    Returns ticket ID, SKU, reason, recommended quantity, vendor, priority,
    and creation timestamp.  Tickets are ordered by priority then recency.

    Args:
        priority: Optional filter — one of 'low', 'medium', or 'high'.
                  Omit to retrieve all open tickets regardless of priority.
    """
    try:
        from services.ticket_manager import (
            get_pending_tickets,
            get_tickets_by_priority,
        )
        if priority:
            tickets = get_tickets_by_priority(priority.lower().strip())
        else:
            tickets = get_pending_tickets()
        return {"open_tickets": tickets, "count": len(tickets)}
    except Exception as exc:
        logger.error("get_open_tickets failed: %s", exc)
        return {"error": str(exc)}


@mcp.tool()
def create_ticket(
    title: str,
    description: str,
    priority: str = "medium",
) -> dict:
    """Raise a new general support or reorder ticket in the system.

    Tickets created via this tool are tagged with SKU='GENERAL' and
    vendor='GENERAL' so they appear in the standard ticket queue without
    being tied to a specific product or supplier.  Use the title for a brief
    summary and description for full details.

    Args:
        title:       Short summary of the issue (displayed in ticket lists).
        description: Full details — what is wrong, what action is needed.
        priority:    One of 'low', 'medium' (default), or 'high'.
    """
    try:
        from services.ticket_manager import create_reorder_ticket
        valid_priorities = {"low", "medium", "high"}
        p = priority.lower().strip() if priority else "medium"
        if p not in valid_priorities:
            p = "medium"
        reason = f"{title}: {description}"
        result = create_reorder_ticket(
            sku="GENERAL",
            reason=reason,
            recommended_qty=0,
            vendor_id="GENERAL",
            priority=p,
        )
        return result
    except Exception as exc:
        logger.error("create_ticket failed: %s", exc)
        return {"error": str(exc)}


@mcp.tool()
def get_tickets_by_status(status: str, limit: int = 50) -> dict:
    """Get tickets filtered by status.

    Returns tickets matching the specified status (pending, approved,
    rejected, completed).  Useful for tracking ticket lifecycle.

    Args:
        status: Ticket status to filter by.
        limit: Maximum number of tickets to return (default 50).
    """
    try:
        from services.ticket_manager import get_tickets_by_status as _get
        tickets = _get(status=status, limit=limit)
        return {"tickets": tickets, "count": len(tickets)}
    except Exception as exc:
        logger.error("get_tickets_by_status failed: %s", exc)
        return {"error": str(exc)}


@mcp.tool()
def create_bulk_tickets(items: list) -> dict:
    """Create multiple tickets at once.

    Accepts a list of ticket specifications and creates them in bulk.
    Each item should have 'sku', 'qty', and optionally 'reason',
    'vendor_id', and 'priority'.

    Args:
        items: List of dicts with keys: sku, qty, reason (optional),
               vendor_id (optional), priority (optional).

    Returns:
        Summary of bulk creation with count of created tickets and errors.
    """
    try:
        from services.ticket_manager import create_bulk_tickets as _create
        results = _create(items=items)
        return results
    except Exception as exc:
        logger.error("create_bulk_tickets failed: %s", exc)
        return {"error": str(exc)}




@mcp.tool()
def get_weather_forecast(location: str = "Mumbai") -> dict:
    """Get a 5-day weather forecast relevant to supply-chain planning.

    Accepts Indian city names (e.g. 'Mumbai', 'Delhi', 'Chennai', 'Kolkata',
    'Bangalore') or region keywords ('north', 'south', 'east', 'west',
    'central').  Weather conditions affect demand for seasonal products —
    check before placing large orders.

    Returns daily temperature (°C), rainfall (mm), humidity (%), and
    weather condition for each of the next 5 days.

    Args:
        location: City name or region keyword (default 'Mumbai' → west region).
    """
    try:
        from tools.weather import get_weather_forecast as _get
        region = _resolve_region(location)
        result = _get(region=region, days=5)
        result["resolved_region"] = region
        return result
    except Exception as exc:
        logger.error("get_weather_forecast failed: %s", exc)
        return {"error": str(exc)}




@mcp.tool()
def analyze_inventory_needs(query: str) -> dict:
    """Run an AI-powered analysis of current inventory needs.

    Combines live inventory levels, vendor performance data, and a real-time
    weather forecast to recommend which products to reorder, in what quantities,
    and from which vendors.  The natural-language `query` provides focus — e.g.
    specify a product category, warehouse, or urgency level.

    Examples:
        "What should we reorder urgently in the North warehouse?"
        "Check electronics stock before the monsoon season."
        "We are critically low — what are the top priority reorders?"

    Args:
        query: Natural-language description of the inventory concern or focus area.
               Optionally include a region (north/south/east/west/central) to
               scope the analysis.
    """
    try:
        from agents.decision_agent import analyze_inventory_needs as _analyze

        region: str | None = None
        q_lower = query.lower()
        for region_key in ("north", "south", "east", "west", "central"):
            if region_key in q_lower:
                region = region_key
                break

        result = _analyze(region=region)
        result["user_query"] = query
        return result
    except Exception as exc:
        logger.error("analyze_inventory_needs failed: %s", exc)
        return {"error": str(exc)}


@mcp.tool()
def optimize_vendor_selection(query: str) -> dict:
    """Get AI-powered vendor selection recommendations.

    Analyzes all vendor performance metrics (quality score, reliability rating,
    lead time) and returns ranked recommendations with trade-off analysis and
    risk mitigation strategies.

    The `query` can focus on a specific product SKU or describe a procurement
    scenario (e.g. "urgent order for umbrellas before monsoon").

    Args:
        query: Natural-language description of the procurement requirement.
               Optionally include a specific SKU (e.g. 'SKU-001') to get
               vendor recommendations for that product.
    """
    try:
        from agents.decision_agent import optimize_vendor_selection as _optimize

        sku_match = re.search(r"\bSKU[-_]?\d+\b", query, re.IGNORECASE)
        sku: str | None = sku_match.group(0).upper() if sku_match else None

        result = _optimize(sku=sku)
        result["user_query"] = query
        return result
    except Exception as exc:
        logger.error("optimize_vendor_selection failed: %s", exc)
        return {"error": str(exc)}


@mcp.tool()
def generate_inventory_report(report_type: str = "inventory_summary") -> dict:
    """Generate a structured inventory report.

    Supported report types:

    - ``inventory_summary`` (default) — full inventory health overview with
      low-stock alerts, category breakdown, regional distribution, recent
      sales velocity, and 30-day revenue.
    - ``financial_summary`` — revenue, costs, profit, and transaction stats.
    - ``vendor_summary`` — ranked vendor performance table.
    - ``ticket_summary`` — open ticket counts by status and priority with
      estimated total reorder value.
    - ``forecast_accuracy`` — how well past demand forecasts matched actuals.
    - ``regional_performance`` — sales performance breakdown by region.

    Args:
        report_type: One of 'inventory_summary', 'financial_summary',
                     'vendor_summary', 'ticket_summary', 'forecast_accuracy',
                     or 'regional_performance'.
                     Defaults to 'inventory_summary'.
    """
    try:
        rtype = report_type.lower().strip()

        if rtype == "inventory_summary":
            from agents.report_agent import get_comprehensive_inventory_report
            return get_comprehensive_inventory_report()

        elif rtype == "financial_summary":
            from tools.finance import get_financial_summary
            from tools.finance import get_revenue_by_region
            summary = get_financial_summary()
            region_breakdown = get_revenue_by_region(days=30)
            return {**summary, "revenue_by_region_30d": region_breakdown}

        elif rtype == "vendor_summary":
            from services.data_pipeline import get_vendor_performance
            vendors = get_vendor_performance()
            return {"vendors": vendors, "count": len(vendors), "report_type": rtype}

        elif rtype == "ticket_summary":
            from services.ticket_manager import get_ticket_stats
            return {**get_ticket_stats(), "report_type": rtype}

        elif rtype == "forecast_accuracy":
            from services.forecast_updater import ForecastUpdater
            updater = ForecastUpdater()
            return updater.get_forecast_accuracy_report()

        elif rtype == "regional_performance":
            from agents.report_agent import get_regional_performance
            return {**get_regional_performance(days=90), "report_type": rtype}

        else:
            return {
                "error": f"Unknown report_type '{report_type}'. "
                         "Valid options: inventory_summary, financial_summary, "
                         "vendor_summary, ticket_summary, forecast_accuracy, "
                         "regional_performance."
            }
    except Exception as exc:
        logger.error("generate_inventory_report failed (type=%s): %s", report_type, exc)
        return {"error": str(exc)}




@mcp.tool()
def get_conversation_history(session_id: str) -> dict:
    """Retrieve the conversation history for a given session.

    Returns a chronologically ordered list of ``{role, content}`` message
    pairs for the specified session.  Useful for resuming context across
    Claude Desktop conversations or auditing past interactions.

    Args:
        session_id: The UUID session identifier from a previous Inventra
                    conversation (e.g. '3fa85f64-5717-4562-b3fc-2c963f66afa6').
    """
    try:
        from database.memory_manager import get_conversation_history as _get
        messages = _get(session_id=session_id)
        return {
            "session_id": session_id,
            "messages": messages,
            "message_count": len(messages),
        }
    except Exception as exc:
        logger.error("get_conversation_history failed: %s", exc)
        return {"error": str(exc)}




@mcp.tool()
def search_conversations(keyword: str, limit: int = 20) -> dict:
    """Search conversations by keyword.

    Returns conversations where the user message or assistant response
    contains the specified keyword.  Useful for finding past discussions
    about a specific product, region, or topic.

    Args:
        keyword: Search term to match against message content.
        limit: Maximum number of results to return (default 20).
    """
    try:
        from database.memory_manager import search_conversations as _search
        results = _search(keyword=keyword, limit=limit)
        return {"results": results, "count": len(results)}
    except Exception as exc:
        logger.error("search_conversations failed: %s", exc)
        return {"error": str(exc)}


@mcp.tool()
def get_session_summary(session_id: str) -> dict:
    """Get summary statistics for a session.

    Returns message count, intent distribution, and time range for the
    specified session.  Useful for understanding conversation patterns
    and auditing user interactions.

    Args:
        session_id: The UUID session identifier to summarize.
    """
    try:
        from database.memory_manager import get_session_summary as _summary
        return _summary(session_id=session_id)
    except Exception as exc:
        logger.error("get_session_summary failed: %s", exc)
        return {"error": str(exc)}


@mcp.tool()
def clear_session_history(session_id: str) -> dict:
    """Clear conversation history for a session.

    Permanently deletes all messages associated with the specified session.
    Use with caution — this operation cannot be undone.

    Args:
        session_id: The UUID session identifier to clear.
    """
    try:
        from database.memory_manager import clear_session as _clear
        deleted = _clear(session_id=session_id)
        return {
            "session_id": session_id,
            "deleted_count": deleted,
            "success": True
        }
    except Exception as exc:
        logger.error("clear_session_history failed: %s", exc)
        return {"error": str(exc)}


@mcp.tool()
def export_data(query: str, format: str = "json") -> str:
    """Export query response as JSON or CSV.

    Processes a user query through the multi-agent workflow and returns
    the result as structured JSON or CSV for external integration.

    Args:
        query: Natural language query (e.g., "show inventory for north")
        format: Output format, either "json" or "csv"

    Returns:
        JSON string or CSV string
    """
    try:
        from agents.coordinator import (
            _get_workflow,
            create_initial_state,
            generate_json_export,
            generate_csv_export,
            save_conversation_to_memory
        )

        workflow = _get_workflow()
        state = create_initial_state(query)
        final_state = workflow.invoke(state)

        if format.lower() == "csv":
            csv_data = generate_csv_export(final_state)
            if csv_data:
                return csv_data
            return "No data available for CSV export"

        json_data = generate_json_export(final_state)
        if json_data:
            import json
            return json.dumps(json_data, indent=2, default=str)
        return "No data available for JSON export"

    except Exception as exc:
        logger.error("export_data failed: %s", exc)
        return f"Export failed: {exc}"


if __name__ == "__main__":
    mcp.run()
