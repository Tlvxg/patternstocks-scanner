"""
Pattern Performance Tracker

Monitors pending pattern detections and updates their outcomes based on price movements.
Tracks whether the expected behavior played out, calculates movement accuracy,
and generates performance reports.

Note: This tracks pattern ACCURACY, not trading P&L. We measure whether
patterns behaved as expected (bullish patterns went up, bearish went down).
"""

import logging
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional
import yfinance as yf

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from database.client import (
    get_pending_strategy_alerts,
    update_strategy_alert_outcome,
    get_strategy_performance,
    get_pattern_types,
    log_system_event,
    supabase_client,
)

logger = logging.getLogger(__name__)


class PerformanceTracker:
    """
    Tracks pattern detection accuracy and updates outcomes.

    Features:
    - Monitors pending patterns for validation
    - Calculates if expected direction played out
    - Tracks max favorable/adverse moves
    - Generates accuracy reports by pattern type
    - Expires old patterns after monitoring period
    """

    def __init__(self, max_holding_days: int = 30):
        """
        Initialize performance tracker.

        Args:
            max_holding_days: Maximum days to track an alert before expiring
        """
        self.max_holding_days = max_holding_days
        self.pattern_types = {}
        self._load_pattern_types()

    def _load_pattern_types(self) -> None:
        """Load pattern types for reference."""
        try:
            patterns = get_pattern_types(active_only=False)
            self.pattern_types = {p['id']: p for p in patterns}
            logger.info(f"Loaded {len(self.pattern_types)} pattern types")
        except Exception as e:
            logger.error(f"Failed to load pattern types: {e}")

    def get_current_price(self, symbol: str) -> Optional[float]:
        """
        Get current price for a stock.

        Args:
            symbol: Stock symbol

        Returns:
            Current price or None if failed
        """
        try:
            ticker = yf.Ticker(symbol)
            data = ticker.history(period='1d')
            if not data.empty:
                return float(data['Close'].iloc[-1])
            return None
        except Exception as e:
            logger.error(f"Failed to get price for {symbol}: {e}")
            return None

    def get_price_range(self, symbol: str, start_date: datetime) -> Dict[str, float]:
        """
        Get price range (high/low) since a specific date.

        Args:
            symbol: Stock symbol
            start_date: Start date for range

        Returns:
            Dict with 'high', 'low', 'current' prices
        """
        try:
            ticker = yf.Ticker(symbol)
            data = ticker.history(start=start_date.strftime('%Y-%m-%d'))

            if data.empty:
                return {}

            return {
                'high': float(data['High'].max()),
                'low': float(data['Low'].min()),
                'current': float(data['Close'].iloc[-1])
            }
        except Exception as e:
            logger.error(f"Failed to get price range for {symbol}: {e}")
            return {}

    def check_alert_outcome(self, alert: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Check if a pattern's expected behavior played out.

        Args:
            alert: Pattern detection record

        Returns:
            Outcome dict if resolved, None if still pending
        """
        try:
            symbol = alert.get('stocks', {}).get('symbol')
            if not symbol:
                return None

            price_at_detection = alert.get('price_at_detection') or alert.get('entry_price')
            detected_at = datetime.fromisoformat(alert['detected_at'].replace('Z', '+00:00'))

            # Handle both old (signal_type: BUY/SELL) and new (expected_direction: bullish/bearish) formats
            expected_direction = alert.get('expected_direction')
            if not expected_direction:
                # Convert old format
                signal_type = alert.get('signal_type', '')
                if signal_type == 'BUY':
                    expected_direction = 'bullish'
                elif signal_type == 'SELL':
                    expected_direction = 'bearish'
                else:
                    expected_direction = 'neutral'

            # Get price range since detection
            price_data = self.get_price_range(symbol, detected_at)
            if not price_data:
                return None

            current_price = price_data['current']
            high_price = price_data['high']
            low_price = price_data['low']

            # Calculate max moves (always relative to detection price)
            if price_at_detection:
                max_up_move = ((high_price - price_at_detection) / price_at_detection) * 100
                max_down_move = ((low_price - price_at_detection) / price_at_detection) * 100
                current_move = ((current_price - price_at_detection) / price_at_detection) * 100
            else:
                max_up_move = None
                max_down_move = None
                current_move = None

            # For bullish patterns: max favorable is max up, max adverse is max down
            # For bearish patterns: max favorable is max down (absolute), max adverse is max up
            if expected_direction == 'bullish':
                max_favorable = max_up_move
                max_adverse = max_down_move
            else:  # bearish
                max_favorable = abs(max_down_move) if max_down_move else None
                max_adverse = max_up_move

            # Check if pattern validated (significant move in expected direction)
            validation_threshold = 3.0  # 3% move to consider validated

            if expected_direction == 'bullish' and max_up_move and max_up_move >= validation_threshold:
                return {
                    'outcome': 'validated',  # Pattern played out as expected
                    'exit_price': high_price,
                    'movement_percent': max_up_move,
                    'max_favorable_move': max_favorable,
                    'max_adverse_move': max_adverse,
                    'actual_direction': 'bullish'
                }
            elif expected_direction == 'bearish' and max_down_move and abs(max_down_move) >= validation_threshold:
                return {
                    'outcome': 'validated',
                    'exit_price': low_price,
                    'movement_percent': abs(max_down_move),
                    'max_favorable_move': max_favorable,
                    'max_adverse_move': max_adverse,
                    'actual_direction': 'bearish'
                }

            # Check if invalidated (significant move OPPOSITE to expected)
            if expected_direction == 'bullish' and max_down_move and abs(max_down_move) >= validation_threshold:
                return {
                    'outcome': 'invalidated',  # Pattern failed
                    'exit_price': low_price,
                    'movement_percent': max_down_move,
                    'max_favorable_move': max_favorable,
                    'max_adverse_move': max_adverse,
                    'actual_direction': 'bearish'
                }
            elif expected_direction == 'bearish' and max_up_move and max_up_move >= validation_threshold:
                return {
                    'outcome': 'invalidated',
                    'exit_price': high_price,
                    'movement_percent': max_up_move,
                    'max_favorable_move': max_favorable,
                    'max_adverse_move': max_adverse,
                    'actual_direction': 'bullish'
                }

            # Check if expired (max monitoring period reached)
            days_held = (datetime.utcnow().replace(tzinfo=detected_at.tzinfo) - detected_at).days
            if days_held >= self.max_holding_days:
                # Determine if partial success (some move in right direction)
                if expected_direction == 'bullish':
                    actual_direction = 'bullish' if current_move and current_move > 0 else 'bearish'
                else:
                    actual_direction = 'bearish' if current_move and current_move < 0 else 'bullish'

                return {
                    'outcome': 'expired',
                    'exit_price': current_price,
                    'movement_percent': current_move,
                    'max_favorable_move': max_favorable,
                    'max_adverse_move': max_adverse,
                    'actual_direction': actual_direction
                }

            return None  # Still monitoring

        except Exception as e:
            logger.error(f"Error checking pattern outcome: {e}")
            return None

    def update_pending_alerts(self) -> Dict[str, Any]:
        """
        Check all pending pattern detections and update their outcomes.

        Returns:
            Dict with update statistics
        """
        stats = {
            'checked': 0,
            'validated': 0,  # Pattern played out as expected
            'invalidated': 0,  # Pattern failed
            'expired': 0,  # No significant move
            'still_monitoring': 0,
            'errors': 0
        }

        try:
            pending_alerts = get_pending_strategy_alerts(days=self.max_holding_days)
            stats['checked'] = len(pending_alerts)

            logger.info(f"Checking {len(pending_alerts)} pending patterns...")

            for alert in pending_alerts:
                try:
                    outcome = self.check_alert_outcome(alert)

                    if outcome:
                        success = update_strategy_alert_outcome(
                            alert_id=alert['id'],
                            outcome=outcome['outcome'],
                            exit_price=outcome['exit_price'],
                            pnl_percent=outcome.get('movement_percent'),  # Use movement instead of P&L
                            max_favorable_move=outcome.get('max_favorable_move'),
                            max_adverse_move=outcome.get('max_adverse_move')
                        )

                        if success:
                            stats[outcome['outcome']] = stats.get(outcome['outcome'], 0) + 1
                            symbol = alert.get('stocks', {}).get('symbol', 'N/A')
                            move = outcome.get('movement_percent', 'N/A')
                            logger.info(f"Pattern resolved: {symbol} -> {outcome['outcome']} (Move: {move}%)")
                        else:
                            stats['errors'] += 1
                    else:
                        stats['still_monitoring'] += 1

                except Exception as e:
                    logger.error(f"Error processing pattern {alert.get('id')}: {e}")
                    stats['errors'] += 1

            # Log results
            log_system_event(
                level='INFO',
                component='performance_tracker',
                message=f"Pattern validation check completed",
                metadata=stats
            )

            logger.info(f"Pattern check complete: {stats}")
            return stats

        except Exception as e:
            logger.error(f"Failed to update pending patterns: {e}")
            return stats

    def generate_performance_report(self, days: int = 30) -> Dict[str, Any]:
        """
        Generate comprehensive performance report.

        Args:
            days: Number of days to analyze

        Returns:
            Performance report dict
        """
        try:
            report = {
                'generated_at': datetime.utcnow().isoformat(),
                'period_days': days,
                'overall': get_strategy_performance(days=days),
                'by_pattern': {}
            }

            # Get performance by pattern type
            for pattern_id, pattern in self.pattern_types.items():
                perf = get_strategy_performance(pattern_type_id=pattern_id, days=days)
                if perf.get('total_signals', 0) > 0:
                    report['by_pattern'][pattern['name']] = perf

            # Calculate summary metrics
            overall = report['overall']
            report['summary'] = {
                'total_signals': overall.get('total_signals', 0),
                'win_rate': overall.get('win_rate'),
                'avg_pnl': overall.get('avg_pnl_percent'),
                'best_pattern': None,
                'worst_pattern': None
            }

            # Find best/worst patterns
            if report['by_pattern']:
                by_win_rate = [(name, perf.get('win_rate', 0) or 0)
                               for name, perf in report['by_pattern'].items()
                               if perf.get('win_rate') is not None]
                if by_win_rate:
                    by_win_rate.sort(key=lambda x: x[1], reverse=True)
                    report['summary']['best_pattern'] = by_win_rate[0][0]
                    report['summary']['worst_pattern'] = by_win_rate[-1][0]

            return report

        except Exception as e:
            logger.error(f"Failed to generate performance report: {e}")
            return {}

    def get_pattern_leaderboard(self, days: int = 30) -> List[Dict[str, Any]]:
        """
        Get pattern leaderboard sorted by win rate.

        Args:
            days: Number of days to analyze

        Returns:
            List of patterns sorted by performance
        """
        try:
            leaderboard = []

            for pattern_id, pattern in self.pattern_types.items():
                perf = get_strategy_performance(pattern_type_id=pattern_id, days=days)

                if perf.get('total_signals', 0) > 0:
                    leaderboard.append({
                        'pattern_name': pattern['name'],
                        'category': pattern.get('category'),
                        'total_signals': perf.get('total_signals', 0),
                        'win_rate': perf.get('win_rate'),
                        'avg_pnl': perf.get('avg_pnl_percent'),
                        'best_trade': perf.get('best_trade'),
                        'worst_trade': perf.get('worst_trade'),
                        'avg_confidence': perf.get('avg_confidence')
                    })

            # Sort by win rate (handle None values)
            leaderboard.sort(key=lambda x: x.get('win_rate') or 0, reverse=True)

            return leaderboard

        except Exception as e:
            logger.error(f"Failed to get pattern leaderboard: {e}")
            return []

    def save_daily_performance_snapshot(self) -> bool:
        """
        Save daily performance snapshot to database.

        Returns:
            True if successful
        """
        try:
            today = datetime.utcnow().date()

            # Calculate performance for each pattern
            for pattern_id, pattern in self.pattern_types.items():
                perf = get_strategy_performance(pattern_type_id=pattern_id, days=1)

                if perf.get('total_signals', 0) > 0:
                    # Save to strategy_performance table
                    data = {
                        'pattern_type_id': pattern_id,
                        'period_type': 'daily',
                        'period_start': today.isoformat(),
                        'period_end': today.isoformat(),
                        'total_signals': perf.get('total_signals', 0),
                        'buy_signals': perf.get('buy_signals', 0),
                        'sell_signals': perf.get('sell_signals', 0),
                        'targets_hit': perf.get('targets_hit', 0),
                        'stops_hit': perf.get('stops_hit', 0),
                        'pending': perf.get('pending', 0),
                        'win_rate': perf.get('win_rate'),
                        'avg_pnl_percent': perf.get('avg_pnl_percent'),
                        'best_trade_pnl': perf.get('best_trade'),
                        'worst_trade_pnl': perf.get('worst_trade'),
                        'avg_confidence': perf.get('avg_confidence')
                    }

                    supabase_client.table('strategy_performance').upsert(
                        data,
                        on_conflict='pattern_type_id,period_type,period_start'
                    ).execute()

            logger.info(f"Saved daily performance snapshot for {today}")
            return True

        except Exception as e:
            logger.error(f"Failed to save performance snapshot: {e}")
            return False


def run_performance_check():
    """Run a single performance check (for cron job)."""
    tracker = PerformanceTracker()
    return tracker.update_pending_alerts()


def generate_daily_report() -> Dict[str, Any]:
    """Generate daily performance report."""
    tracker = PerformanceTracker()
    tracker.save_daily_performance_snapshot()
    return tracker.generate_performance_report(days=1)


def generate_weekly_report() -> Dict[str, Any]:
    """Generate weekly performance report."""
    tracker = PerformanceTracker()
    return tracker.generate_performance_report(days=7)


def generate_monthly_report() -> Dict[str, Any]:
    """Generate monthly performance report."""
    tracker = PerformanceTracker()
    return tracker.generate_performance_report(days=30)


if __name__ == '__main__':
    # Test run
    logging.basicConfig(level=logging.INFO)

    tracker = PerformanceTracker()

    print("\n=== Checking Pending Alerts ===")
    stats = tracker.update_pending_alerts()
    print(f"Results: {stats}")

    print("\n=== Performance Report (30 days) ===")
    report = tracker.generate_performance_report(days=30)
    print(f"Overall: {report.get('overall', {})}")

    print("\n=== Pattern Leaderboard ===")
    leaderboard = tracker.get_pattern_leaderboard(days=30)
    for i, pattern in enumerate(leaderboard[:5], 1):
        print(f"{i}. {pattern['pattern_name']}: {pattern.get('win_rate', 'N/A')}% win rate")
