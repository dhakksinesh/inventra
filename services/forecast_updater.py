"""Forecast updater - Updates forecasts with actual data for accuracy tracking."""

from typing import Dict, Any
from datetime import datetime, timedelta

from database.db_manager import query
from database.memory_manager import get_accuracy_stats, get_recent_forecasts, update_actual_data
from config.logger import get_logger

logger = get_logger(__name__)


class ForecastUpdater:
    """Updates forecasts with actual sales and weather data."""

    def __init__(self):
        pass

    def update_past_forecasts(self, days_back: int = 30) -> Dict[str, Any]:
        """
        Update forecasts with actual data for past predictions.

        Args:
            days_back: How many days back to look for forecasts

        Returns:
            Dict with update statistics
        """
        cutoff_date = (datetime.now() - timedelta(days=days_back)).strftime('%Y-%m-%d')

        pending_forecasts = query("""
            SELECT * FROM forecasts
            WHERE forecast_date >= ?
            AND forecast_date <= date('now')
            AND accuracy_score IS NULL
            ORDER BY forecast_date ASC
        """, (cutoff_date,))

        updated_count = 0
        errors = []

        for forecast in pending_forecasts:
            try:
                actual_sales = self._get_actual_sales(
                    sku=forecast['sku'],
                    forecast_date=forecast['forecast_date']
                )

                actual_weather = self._get_actual_weather(
                    forecast_date=forecast['forecast_date']
                )

                if actual_sales is not None:
                    update_actual_data(
                        forecast_id=forecast['id'],
                        actual_demand=actual_sales,
                        actual_weather=actual_weather or 'Unknown'
                    )
                    updated_count += 1
                    logger.info(f"Updated forecast #{forecast['id']} for SKU {forecast['sku']}")

            except Exception as e:
                error_msg = f"Failed to update forecast #{forecast['id']}: {e}"
                logger.error(error_msg)
                errors.append(error_msg)

        return {
            'total_pending': len(pending_forecasts),
            'updated': updated_count,
            'errors': len(errors),
            'error_messages': errors
        }

    def _get_actual_sales(self, sku: str, forecast_date: str) -> int:
        """
        Get actual sales quantity for a SKU on a specific date.

        Args:
            sku: Product SKU
            forecast_date: Date to check (YYYY-MM-DD)

        Returns:
            Total quantity sold or None if no data
        """
        date_obj = datetime.strptime(forecast_date, '%Y-%m-%d')
        start_date = (date_obj - timedelta(days=3)).strftime('%Y-%m-%d')
        end_date = (date_obj + timedelta(days=3)).strftime('%Y-%m-%d')

        result = query("""
            SELECT SUM(qty) as total_qty
            FROM sales
            WHERE sku = ?
            AND date BETWEEN ? AND ?
        """, (sku, start_date, end_date))

        if result and result[0]['total_qty'] is not None:
            return int(result[0]['total_qty'])

        return None

    def _get_actual_weather(self, forecast_date: str) -> str:
        """
        Get actual weather condition for a specific date.

        Args:
            forecast_date: Date to check (YYYY-MM-DD)

        Returns:
            Weather condition or None
        """
        date_obj = datetime.strptime(forecast_date, '%Y-%m-%d')
        start_date = (date_obj - timedelta(days=1)).strftime('%Y-%m-%d')
        end_date = (date_obj + timedelta(days=1)).strftime('%Y-%m-%d')

        result = query("""
            SELECT weather_condition, COUNT(*) as cnt
            FROM sales
            WHERE date BETWEEN ? AND ?
            GROUP BY weather_condition
            ORDER BY cnt DESC
            LIMIT 1
        """, (start_date, end_date))

        if result and result[0]['weather_condition']:
            return result[0]['weather_condition']

        return 'Unknown'

    def get_forecast_accuracy_report(self) -> Dict[str, Any]:
        """
        Generate comprehensive forecast accuracy report.

        Returns:
            Dict with accuracy metrics and insights
        """
        stats = get_accuracy_stats()

        recent = get_recent_forecasts(limit=10, include_pending=False)

        pending = get_recent_forecasts(limit=20, include_pending=True)
        pending_count = sum(1 for f in pending if f['accuracy_score'] is None)

        accuracy_by_date = query("""
            SELECT
                DATE(forecast_date) as date,
                AVG(accuracy_score) as avg_accuracy,
                COUNT(*) as forecast_count
            FROM forecasts
            WHERE accuracy_score IS NOT NULL
            GROUP BY DATE(forecast_date)
            ORDER BY date DESC
            LIMIT 30
        """)

        return {
            'overall_stats': stats,
            'recent_forecasts': recent,
            'pending_updates': pending_count,
            'accuracy_trend': accuracy_by_date,
            'total_forecasts': stats.get('total_forecasts', 0),
            'avg_accuracy': stats.get('avg_accuracy', 0)
        }



