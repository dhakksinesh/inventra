"""Shared database query functions to eliminate circular imports.

This module holds inventory-retrieval logic that is needed by both
``services/data_pipeline.py`` and ``agents/report_agent.py``.  Placing
the shared code here breaks the circular dependency that previously
forced a lazy import inside ``data_pipeline.get_context_for_decision``,
which caused import-time side effects and made testing difficult.
"""

from typing import Dict, Any, Optional

from database.db_manager import to_dataframe


def get_inventory_status(region: Optional[str] = None) -> Dict[str, Any]:
    """Get current inventory status with low-stock alerts.

    Shared implementation used by both report_agent and data_pipeline.

    Args:
        region: Optional region filter (north, south, east, west, central)

    Returns:
        Dictionary containing inventory statistics and low-stock items
    """
    sql = "SELECT * FROM inventory"
    params = None

    if region:
        sql += " WHERE region = ?"
        params = (region.capitalize(),)

    df = to_dataframe(sql, params)

    low_stock = df[df['qty'] <= df['reorder_threshold']]

    inventory_summary = df.groupby('category')['qty'].sum().to_dict()
    region_summary = df.groupby('region')['qty'].sum().to_dict()

    return {
        'total_items': len(df),
        'low_stock_count': len(low_stock),
        'low_stock_items': low_stock.to_dict('records'),
        'inventory_summary': inventory_summary,
        'region_summary': region_summary
    }
