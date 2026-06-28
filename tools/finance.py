"""Financial calculations helper."""

from typing import Dict, Any, List
import pandas as pd
from datetime import datetime, timedelta

from database.db_manager import to_dataframe, query as db_query


def get_financial_summary(region: str = None, days: int = 365) -> Dict[str, Any]:
    """Get financial summary. Defaults to 365 days to handle historical data."""
    cutoff_date = (datetime.now() - timedelta(days=days)).strftime('%Y-%m-%d')

    query = "SELECT * FROM finance WHERE date >= ?"
    params = [cutoff_date]

    if region:
        query += " AND region = ?"
        params.append(region.capitalize())

    df = to_dataframe(query, tuple(params))

    if df.empty:
        query = "SELECT * FROM finance"
        params = []
        if region:
            query += " WHERE region = ?"
            params.append(region.capitalize())
        df = to_dataframe(query, tuple(params) if params else ())

    if df.empty:
        return {'error': 'No finance data found'}

    total_sales = df[df['type'] == 'sale']['amount'].sum()
    total_purchases = df[df['type'] == 'purchase']['amount'].sum()
    net_profit = total_sales - total_purchases

    return {
        'total_sales': float(total_sales),
        'total_purchases': float(total_purchases),
        'net_profit': float(net_profit),
        'transaction_count': len(df),
        'avg_transaction_value': float(df['amount'].mean()) if len(df) > 0 else 0,
        'period': f'last {days} days'
    }


def calculate_profit_margin(sales: float, purchases: float) -> float:
    """Calculate profit margin percentage."""
    if sales == 0:
        return 0.0
    return ((sales - purchases) / sales) * 100


def calculate_weather_adjusted_budget(
    region: str = None,
    days: int = 30,
    weather_forecast: Dict[str, Any] = None
) -> Dict[str, Any]:
    """Calculate weather-adjusted budget impact.

    Args:
        region: Optional region filter
        days: Forecast period
        weather_forecast: Weather data dict with temperature, rainfall, condition

    Returns:
        Budget impact analysis
    """
    base_summary = get_financial_summary(region=region, days=days)

    if 'error' in base_summary:
        return base_summary

    adjustments = {
        'temperature_factor': 1.0,
        'rainfall_factor': 1.0,
        'expected_demand_change': 0.0
    }

    if weather_forecast:
        temp = weather_forecast.get('temperature', 25)
        rainfall = weather_forecast.get('rainfall', 0)
        condition = weather_forecast.get('condition', '').lower()

        if temp > 35:
            adjustments['temperature_factor'] = 1.15
            adjustments['expected_demand_change'] = 12.0
        elif temp > 30:
            adjustments['temperature_factor'] = 1.08
            adjustments['expected_demand_change'] = 6.0
        elif temp < 15:
            adjustments['temperature_factor'] = 0.85
            adjustments['expected_demand_change'] = -8.0

        if rainfall > 50:
            adjustments['rainfall_factor'] = 0.90
            adjustments['expected_demand_change'] -= 5.0
        elif rainfall > 20:
            adjustments['rainfall_factor'] = 0.95
            adjustments['expected_demand_change'] -= 2.0

        if 'storm' in condition or 'cyclone' in condition:
            adjustments['expected_demand_change'] = -15.0
        elif 'clear' in condition or 'sunny' in condition:
            adjustments['expected_demand_change'] += 3.0

    combined_factor = adjustments['temperature_factor'] * adjustments['rainfall_factor']
    adjusted_sales = base_summary.get('total_sales', 0) * combined_factor
    adjustment_amount = adjusted_sales - base_summary.get('total_sales', 0)

    return {
        'base_summary': base_summary,
        'weather_adjustments': adjustments,
        'combined_factor': combined_factor,
        'adjusted_sales_estimate': adjusted_sales,
        'adjustment_amount': adjustment_amount,
        'adjustment_percentage': adjustments['expected_demand_change'],
        'period': f'next {days} days'
    }


def get_transactions_by_sku(sku: str, days: int = 30) -> List[Dict[str, Any]]:
    """Get transactions for a specific SKU."""
    cutoff_date = (datetime.now() - timedelta(days=days)).strftime('%Y-%m-%d')

    sql = """
        SELECT * FROM finance
        WHERE sku = ? AND date >= ?
        ORDER BY date DESC
    """
    return db_query(sql, (sku, cutoff_date))


def get_revenue_by_region(days: int = 30) -> Dict[str, float]:
    """Get revenue breakdown by region."""
    cutoff_date = (datetime.now() - timedelta(days=days)).strftime('%Y-%m-%d')

    sql = """
        SELECT region, SUM(amount) as total_revenue
        FROM finance
        WHERE type = 'sale' AND date >= ?
        GROUP BY region
        ORDER BY total_revenue DESC
    """
    results = db_query(sql, (cutoff_date,))
    return {r['region']: float(r['total_revenue']) for r in results}


def get_top_revenue_products(limit: int = 10, days: int = 30) -> List[Dict[str, Any]]:
    """
    Get top revenue-generating products.

    Args:
        limit: Number of products to return
        days: Number of days to analyze

    Returns:
        List of products with revenue
    """
    cutoff_date = (datetime.now() - timedelta(days=days)).strftime('%Y-%m-%d')

    sql = """
        SELECT
            f.sku,
            i.name,
            i.category,
            SUM(f.amount) as total_revenue,
            COUNT(*) as transaction_count
        FROM finance f
        LEFT JOIN inventory i ON f.sku = i.sku
        WHERE f.type = 'sale' AND f.date >= ?
        GROUP BY f.sku, i.name, i.category
        ORDER BY total_revenue DESC
        LIMIT ?
    """
    return db_query(sql, (cutoff_date, limit))
