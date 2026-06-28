"""LangGraph orchestration - Functional implementation."""
import sys
sys.path.append(".")
import csv
import io
import json
import operator
import re
from typing import Dict, Any, TypedDict, Annotated, Sequence, Callable, Optional
from functools import partial

from langchain_core.messages import BaseMessage, HumanMessage
from langchain_google_genai import ChatGoogleGenerativeAI
from langgraph.graph import StateGraph, END

from agents.decision_agent import analyze_inventory_needs, analyze_sales_opportunity, optimize_vendor_selection
from agents.report_agent import get_inventory_status, get_sales_patterns, get_financial_summary
from services.ticket_manager import get_pending_tickets, get_ticket_stats
from tools.finance import calculate_weather_adjusted_budget
from tools.weather import get_weather_forecast
from services.vector_store import search_similar, search_hybrid, index_vendor_notes, index_climate_advisories
from config.settings import get_settings
from config.logger import get_logger
from database.memory_manager import add_conversation

logger = get_logger(__name__)

_llm: Optional['ChatGoogleGenerativeAI'] = None
_workflow = None


class AgentState(TypedDict):
    """State object for LangGraph workflow."""
    messages: Annotated[Sequence[BaseMessage], operator.add]
    query: str
    intent: str
    region: str
    category: str
    sku: str
    data_result: Dict[str, Any]
    decision_result: Dict[str, Any]
    final_response: str
    auto_tickets: Dict[str, Any]


def parse_classification_response(content: str) -> Dict[str, Optional[str]]:
    """Parse LLM classification response into structured data."""
    result = {
        'intent': 'general',
        'region': None,
        'category': None,
        'sku': None
    }

    if not content or not content.strip():
        return result

    content = content.strip()

    match = re.search(
        r"```(?:json)?\s*(\{.*?\})\s*```",
        content,
        flags=re.DOTALL
    )

    json_str = match.group(1) if match else content

    try:
        parsed = json.loads(json_str)

        if isinstance(parsed, dict):
            if 'intent' in parsed:
                result['intent'] = parsed['intent']

            if parsed.get('region', '').lower() not in ('none', 'all'):
                result['region'] = parsed.get('region')

            if parsed.get('category', '').lower() != 'none':
                result['category'] = parsed.get('category')

            if parsed.get('sku', '').lower() != 'none':
                result['sku'] = parsed.get('sku')

            return result
    except Exception:
        pass

    for line in content.split("\n"):
        if ":" not in line:
            continue
        key, val = line.split(":", 1)
        key = key.strip()
        val = val.strip()

        if key == "intent":
            result['intent'] = val
        elif key == "region" and val.lower() not in ("none", "all"):
            result['region'] = val
        elif key == "category" and val.lower() != "none":
            result['category'] = val
        elif key == "sku" and val.lower() != "none":
            result['sku'] = val

    return result


def build_classification_prompt(query: str) -> str:
    """Build prompt for intent classification."""
    return f"""Analyze this query and classify the intent:

            Query: "{query}"

            Intents:
            - inventory_status: Check inventory levels
            - sales_analysis: Sales patterns/trends
            - financial_report: Financial metrics
            - reorder_recommendation: Reorder suggestions
            - sales_opportunity: Find sales opportunities
            - vendor_selection: Vendor recommendations
            - ticket_status: View tickets
            - general: General question/greeting

            Extract: region (north/south/east/west/central), category, sku (if mentioned, else "none")

            Return ONLY a valid JSON object. You may optionally wrap it in a ```json code fence.

            Example (with fence):
            ```json
            {{
              "intent": "inventory_status",
              "region": "north",
              "category": "Electronics",
              "sku": "none"
            }}
            ```"""


def classify_intent(state: AgentState, llm: ChatGoogleGenerativeAI) -> AgentState:
    """Classify user intent and extract parameters."""
    query = state.get("query", "")
    prompt = build_classification_prompt(query)
    response = llm.invoke([HumanMessage(content=prompt)])

    parsed = parse_classification_response(response.content)

    state["intent"] = parsed['intent']
    state["region"] = parsed['region']
    state["category"] = parsed['category']
    state["sku"] = parsed['sku']

    logger.info(f"Classified intent: {parsed['intent']} (region={parsed['region']}, category={parsed['category']}, sku={parsed['sku']})")
    return state


def gather_data(state: AgentState) -> AgentState:
    """Gather data based on intent using functional report agent."""
    intent = state["intent"]
    region = state.get("region")
    sku = state.get("sku")

    data_gatherers = {
        "inventory_status": lambda: get_inventory_status(region=region),
        "sales_analysis": lambda: get_sales_patterns(sku=sku, days=365),
        "financial_report": lambda: get_financial_summary(region=region, days=365),
        "ticket_status": lambda: {
            'tickets': get_pending_tickets(),
            'stats': get_ticket_stats()
        }
    }

    data_result = data_gatherers.get(intent, lambda: {})()
    state["data_result"] = data_result

    if intent == "inventory_status" and isinstance(data_result, dict):
        low_stock = data_result.get("low_stock_items", [])
        if low_stock:
            from services.ticket_manager import auto_generate_tickets
            ticket_result = auto_generate_tickets(low_stock)
            state["auto_tickets"] = ticket_result

    if intent == "financial_report" and isinstance(data_result, dict) and 'error' not in data_result:
        target_region = region if region else "central"
        try:
            weather = get_weather_forecast(region=target_region, days=30)
            if weather and 'error' not in weather:
                weather_data = {
                    'temperature': weather.get('forecast', [{}])[0].get('temperature', 25),
                    'rainfall': weather.get('forecast', [{}])[0].get('rainfall', 0),
                    'condition': weather.get('forecast', [{}])[0].get('condition', 'unknown')
                }
                budget_impact = calculate_weather_adjusted_budget(
                    region=region,
                    days=365,
                    weather_forecast=weather_data
                )
                data_result['weather_budget'] = budget_impact
                state["data_result"] = data_result
        except Exception as e:
            logger.warning(f"Failed to fetch weather budget impact: {e}")

    logger.info(f"Gathered data for intent: {intent}")
    return state


def make_decision(state: AgentState) -> AgentState:
    """Make AI-powered decision using functional decision agent."""
    intent = state["intent"]
    region = state.get("region")
    category = state.get("category")
    sku = state.get("sku")

    decision_makers = {
        "reorder_recommendation": lambda: analyze_inventory_needs(region=region),
        "sales_opportunity": lambda: analyze_sales_opportunity(category=category),
        "vendor_selection": lambda: optimize_vendor_selection(sku=sku)
    }

    decision_result = decision_makers.get(intent, lambda: {})()
    state["decision_result"] = decision_result
    logger.info(f"Made decision for intent: {intent}")
    return state


def format_inventory(data: Dict, region: Optional[str] = None) -> str:
    """Format inventory response."""
    region_str = f" in {region.capitalize()} region" if region else ""
    lines = [f"INVENTORY STATUS{region_str}\n"]
    lines.append(f"Total items: {data.get('total_items', 0)}")
    lines.append(f"Low stock alerts: {data.get('low_stock_count', 0)}\n")

    if data.get('inventory_summary'):
        lines.append("INVENTORY BY CATEGORY:")
        for cat, qty in sorted(data['inventory_summary'].items()):
            lines.append(f"- {cat}: {qty} units")
        lines.append("")

    if not region and data.get('region_summary'):
        lines.append("INVENTORY BY REGION:")
        for reg, qty in sorted(data['region_summary'].items()):
            lines.append(f"- {reg.capitalize()}: {qty} units")
        lines.append("")

    if data.get('low_stock_items'):
        lines.append("LOW STOCK ITEMS:")
        for item in data['low_stock_items'][:10]:
            lines.append(f"- {item['name']} ({item['sku']}): {item['qty']} units (threshold: {item['reorder_threshold']})")
    else:
        lines.append("All items adequately stocked!")

    return "\n".join(lines)


def format_sales(data: Dict) -> str:
    """Format sales response."""
    if 'error' in data:
        return f"Sales Analysis: {data['error']}"

    period = data.get('period', 'last 365 days')
    return (
        f"SALES ANALYSIS ({period})\n\n"
        f"Total sales: {data.get('total_sales', 0)} units\n"
        f"Total revenue: Rs {data.get('total_revenue', 0):,.2f}\n"
        f"Avg daily sales: {data.get('avg_daily_sales', 0):.1f} units"
    )


def format_financial(data: Dict, region: Optional[str] = None) -> str:
    """Format financial response."""
    if 'error' in data:
        return f"Financial Report: {data['error']}"

    region_str = f" for {region.capitalize()} region" if region else ""
    period = data.get('period', 'last 365 days')
    lines = [f"FINANCIAL SUMMARY ({period}){region_str}\n"]

    lines.append(f"Total sales: Rs {data.get('total_sales', 0):,.2f}")
    lines.append(f"Total purchases: Rs {data.get('total_purchases', 0):,.2f}")
    lines.append(f"Net profit: Rs {data.get('net_profit', 0):,.2f}")

    if data.get('total_sales', 0) > 0:
        margin = (data.get('net_profit', 0) / data.get('total_sales', 1)) * 100
        lines.append(f"Profit margin: {margin:.1f}%")

    weather_budget = data.get('weather_budget')
    if weather_budget and 'adjustment_amount' in weather_budget:
        lines.append(f"\nWEATHER-ADJUSTED BUDGET IMPACT:")
        lines.append(f"Expected change: {weather_budget['adjustment_percentage']:+.1f}%")
        lines.append(f"Adjusted sales estimate: Rs {weather_budget['adjusted_sales_estimate']:,.2f}")
        lines.append(f"Budget impact: Rs {weather_budget['adjustment_amount']:+,.2f}")

    return "\n".join(lines)


def format_tickets(data: Dict) -> str:
    """Format ticket response."""
    stats = data.get('stats', {})
    tickets = data.get('tickets', [])

    lines = [
        "TICKET STATUS\n",
        f"Total pending: {stats.get('total_pending', 0)}",
        f"Total value: Rs {stats.get('total_value', 0):,.2f}\n"
    ]

    if tickets:
        lines.append("RECENT TICKETS:")
        for t in tickets[:10]:
            product_name = t.get('product_name') or 'N/A'
            lines.append(
                f"#{t['id']:3d} | {t['sku']:8s} | {product_name[:25]:25s} | "
                f"Qty: {t['recommended_qty']:3d} | {t['priority']:6s}"
            )

    return "\n".join(lines)


def _handle_general_query(state: AgentState) -> str:
    """Handle general queries using hybrid search (vector + BM25)."""
    query = state.get("query", "")
    settings = get_settings()

    if not settings.pinecone_api_key:
        return "Hey there! I can help you with inventory, sales, finances, tickets, weather forecasts, and more. What would you like to know?"

    try:
        results = search_hybrid(query, top_k=5)
        if results:
            context_parts = []
            for r in results[:3]:
                text = r.get("text", "")
                score = r.get("combined_score", 0)
                source = r.get("source", "vector")
                context_parts.append(f"{text} (relevance: {score:.3f})")
            context = "\n---\n".join(context_parts)
            return f"Based on our knowledge base:\n{context}\n\nWould you like more specific information about inventory, sales, or finances?"
        else:
            return "Hey there! I can help you with inventory, sales, finances, tickets, weather forecasts, and more. What would you like to know?"
    except Exception as e:
        logger.warning(f"Hybrid search failed: {e}")
        return "Hey there! I can help you with inventory, sales, finances, tickets, weather forecasts, and more. What would you like to know?"


def format_response(state: AgentState) -> AgentState:
    """Format final response for user."""
    intent = state["intent"]
    data = state.get("data_result", {})
    decision = state.get("decision_result", {})
    auto_tickets = state.get("auto_tickets", {})

    formatters = {
        "inventory_status": lambda: format_inventory(data, state.get("region")),
        "sales_analysis": lambda: format_sales(data),
        "financial_report": lambda: format_financial(data, state.get("region")),
        "ticket_status": lambda: format_tickets(data),
        "reorder_recommendation": lambda: decision.get('analysis', 'No recommendations available.'),
        "sales_opportunity": lambda: decision.get('analysis', 'No opportunities identified.'),
        "vendor_selection": lambda: decision.get('analysis', 'No vendor recommendations available.'),
        "general": lambda: _handle_general_query(state),
    }

    response = formatters.get(intent, lambda: "Hey there! I can help you with inventory, sales, finances, tickets, weather forecasts, and more. What would you like to help with?")()

    if auto_tickets and auto_tickets.get("tickets_created", 0) > 0:
        ticket_ids = [str(t.get("ticket_id", "?")) for t in auto_tickets.get("tickets", [])]
        ids_str = ", ".join([f"#{tid}" for tid in ticket_ids])
        response += f"\n\nAUTO-TICKETS CREATED: {auto_tickets['tickets_created']} ticket(s) generated for low-stock items.\nTicket IDs: {ids_str}"

    state["final_response"] = response
    return state


def route_after_classify(state: AgentState) -> str:
    """Determine next node after classification."""
    intent = state["intent"]
    data_or_decision_intents = {
        "inventory_status", "sales_analysis", "financial_report", "ticket_status",
        "reorder_recommendation", "sales_opportunity", "vendor_selection"
    }

    return "gather" if intent in data_or_decision_intents else "respond"


def route_after_gather(state: AgentState) -> str:
    """Determine next node after data gathering."""
    intent = state["intent"]
    decision_intents = {"reorder_recommendation", "sales_opportunity", "vendor_selection"}

    return "decide" if intent in decision_intents else "respond"


def build_workflow(llm: ChatGoogleGenerativeAI) -> StateGraph:
    """Build LangGraph workflow with functional nodes."""
    workflow = StateGraph(AgentState)

    classify_with_llm = partial(classify_intent, llm=llm)

    workflow.add_node("classify", classify_with_llm)
    workflow.add_node("gather", gather_data)
    workflow.add_node("decide", make_decision)
    workflow.add_node("respond", format_response)

    workflow.set_entry_point("classify")

    workflow.add_conditional_edges(
        "classify",
        route_after_classify,
        {"gather": "gather", "respond": "respond"}
    )

    workflow.add_conditional_edges(
        "gather",
        route_after_gather,
        {"decide": "decide", "respond": "respond"}
    )

    workflow.add_edge("decide", "respond")
    workflow.add_edge("respond", END)

    return workflow.compile()


def create_initial_state(query: str) -> AgentState:
    """Create initial workflow state from query."""
    return {
        "messages": [HumanMessage(content=query)],
        "query": query,
        "intent": "",
        "region": None,
        "category": None,
        "sku": None,
        "data_result": {},
        "decision_result": {},
        "final_response": "",
        "auto_tickets": {}
    }


def generate_csv_export(state: AgentState) -> Optional[str]:
    """Generate CSV export from response data."""
    intent = state["intent"]
    data = state.get("data_result", {})

    output = io.StringIO()
    writer = None

    if intent == "inventory_status" and "low_stock_items" in data:
        items = data.get("low_stock_items", [])
        if items:
            writer = csv.DictWriter(output, fieldnames=["sku", "name", "category", "region", "qty", "reorder_threshold"])
            writer.writeheader()
            writer.writerows(items)

    elif intent == "ticket_status":
        tickets = data.get("tickets", [])
        if tickets:
            fieldnames = list(tickets[0].keys()) if tickets else []
            writer = csv.DictWriter(output, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(tickets)

    if writer:
        return output.getvalue()
    return None


def generate_json_export(state: AgentState) -> Optional[Dict[str, Any]]:
    """Generate JSON export from response data."""
    from datetime import datetime

    intent = state["intent"]
    data = state.get("data_result", {})
    auto_tickets = state.get("auto_tickets", {})

    result = {
        "intent": intent,
        "query": state.get("query", ""),
        "response": state.get("final_response", ""),
        "timestamp": datetime.now().isoformat()
    }

    if intent == "inventory_status":
        result["data"] = {
            "total_items": data.get("total_items", 0),
            "low_stock_count": data.get("low_stock_count", 0),
            "inventory_summary": data.get("inventory_summary", {}),
            "low_stock_items": data.get("low_stock_items", [])
        }
        if auto_tickets.get("tickets_created", 0) > 0:
            result["auto_tickets"] = auto_tickets

    elif intent == "ticket_status":
        result["data"] = data

    elif intent == "financial_report":
        result["data"] = {
            "total_sales": data.get("total_sales", 0),
            "total_purchases": data.get("total_purchases", 0),
            "net_profit": data.get("net_profit", 0)
        }
        if "weather_budget" in data:
            result["weather_budget"] = data["weather_budget"]

    return result


def save_conversation_to_memory(
    session_id: Optional[str],
    query: str,
    response: str,
    state: AgentState
) -> None:
    """Save conversation to memory storage."""
    try:
        add_conversation(
            session_id=session_id,
            user_message=query,
            assistant_message=response,
            intent=state.get('intent'),
            metadata={
                'region': state.get('region'),
                'category': state.get('category'),
                'sku': state.get('sku')
            }
        )
    except Exception as e:
        logger.error(f"Failed to save conversation: {e}")


def _get_llm() -> ChatGoogleGenerativeAI:
    """Return the cached LLM instance, creating it on first call."""
    global _llm
    if _llm is None:
        settings = get_settings()
        _llm = ChatGoogleGenerativeAI(
            model=settings.gemini_model,
            api_key=settings.gemini_api_key,
            temperature=0.2
        )
    return _llm


def _get_workflow():
    """Return the cached compiled workflow, building it on first call."""
    global _workflow
    if _workflow is None:
        _workflow = build_workflow(_get_llm())
    return _workflow


def _ensure_vector_index():
    """Ensure vector store data is indexed on startup."""
    try:
        settings = get_settings()
        if settings.pinecone_api_key:
            from services.vector_store import clear_and_reindex
            clear_and_reindex()
            logger.info("Vector index cleared and reindexed on startup")
    except Exception as e:
        logger.warning(f"Failed to reindex vector store: {e}")


_vectord_index_initialized = False


def process_query(query: str, session_id: Optional[str] = None) -> str:
    """Process user query through multi-agent workflow.

    The LLM instance and compiled workflow are cached at module level so
    they are created only once per process, not once per query.

    Args:
        query: User query string
        session_id: Optional session identifier for memory

    Returns:
        Final response string
    """
    global _vectord_index_initialized
    if not _vectord_index_initialized:
        _ensure_vector_index()
        _vectord_index_initialized = True

    workflow = _get_workflow()
    initial_state = create_initial_state(query)

    final_state = workflow.invoke(initial_state)
    response = final_state["final_response"]

    save_conversation_to_memory(session_id, query, response, final_state)

    return response
