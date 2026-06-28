"""Streamlit UI for Inventra - AI-powered Inventory & Financial Management."""

import sys
from pathlib import Path
from datetime import datetime

sys.path.insert(0, str(Path(__file__).parent.parent))

import streamlit as st
import pandas as pd

from agents.coordinator import process_query as coordinator_process_query
from agents.report_agent import get_inventory_status, get_sales_patterns, get_regional_performance
from services.ticket_manager import get_pending_tickets, get_ticket_stats, update_ticket_status
from services.forecast_updater import ForecastUpdater
from config.settings import get_settings
from config.logger import get_logger

logger = get_logger(__name__)



st.set_page_config(
    page_title="Inventra - AI Inventory Management",
    page_icon="📦",
    layout="wide",
    initial_sidebar_state="expanded"
)

st.markdown("""
<style>
    html, body, [class*="css"] {
        font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
        font-size: 16px;
    }
    .main-header {
        font-size: 1.8rem;
        font-weight: 700;
        color: #1f77b4;
        margin-bottom: 0.25rem;
    }
    .sub-header {
        font-size: 1rem;
        color: #666;
        margin-bottom: 1.5rem;
    }
    .metric-card {
        background-color: var(--secondary-background-color);
        padding: 1rem;
        border-radius: 0.5rem;
        margin: 0.5rem 0;
        border: 1px solid var(--border-color);
        font-size: 0.95rem;
    }
    .success-banner, .error-banner, .info-banner, .warning-banner {
        font-size: 0.95rem;
        line-height: 1.5;
    }
    .success-banner {
        background-color: #d4edda;
        color: #155724;
        padding: 0.75rem 1rem;
        border-radius: 0.5rem;
        margin: 0.5rem 0;
        border-left: 4px solid #28a745;
    }
    .error-banner {
        background-color: #f8d7da;
        color: #721c24;
        padding: 0.75rem 1rem;
        border-radius: 0.5rem;
        margin: 0.5rem 0;
        border-left: 4px solid #dc3545;
    }
    .info-banner {
        background-color: #d1ecf1;
        color: #0c5460;
        padding: 0.75rem 1rem;
        border-radius: 0.5rem;
        margin: 0.5rem 0;
        border-left: 4px solid #17a2b8;
    }
    .warning-banner {
        background-color: #fff3cd;
        color: #856404;
        padding: 0.75rem 1rem;
        border-radius: 0.5rem;
        margin: 0.5rem 0;
        border-left: 4px solid #ffc107;
    }
    .stChatMessage {
        padding: 0.75rem;
        border-radius: 0.5rem;
    }
    .chat-assistant {
        font-size: 0.95rem;
        line-height: 1.6;
        color: var(--text-color);
    }
    .chat-user {
        font-size: 0.95rem;
        line-height: 1.5;
    }
    .sidebar-info {
        font-size: 0.85rem;
        color: #888;
        margin-top: 0.5rem;
    }
</style>
""", unsafe_allow_html=True)



def init_session_state():
    """Initialize session state variables with defaults."""
    if "messages" not in st.session_state:
        st.session_state.messages = [
            {"role": "assistant", "content": "Hello! I'm Inventra, your AI assistant for inventory and financial management. How can I help you today?"}
        ]
    if "conversation_count" not in st.session_state:
        st.session_state.conversation_count = 0
    if "pending_query" not in st.session_state:
        st.session_state.pending_query = None
    if "confirm_action" not in st.session_state:
        st.session_state.confirm_action = None
    if "forecast_updater" not in st.session_state:
        st.session_state.forecast_updater = None
    if "vector_index_initialized" not in st.session_state:
        st.session_state.vector_index_initialized = False



@st.cache_data(ttl=60, show_spinner="Loading inventory data...")
def get_inventory_status_cached():
    """Cached wrapper around report_agent.get_inventory_status."""
    try:
        return get_inventory_status()
    except Exception as e:
        logger.error("Failed to fetch inventory status: %s", e, exc_info=True)
        return {"error": str(e)}


@st.cache_data(ttl=60, show_spinner="Loading ticket stats...")
def get_ticket_stats_cached():
    """Cached wrapper around ticket_manager.get_ticket_stats."""
    try:
        return get_ticket_stats()
    except Exception as e:
        logger.error("Failed to fetch ticket stats: %s", e, exc_info=True)
        return {"error": str(e)}


@st.cache_data(ttl=60, show_spinner="Loading sales patterns...")
def get_sales_patterns_cached(days: int = 30):
    """Cached wrapper for sales patterns."""
    try:
        return get_sales_patterns(days=days)
    except Exception as e:
        logger.error("Failed to fetch sales patterns: %s", e, exc_info=True)
        return {"error": str(e)}


@st.cache_data(ttl=120, show_spinner="Loading regional performance...")
def get_regional_performance_cached(days: int = 90):
    """Cached wrapper for regional performance."""
    try:
        return get_regional_performance(days=days)
    except Exception as e:
        logger.error("Failed to fetch regional performance: %s", e, exc_info=True)
        return {"error": str(e)}



def get_forecast_updater():
    """Get or create cached ForecastUpdater instance."""
    if st.session_state.forecast_updater is None:
        st.session_state.forecast_updater = ForecastUpdater()
    return st.session_state.forecast_updater


def clear_conversation():
    """Clear chat conversation history."""
    st.session_state.messages = [
        {"role": "assistant", "content": "Hello! I'm Inventra, your AI assistant for inventory and financial management. How can I help you today?"}
    ]
    st.session_state.conversation_count = 0


def export_dataframe(df: pd.DataFrame, filename: str):
    """Export DataFrame as CSV download."""
    csv = df.to_csv(index=False).encode('utf-8')
    st.download_button(
        label="📥 Download CSV",
        data=csv,
        file_name=f"{filename}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv",
        mime="text/csv",
        use_container_width=True
    )


def render_empty_state(message: str, icon: str = "📭"):
    """Render a consistent empty state."""
    st.markdown(f"""
    <div style="text-align: center; padding: 2rem; color: #666;">
        <div style="font-size: 3rem; margin-bottom: 1rem;">{icon}</div>
        <div style="font-size: 1.1rem;">{message}</div>
    </div>
    """, unsafe_allow_html=True)


def render_error_banner(message: str):
    """Render a consistent error banner."""
    st.markdown(f'<div class="error-banner">❌ {message}</div>', unsafe_allow_html=True)


def render_success_banner(message: str):
    """Render a consistent success banner."""
    st.markdown(f'<div class="success-banner">✅ {message}</div>', unsafe_allow_html=True)


def render_info_banner(message: str, icon: str = "ℹ️"):
    """Render a consistent info banner."""
    st.markdown(f'<div class="info-banner">{icon} {message}</div>', unsafe_allow_html=True)


def render_warning_banner(message: str):
    """Render a consistent warning banner."""
    st.markdown(f'<div class="warning-banner">⚠️ {message}</div>', unsafe_allow_html=True)



def render_sidebar():
    """Render sidebar with system info, quick stats, and actions."""
    with st.sidebar:
        st.markdown("### 📦 Inventra")
        st.markdown("*AI-Powered Inventory Management*")
        st.markdown("---")

        st.markdown("### 📊 Quick Stats")

        with st.spinner("Loading stats..."):
            inv = get_inventory_status_cached()

        if "error" in inv:
            render_error_banner(f"Failed to load inventory: {inv['error']}")
        else:
            col1, col2 = st.columns(2)
            with col1:
                st.metric("Total Items", inv.get('total_items', 0))
            with col2:
                low_stock = inv.get('low_stock_count', 0)
                st.metric("Low Stock", low_stock,
                         delta=f"-{low_stock}" if low_stock > 0 else "0",
                         delta_color="inverse")

            col1, col2 = st.columns(2)
            with col1:
                st.metric("Categories", len(inv.get('inventory_summary', {})))
            with col2:
                st.metric("Regions", len(inv.get('region_summary', {})))

        st.markdown("---")
        st.markdown("### 🎫 Tickets")

        with st.spinner("Loading tickets..."):
            ticket_stats = get_ticket_stats_cached()

        if "error" in ticket_stats:
            render_error_banner(f"Failed to load tickets: {ticket_stats['error']}")
        else:
            col1, col2 = st.columns(2)
            with col1:
                st.metric("Pending", ticket_stats.get('total_pending', 0))
            with col2:
                st.metric("Value", f"₹{ticket_stats.get('total_value', 0):,.0f}")

        st.markdown("---")

        st.markdown("### ⚡ Quick Actions")

        if st.button("🔄 Check All Regions", use_container_width=True):
            st.session_state.pending_query = "Give me inventory status for all regions"
            st.rerun()

        if st.button("💰 Financial Summary", use_container_width=True):
            st.session_state.pending_query = "Show me the financial summary"
            st.rerun()

        if st.button("📝 View Tickets", use_container_width=True):
            st.session_state.pending_query = "What are my pending tickets?"
            st.rerun()

        if st.button("🎯 Get Recommendations", use_container_width=True):
            st.session_state.pending_query = "Give me reorder recommendations"
            st.rerun()

        st.markdown("---")

        st.markdown("### 🔧 Session")

        if st.button("🗑️ Clear Chat", use_container_width=True):
            clear_conversation()
            render_success_banner("Chat cleared successfully!")
            st.rerun()

        st.markdown("---")

        st.markdown("### ℹ️ System Info")
        settings = get_settings()
        st.markdown(f"""
        <div class="sidebar-info">
            <strong>Model:</strong> {settings.gemini_model}<br>
            <strong>Session:</strong> {st.session_state.conversation_count} messages<br>
            <strong>Version:</strong> 1.0.0
        </div>
        """, unsafe_allow_html=True)



def render_chat_interface():
    """Render main chat interface with professional styling."""
    st.markdown("<div class='main-header'>📦 Inventra - AI Assistant</div>", unsafe_allow_html=True)
    st.markdown("<div class='sub-header'>Ask me anything about inventory, sales, finances, or get recommendations</div>", unsafe_allow_html=True)

    for message in st.session_state.messages:
        with st.chat_message(message["role"]):
            if message["role"] == "assistant":
                st.markdown(f'<div class="chat-assistant">{message["content"]}</div>', unsafe_allow_html=True)
            else:
                st.markdown(f'<div class="chat-user">{message["content"]}</div>', unsafe_allow_html=True)

    pending_query = st.session_state.pending_query
    if pending_query:
        st.session_state.pending_query = None
        with st.spinner("Analyzing your query..."):
            handle_user_query(pending_query)
        st.rerun()
        return

    prompt = st.chat_input("Ask about inventory, sales, finances, or get recommendations...")

    if prompt:
        prompt = prompt.strip()
        if len(prompt) < 2:
            render_warning_banner("Please enter a longer query (at least 2 characters).")
        elif len(prompt) > 1000:
            render_warning_banner("Query too long. Please keep it under 1000 characters.")
        else:
            with st.spinner("Analyzing your query..."):
                handle_user_query(prompt)
            st.rerun()


def handle_user_query(prompt: str):
    """Process a user query through the coordinator with full error handling."""
    st.session_state.messages.append({"role": "user", "content": prompt})
    st.session_state.conversation_count += 1

    try:
        response = coordinator_process_query(prompt)

        if response and "I'm not sure how to help" not in response:
            st.session_state.messages.append({"role": "assistant", "content": response})
        else:
            st.session_state.messages.append(
                {"role": "assistant", "content": "Hey there! I can help you with inventory, sales, finances, tickets, weather forecasts, and more. What would you like to know?"}
            )

    except Exception as e:
        import traceback
        logger.error("Unhandled exception in handle_user_query: %s\n%s", e, traceback.format_exc())
        error_msg = str(e)
        if "quota" in error_msg.lower() or "rate" in error_msg.lower() or "429" in error_msg:
            display_msg = "⚠️ API rate limit exceeded. Please wait a minute and try again."
        elif "api key" in error_msg.lower() or "unauthorized" in error_msg.lower() or "401" in error_msg:
            display_msg = "❌ Invalid API key. Please check your .env file and ensure GEMINI_API_KEY is set correctly."
        elif "connection" in error_msg.lower() or "timeout" in error_msg.lower():
            display_msg = "⚠️ Network error. Please check your connection and try again."
        else:
            display_msg = f"❌ Error: {error_msg}"
        st.session_state.messages.append({"role": "assistant", "content": display_msg})



def render_data_explorer():
    """Render data explorer tab with charts and tables."""
    st.markdown("### 📊 Data Explorer")

    st.markdown("#### 📦 Inventory Overview")

    with st.spinner("Loading inventory data..."):
        inv = get_inventory_status_cached()

    if "error" in inv:
        render_error_banner(f"Failed to load inventory data: {inv['error']}")
        return

    if not inv or inv.get('total_items', 0) == 0:
        render_empty_state("No inventory data available. Add products to get started.", "📦")
        return

    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric("Total Products", inv.get('total_items', 0))
    with col2:
        st.metric("Low Stock Items", inv.get('low_stock_count', 0))
    with col3:
        st.metric("Categories", len(inv.get('inventory_summary', {})))
    with col4:
        st.metric("Regions", len(inv.get('region_summary', {})))

    st.markdown("---")

    col1, col2 = st.columns(2)

    with col1:
        st.markdown("#### 🌍 Inventory by Region")
        if inv.get('region_summary'):
            df_region = pd.DataFrame([
                {"Region": k.capitalize(), "Quantity": v}
                for k, v in inv['region_summary'].items()
            ])
            st.dataframe(df_region, use_container_width=True, hide_index=True)
            st.bar_chart(df_region.set_index("Region"))
            export_dataframe(df_region, "inventory_by_region")
        else:
            render_empty_state("No regional data available.", "🌍")

    with col2:
        st.markdown("#### 🏷️ Inventory by Category")
        if inv.get('inventory_summary'):
            df_category = pd.DataFrame([
                {"Category": k, "Quantity": v}
                for k, v in inv['inventory_summary'].items()
            ])
            st.dataframe(df_category, use_container_width=True, hide_index=True)
            st.bar_chart(df_category.set_index("Category"))
            export_dataframe(df_category, "inventory_by_category")
        else:
            render_empty_state("No category data available.", "🏷️")

    st.markdown("---")

    st.markdown("#### ⚠️ Low Stock Items")

    if inv.get('low_stock_items'):
        low_stock_df = pd.DataFrame(inv['low_stock_items'])
        display_cols = ['sku', 'name', 'category', 'region', 'qty', 'reorder_threshold']
        available_cols = [col for col in display_cols if col in low_stock_df.columns]

        if available_cols:
            st.dataframe(low_stock_df[available_cols], use_container_width=True, hide_index=True)
            export_dataframe(low_stock_df[available_cols], "low_stock_items")
        else:
            render_empty_state("No low stock item details available.", "✅")
    else:
        render_success_banner("All items are adequately stocked!", "✅")

    st.markdown("---")

    st.markdown("#### 📈 Sales Trends (Last 30 days)")

    with st.spinner("Loading sales data..."):
        sales = get_sales_patterns_cached(days=30)

    if "error" in sales:
        render_error_banner(f"Failed to load sales data: {sales['error']}")
        return

    if not sales or sales.get('total_sales', 0) == 0:
        render_empty_state("No sales data available for the last 30 days.", "📈")
        return

    col1, col2, col3 = st.columns(3)
    with col1:
        st.metric("Total Sales", f"{sales.get('total_sales', 0):,} units")
    with col2:
        st.metric("Revenue", f"₹{sales.get('total_revenue', 0):,.2f}")
    with col3:
        st.metric("Avg Daily Sales", f"{sales.get('avg_daily_sales', 0):.1f} units")

    if sales.get('region_performance'):
        st.markdown("**Sales by Region:**")
        reg_df = pd.DataFrame([
            {"Region": k.capitalize(), "Revenue": v}
            for k, v in sales['region_performance'].items()
        ])
        st.bar_chart(reg_df.set_index("Region"))
        export_dataframe(reg_df, "sales_by_region")

    if sales.get('weather_impact'):
        st.markdown("**Weather Impact on Sales:**")
        weather_df = pd.DataFrame([
            {"Weather": k, "Units Sold": v}
            for k, v in sales['weather_impact'].items()
        ])
        st.dataframe(weather_df, use_container_width=True, hide_index=True)

    st.markdown("---")

    st.markdown("#### 🗺️ Regional Performance")

    col_filter1, col_filter2 = st.columns(2)
    with col_filter1:
        start_date = st.date_input("Start Date", value=datetime.now().replace(year=datetime.now().year - 1))
    with col_filter2:
        end_date = st.date_input("End Date", value=datetime.now())

    days_diff = (end_date - start_date).days

    with st.spinner("Loading regional performance..."):
        regional = get_regional_performance_cached(days=max(days_diff, 1))

    if "error" in regional:
        render_error_banner(f"Failed to load regional data: {regional['error']}")
        return

    if not regional or 'regions' not in regional:
        render_empty_state("No regional performance data available.", "🗺️")
        return

    col1, col2 = st.columns(2)
    with col1:
        st.metric("Best Region", regional.get('best_region', 'N/A').capitalize())
    with col2:
        st.metric("Total Revenue", f"₹{regional.get('total_revenue', 0):,.2f}")

    if regional.get('regions'):
        regional_df = pd.DataFrame(regional['regions'])
        st.dataframe(regional_df, use_container_width=True, hide_index=True)
        export_dataframe(regional_df, "regional_performance")



def render_ticket_manager():
    """Render ticket manager tab with actions and confirmations."""
    st.markdown("### 📝 Ticket Manager")

    with st.spinner("Loading ticket data..."):
        stats = get_ticket_stats_cached()

    if "error" in stats:
        render_error_banner(f"Failed to load ticket data: {stats['error']}")
        return

    col1, col2, col3 = st.columns(3)
    with col1:
        st.metric("Total Pending", stats.get('total_pending', 0))
    with col2:
        st.metric("Total Value", f"₹{stats.get('total_value', 0):,.0f}")
    with col3:
        high_priority = stats.get('by_priority', {}).get('high', 0)
        st.metric("High Priority", high_priority, delta=f"{high_priority} urgent" if high_priority > 0 else None, delta_color="inverse")

    if stats.get('by_priority'):
        st.markdown("**Priority Breakdown:**")
        col1, col2, col3 = st.columns(3)
        with col1:
            high = stats['by_priority'].get('high', 0)
            st.markdown(f"<div class='metric-card'>🔴 <strong>High:</strong> {high}</div>", unsafe_allow_html=True)
        with col2:
            med = stats['by_priority'].get('medium', 0)
            st.markdown(f"<div class='metric-card'>🟡 <strong>Medium:</strong> {med}</div>", unsafe_allow_html=True)
        with col3:
            low = stats['by_priority'].get('low', 0)
            st.markdown(f"<div class='metric-card'>🟢 <strong>Low:</strong> {low}</div>", unsafe_allow_html=True)

    st.markdown("---")

    st.markdown("#### 📋 Pending Tickets")

    with st.spinner("Loading tickets..."):
        tickets = get_pending_tickets()

    if tickets:
        tickets_df = pd.DataFrame(tickets)
        display_cols = ['id', 'sku', 'product_name', 'recommended_qty', 'vendor_name', 'priority', 'created_at']
        available_cols = [col for col in display_cols if col in tickets_df.columns]

        if available_cols:
            def highlight_priority(row):
                if row.get('priority') == 'high':
                    return ['background-color: #ffcccc'] * len(row)
                elif row.get('priority') == 'medium':
                    return ['background-color: #fff3cd'] * len(row)
                return [''] * len(row)

            st.dataframe(
                tickets_df[available_cols].style.apply(highlight_priority, axis=1),
                use_container_width=True,
                hide_index=True
            )
            export_dataframe(tickets_df[available_cols], "pending_tickets")
        else:
            render_empty_state("No ticket details available.", "📋")

        st.markdown("---")

        st.markdown("#### ✏️ Update Ticket Status")

        col1, col2, col3 = st.columns([2, 2, 1])

        with col1:
            ticket_options = {f"Ticket #{t['id']} - {t.get('sku', 'N/A')} ({t.get('priority', 'unknown')})": t['id'] for t in tickets}
            selected = st.selectbox("Select Ticket", options=list(ticket_options.keys()))
            ticket_id = ticket_options[selected] if selected else None

        with col2:
            new_status = st.selectbox("New Status", ["pending", "approved", "rejected", "completed"])

        with col3:
            st.markdown("<br>", unsafe_allow_html=True)
            if st.button("Update", use_container_width=True, disabled=not ticket_id):
                st.session_state.confirm_action = {
                    "type": "update_ticket",
                    "ticket_id": ticket_id,
                    "status": new_status
                }

        if st.session_state.confirm_action and st.session_state.confirm_action.get("type") == "update_ticket":
            action = st.session_state.confirm_action
            st.warning(f"⚠️ Are you sure you want to update Ticket #{action['ticket_id']} to '{action['status']}'?")
            col1, col2 = st.columns(2)
            with col1:
                if st.button("✅ Confirm", use_container_width=True):
                    with st.spinner("Updating ticket..."):
                        result = update_ticket_status(action['ticket_id'], action['status'])
                    if result.get('success'):
                        render_success_banner(result.get('message', 'Ticket updated successfully!'))
                        st.cache_data.clear()
                        st.session_state.confirm_action = None
                        st.rerun()
                    else:
                        render_error_banner(result.get('error', 'Failed to update ticket'))
            with col2:
                if st.button("❌ Cancel", use_container_width=True):
                    st.session_state.confirm_action = None
                    st.rerun()

    else:
        render_info_banner("No pending tickets. Great job! All items are properly stocked.")



def render_forecast_accuracy():
    """Render forecast accuracy tab with metrics and charts."""
    st.markdown("### 🎯 Forecast Accuracy Tracking")

    updater = get_forecast_updater()

    col1, col2 = st.columns([1, 3])

    with col1:
        if st.button("🔄 Update Forecasts", use_container_width=True):
            with st.spinner("Updating forecasts with actual data..."):
                result = updater.update_past_forecasts(days_back=30)
            if result.get('errors', 0) > 0:
                render_warning_banner(f"Updated {result.get('updated', 0)} forecasts with {result.get('errors', 0)} errors.")
            else:
                render_success_banner(f"Successfully updated {result.get('updated', 0)} forecasts!")
            st.cache_data.clear()
            st.rerun()

    with st.spinner("Loading forecast report..."):
        report = updater.get_forecast_accuracy_report()

    if not report:
        render_error_banner("Failed to load forecast report.")
        return

    overall = report.get('overall_stats', {}).get('overall', {})

    if not overall:
        render_empty_state("No forecast data available yet. Make recommendations to start tracking accuracy!", "🎯")
        return

    st.markdown("#### 📊 Overall Accuracy Metrics")
    col1, col2, col3, col4 = st.columns(4)

    total_forecasts = overall.get('total_forecasts', 0) or 0
    avg_accuracy = overall.get('avg_accuracy') or 0
    max_accuracy = overall.get('max_accuracy') or 0
    pending_updates = report.get('pending_updates', 0) or 0

    with col1:
        st.metric("Total Forecasts", total_forecasts)
    with col2:
        st.metric("Avg Accuracy", f"{avg_accuracy:.1f}%")
    with col3:
        st.metric("Best Accuracy", f"{max_accuracy:.1f}%")
    with col4:
        st.metric("Pending Updates", pending_updates)

    if total_forecasts > 0:
        st.markdown("#### 💡 Insights")
        if avg_accuracy >= 80:
            render_success_banner(f"Excellent forecast accuracy at {avg_accuracy:.1f}%! The system is performing well.")
        elif avg_accuracy >= 60:
            render_info_banner(f"Good forecast accuracy at {avg_accuracy:.1f}%. Room for improvement by refining weather-demand correlations.")
        else:
            render_warning_banner(f"Forecast accuracy is {avg_accuracy:.1f}%. Consider reviewing the prediction models and weather impact factors.")

    st.markdown("---")

    if report.get('accuracy_trend'):
        st.markdown("#### 📈 Accuracy Trend Over Time")
        trend_df = pd.DataFrame(report['accuracy_trend'])
        if not trend_df.empty:
            st.line_chart(trend_df.set_index('date')['avg_accuracy'])
            export_dataframe(trend_df, "accuracy_trend")
        else:
            render_empty_state("No trend data available yet.", "📈")

    if report.get('overall_stats', {}).get('by_sku'):
        st.markdown("#### 🏆 Top Products by Forecast Accuracy")

        sku_data = report['overall_stats']['by_sku']
        if sku_data:
            sku_df = pd.DataFrame(sku_data)
            if not sku_df.empty:
                display_df = sku_df.copy()
                display_df['avg_accuracy'] = display_df['avg_accuracy'].apply(lambda x: f"{x:.1f}%")
                display_df.columns = ['SKU', 'Forecast Count', 'Avg Accuracy']

                col1, col2 = st.columns([1, 1])
                with col1:
                    st.dataframe(display_df, use_container_width=True, hide_index=True)
                    export_dataframe(display_df, "accuracy_by_sku")

                with col2:
                    chart_df = pd.DataFrame(sku_data)
                    chart_df['avg_accuracy'] = chart_df['avg_accuracy'].astype(float)
                    st.bar_chart(chart_df.set_index('sku')['avg_accuracy'])

    st.markdown("---")

    if report.get('recent_forecasts'):
        st.markdown("#### 📋 Recent Forecast Results")

        recent_df = pd.DataFrame(report['recent_forecasts'])
        if not recent_df.empty:
            display_cols = ['sku', 'forecast_date', 'predicted_demand', 'actual_demand',
                          'predicted_weather', 'actual_weather', 'accuracy_score']
            available_cols = [col for col in display_cols if col in recent_df.columns]

            if available_cols:
                display_df = recent_df[available_cols].copy()
                if 'accuracy_score' in display_df.columns:
                    display_df['accuracy_score'] = display_df['accuracy_score'].apply(
                        lambda x: f"{x:.1f}%" if pd.notna(x) else "Pending"
                    )

                st.dataframe(display_df, use_container_width=True, hide_index=True)
                export_dataframe(display_df, "recent_forecasts")
    else:
        render_info_banner("No forecast data available yet. Make some recommendations to start tracking accuracy!", "📋")



def main():
    """Main application entry point."""
    init_session_state()
    render_sidebar()

    if not st.session_state.vector_index_initialized:
        try:
            from services.vector_store import clear_and_reindex
            with st.spinner("Initializing vector index..."):
                clear_and_reindex()
            st.session_state.vector_index_initialized = True
        except Exception as e:
            logger.warning(f"Failed to initialize vector index: {e}")

    tab1, tab2, tab3, tab4 = st.tabs([
        "💬 Chat Assistant",
        "📊 Data Explorer",
        "📝 Tickets",
        "🎯 Forecast Accuracy"
    ])

    with tab1:
        render_chat_interface()

    with tab2:
        render_data_explorer()

    with tab3:
        render_ticket_manager()

    with tab4:
        render_forecast_accuracy()


if __name__ == "__main__":
    main()
