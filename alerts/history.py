"""
Alert History - Track sent alerts to avoid duplicates

DEPRECATED: This module uses SQLite which is being replaced by Supabase.
For production, use the Supabase database via database/client.py functions:
    - record_pattern_detection()
    - create_alert()
    - get_user_alerts()

This module is kept for backward compatibility with run_alerts.py.
For production, use run_bot.py instead.
"""

import warnings
import sqlite3
import logging

# Issue deprecation warning on import
warnings.warn(
    "alerts.history.AlertHistory is deprecated. "
    "Use Supabase via database/client.py for production. "
    "See run_bot.py for the production entry point.",
    DeprecationWarning,
    stacklevel=2
)
from pathlib import Path
from datetime import datetime, date
from typing import List, Optional

logger = logging.getLogger(__name__)

# Default database path
DEFAULT_DB_PATH = Path(__file__).parent.parent / 'data' / 'alert_history.db'


class AlertHistory:
    """
    Tracks sent alerts to avoid sending duplicates.

    Stores alerts in SQLite database with deduplication by
    (symbol, strategy, signal, date).
    """

    def __init__(self, db_path: str = None):
        """
        Initialize alert history.

        Args:
            db_path: Path to SQLite database (default: data/alert_history.db)
        """
        self.db_path = db_path or str(DEFAULT_DB_PATH)

        # Ensure directory exists
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)

        self._init_db()
        logger.info(f"AlertHistory initialized: {self.db_path}")

    def _init_db(self):
        """Create database tables if they don't exist."""
        conn = sqlite3.connect(self.db_path)
        try:
            conn.execute('''
                CREATE TABLE IF NOT EXISTS alerts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    symbol TEXT NOT NULL,
                    strategy TEXT NOT NULL,
                    signal TEXT NOT NULL,
                    confidence TEXT,
                    robustness REAL,
                    price REAL,
                    sent_date TEXT,
                    sent_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')

            # Create unique index on symbol, strategy, signal, date
            conn.execute('''
                CREATE UNIQUE INDEX IF NOT EXISTS idx_alerts_unique
                ON alerts(symbol, strategy, signal, sent_date)
            ''')

            conn.execute('''
                CREATE INDEX IF NOT EXISTS idx_alerts_date
                ON alerts(DATE(sent_at))
            ''')

            conn.execute('''
                CREATE INDEX IF NOT EXISTS idx_alerts_symbol
                ON alerts(symbol)
            ''')

            conn.commit()
        finally:
            conn.close()

    def is_duplicate(self, alert) -> bool:
        """
        Check if same alert was already sent today.

        Args:
            alert: Alert object

        Returns:
            True if duplicate exists
        """
        today = date.today().isoformat()
        conn = sqlite3.connect(self.db_path)
        try:
            cursor = conn.execute('''
                SELECT 1 FROM alerts
                WHERE symbol = ?
                  AND strategy = ?
                  AND signal = ?
                  AND sent_date = ?
                LIMIT 1
            ''', (alert.symbol, alert.strategy, alert.signal, today))

            return cursor.fetchone() is not None
        finally:
            conn.close()

    def record(self, alert) -> bool:
        """
        Record a sent alert.

        Args:
            alert: Alert object

        Returns:
            True if recorded successfully
        """
        today = date.today().isoformat()
        conn = sqlite3.connect(self.db_path)
        try:
            conn.execute('''
                INSERT OR IGNORE INTO alerts
                (symbol, strategy, signal, confidence, robustness, price, sent_date, sent_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                alert.symbol,
                alert.strategy,
                alert.signal,
                alert.confidence,
                alert.robustness,
                alert.price,
                today,
                alert.timestamp
            ))
            conn.commit()
            logger.debug(f"Recorded alert: {alert.symbol} - {alert.signal}")
            return True
        except Exception as e:
            logger.error(f"Failed to record alert: {e}")
            return False
        finally:
            conn.close()

    def get_today_alerts(self) -> List[dict]:
        """Get all alerts sent today."""
        today = date.today().isoformat()
        conn = sqlite3.connect(self.db_path)
        try:
            cursor = conn.execute('''
                SELECT symbol, strategy, signal, confidence, robustness, price, sent_at
                FROM alerts
                WHERE sent_date = ?
                ORDER BY sent_at DESC
            ''', (today,))

            results = []
            for row in cursor.fetchall():
                results.append({
                    'symbol': row[0],
                    'strategy': row[1],
                    'signal': row[2],
                    'confidence': row[3],
                    'robustness': row[4],
                    'price': row[5],
                    'sent_at': row[6],
                })
            return results
        finally:
            conn.close()

    def get_alerts_for_symbol(self, symbol: str, days: int = 30) -> List[dict]:
        """Get alerts for a symbol in the last N days."""
        conn = sqlite3.connect(self.db_path)
        try:
            cursor = conn.execute('''
                SELECT symbol, strategy, signal, confidence, robustness, price, sent_at
                FROM alerts
                WHERE symbol = ?
                  AND sent_at >= DATE('now', 'localtime', ?)
                ORDER BY sent_at DESC
            ''', (symbol, f'-{days} days'))

            results = []
            for row in cursor.fetchall():
                results.append({
                    'symbol': row[0],
                    'strategy': row[1],
                    'signal': row[2],
                    'confidence': row[3],
                    'robustness': row[4],
                    'price': row[5],
                    'sent_at': row[6],
                })
            return results
        finally:
            conn.close()

    def get_stats(self) -> dict:
        """Get alert statistics."""
        conn = sqlite3.connect(self.db_path)
        try:
            cursor = conn.execute('''
                SELECT
                    COUNT(*) as total,
                    COUNT(DISTINCT symbol) as symbols,
                    COUNT(DISTINCT DATE(sent_at)) as days
                FROM alerts
            ''')
            row = cursor.fetchone()

            return {
                'total_alerts': row[0],
                'unique_symbols': row[1],
                'active_days': row[2],
            }
        finally:
            conn.close()

    def clear_old(self, days: int = 90):
        """Delete alerts older than N days."""
        conn = sqlite3.connect(self.db_path)
        try:
            cursor = conn.execute('''
                DELETE FROM alerts
                WHERE sent_at < DATE('now', 'localtime', ?)
            ''', (f'-{days} days',))
            conn.commit()
            logger.info(f"Deleted {cursor.rowcount} old alerts")
        finally:
            conn.close()
