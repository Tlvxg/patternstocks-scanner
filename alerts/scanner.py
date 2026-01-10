"""
Alert Scanner - Detects patterns using AdaptiveStrategySelector

Scans symbols for pattern detections on the latest candle.
Includes VaR calculation for risk assessment.

Note: This is pattern DETECTION, not trading signals. We detect patterns
and track their expected behavior (bullish/bearish direction) without
providing trading recommendations.
"""

import logging
from dataclasses import dataclass, field
from datetime import datetime
from typing import List, Optional, Dict, Any

from framework.adaptive_selector import AdaptiveStrategySelector
from framework.data_loader import DataLoader
from framework.var_calculator import calculate_risk_metrics_for_symbol
from framework.market_calendar import get_market_calendar
from strategies.ported.head_and_shoulders import HeadAndShouldersStrategy, InverseHeadAndShouldersStrategy
from strategies.ported.double_top_bottom import DoubleTopStrategy, DoubleBottomStrategy
from strategies.ported.doji_hammer import DojiStrategy, HammerStrategy
from strategies.ported.engulfing import BullishEngulfingStrategy, BearishEngulfingStrategy
from strategies.ported.volume_patterns import VolumeSpikeStrategy, VolumeBreakoutStrategy
from strategies.ported.triangle_flag import TriangleFlagStrategy, InverseTriangleFlagStrategy
from strategies.ported.bull_flag import BullFlagStrategy, BearFlagStrategy
from strategies.ported.cup_handle import CupAndHandleStrategy
import config

logger = logging.getLogger(__name__)

# Strategy registry - All 14 strategies
STRATEGIES = {
    'head_and_shoulders': HeadAndShouldersStrategy(),
    'inverse_head_and_shoulders': InverseHeadAndShouldersStrategy(),
    'double_top': DoubleTopStrategy(),
    'double_bottom': DoubleBottomStrategy(),
    'doji': DojiStrategy(),
    'hammer': HammerStrategy(),
    'bullish_engulfing': BullishEngulfingStrategy(),
    'bearish_engulfing': BearishEngulfingStrategy(),
    'volume_spike': VolumeSpikeStrategy(),
    'volume_breakout': VolumeBreakoutStrategy(),
    'triangle_flag': TriangleFlagStrategy(),
    'inverse_triangle_flag': InverseTriangleFlagStrategy(),
    'bull_flag': BullFlagStrategy(),
    'bear_flag': BearFlagStrategy(),
    'cup_and_handle': CupAndHandleStrategy(),
}


@dataclass
class Alert:
    """A pattern detection alert with expected behavior"""
    symbol: str
    pattern_name: str  # Was 'strategy'
    expected_direction: str  # 'bullish' or 'bearish' (NOT BUY/SELL)
    confidence: float  # 0.0 to 1.0
    robustness: float  # 0.0 to 1.0
    price: float
    timestamp: datetime
    var_95: Optional[float] = None  # 95% Value at Risk for context
    typical_move_min: Optional[float] = None  # Expected min move %
    typical_move_max: Optional[float] = None  # Expected max move %
    typical_days: Optional[int] = None  # Typical time to play out
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict:
        return {
            'symbol': self.symbol,
            'pattern_name': self.pattern_name,
            'expected_direction': self.expected_direction,
            'confidence': self.confidence,
            'robustness': self.robustness,
            'price': self.price,
            'var_95': self.var_95,
            'typical_move_min': self.typical_move_min,
            'typical_move_max': self.typical_move_max,
            'typical_days': self.typical_days,
            'timestamp': self.timestamp.isoformat(),
            'metadata': self.metadata,
        }


class AlertScanner:
    """
    Scans symbols for pattern detections.

    Uses AdaptiveStrategySelector to find the best strategy for each symbol,
    then checks if there's a pattern detected on the latest candle.
    """

    def __init__(self, symbols: List[str] = None):
        """
        Initialize scanner.

        Args:
            symbols: List of symbols to scan (default: config.DEFAULT_WATCHLIST)
        """
        self.symbols = symbols or config.DEFAULT_WATCHLIST
        self.selector = AdaptiveStrategySelector()
        self.data_loader = DataLoader()
        logger.info(f"AlertScanner initialized with {len(self.symbols)} symbols")

    def scan_all(self) -> List[Alert]:
        """
        Scan all symbols for pattern detections.

        Returns:
            List of Alert objects for symbols with detected patterns
        """
        alerts = []

        for symbol in self.symbols:
            try:
                alert = self._scan_symbol(symbol)
                if alert:
                    alerts.append(alert)
                    logger.info(f"Pattern: {symbol} - {alert.expected_direction} ({alert.pattern_name})")
            except Exception as e:
                logger.warning(f"Failed to scan {symbol}: {e}")

        logger.info(f"Scan complete: {len(alerts)} patterns detected from {len(self.symbols)} symbols")
        return alerts

    def _scan_symbol(self, symbol: str) -> Optional[Alert]:
        """
        Scan a single symbol for pattern detections.

        Args:
            symbol: Stock symbol to scan

        Returns:
            Alert if pattern detected, None otherwise
        """
        # Get robust recommendation
        rec = self.selector.get_robust_recommendation(symbol)

        # Only proceed if confidence is high or medium
        if rec['confidence'] not in ['high', 'medium']:
            logger.debug(f"{symbol}: Skipped (confidence: {rec['confidence']})")
            return None

        # Get strategy
        strategy_name = rec['recommended_strategy']
        if strategy_name not in STRATEGIES:
            logger.warning(f"{symbol}: Unknown strategy {strategy_name}")
            return None

        strategy = STRATEGIES[strategy_name]

        # Load recent data (1 year for pattern detection)
        data = self.data_loader.load_daily(symbol, years=1)

        if data is None or len(data) < 30:
            logger.warning(f"{symbol}: Insufficient data")
            return None

        # Data staleness check - skip if data is too old
        market_cal = get_market_calendar()
        last_data_date = data.index[-1]
        if hasattr(last_data_date, 'to_pydatetime'):
            last_data_date = last_data_date.to_pydatetime()
        if last_data_date.tzinfo is None:
            import pytz
            last_data_date = pytz.UTC.localize(last_data_date)

        if market_cal.is_data_stale(last_data_date):
            logger.warning(f"{symbol}: Stale data (last: {last_data_date.date()}), skipping")
            return None

        # Generate signals (1 = bullish pattern, -1 = bearish pattern)
        signals = strategy.generate_signals(data)
        confidences = strategy.get_confidence_scores(data)

        # Get minimum confidence from config
        min_confidence = getattr(config, 'ALERT_MIN_CONFIDENCE', 0.68)

        # Filter by confidence threshold
        filtered_signals = signals * (confidences >= min_confidence)

        # Check last candle
        last_signal = filtered_signals.iloc[-1]
        last_confidence = confidences.iloc[-1]

        if last_signal == 0:
            logger.debug(f"{symbol}: No pattern on latest candle")
            return None

        # Get current price
        current_price = float(data['close'].iloc[-1])

        # Determine expected direction based on pattern
        expected_direction = 'bullish' if last_signal == 1 else 'bearish'

        # Calculate VaR (95% Value at Risk) for context
        var_95 = None
        try:
            risk_metrics = calculate_risk_metrics_for_symbol(
                data['close'],
                holding_period=config.HOLD_PERIOD
            )
            var_95 = risk_metrics.get('var_95')
        except Exception as e:
            logger.warning(f"{symbol}: Failed to calculate VaR: {e}")

        # Get pattern details if strategy supports it
        metadata = {}
        typical_move_min = None
        typical_move_max = None
        typical_days = None

        if hasattr(strategy, 'get_pattern_details'):
            try:
                details = strategy.get_pattern_details(data, len(data) - 1)
                if details:
                    metadata['pattern_details'] = details
                    # Extract typical behavior if available
                    typical_move_min = details.get('typical_move_min')
                    typical_move_max = details.get('typical_move_max')
                    typical_days = details.get('typical_days')
            except Exception as e:
                logger.debug(f"{symbol}: Could not get pattern details: {e}")

        # Convert string confidence to numeric
        confidence_map = {'high': 0.9, 'medium': 0.75, 'low': 0.5}
        numeric_confidence = confidence_map.get(rec['confidence'], float(last_confidence))

        # Pattern detected!
        return Alert(
            symbol=symbol,
            pattern_name=strategy_name.replace('_', ' ').title(),
            expected_direction=expected_direction,
            confidence=numeric_confidence,
            robustness=rec.get('robustness_score', 0),
            price=current_price,
            var_95=var_95,
            typical_move_min=typical_move_min,
            typical_move_max=typical_move_max,
            typical_days=typical_days,
            timestamp=datetime.now(),
            metadata=metadata
        )

    def scan_symbol(self, symbol: str) -> Optional[Alert]:
        """Public method to scan a single symbol."""
        return self._scan_symbol(symbol)

    def scan_symbols(self, symbols: List[str]) -> List[Dict]:
        """
        Scan multiple symbols and return alert dicts.

        Args:
            symbols: List of symbols to scan

        Returns:
            List of alert dictionaries
        """
        alerts = []
        for symbol in symbols:
            try:
                alert = self._scan_symbol(symbol)
                if alert:
                    alerts.append(alert.to_dict())
            except Exception as e:
                logger.warning(f"Failed to scan {symbol}: {e}")

        logger.info(f"Scanned {len(symbols)} symbols, found {len(alerts)} patterns")
        return alerts
