"""
Cup and Handle Pattern Detection Strategy

Detects the classic bullish reversal/continuation pattern:
1. CUP: U-shaped price recovery forming a rounded bottom
2. HANDLE: Small pullback/consolidation after cup formation
3. BREAKOUT: Price breaks above the cup's resistance (rim)

TIMEFRAME-AWARE: Parameters auto-adjust based on data timeframe.

Reference: William O'Neil's "How to Make Money in Stocks"
- One of the most reliable bullish patterns
- Historical success rate: ~65-70%
- Best on daily/weekly charts for swing trading
"""

import pandas as pd
import numpy as np
from scipy import stats as scipy_stats
from scipy.signal import argrelextrema
from typing import Dict, Tuple, Optional, List

from strategies.base import BaseStrategy, StrategyMetadata, PatternCategory, SignalType


# Timeframe-specific parameter presets
TIMEFRAME_PARAMS = {
    '5min': {
        'cup_min_length': 30,      # Minimum candles for cup formation
        'cup_max_length': 100,     # Maximum candles for cup
        'handle_min_length': 5,    # Minimum candles for handle
        'handle_max_length': 20,   # Maximum candles for handle
        'min_cup_depth': 0.05,     # Minimum cup depth (5%)
        'max_cup_depth': 0.35,     # Maximum cup depth (35%)
        'max_handle_depth': 0.50,  # Handle depth as % of cup depth
        'rim_tolerance': 0.02,     # How close rims should be (2%)
        'min_confidence': 0.60,
    },
    '15min': {
        'cup_min_length': 25,
        'cup_max_length': 80,
        'handle_min_length': 5,
        'handle_max_length': 18,
        'min_cup_depth': 0.06,
        'max_cup_depth': 0.35,
        'max_handle_depth': 0.50,
        'rim_tolerance': 0.025,
        'min_confidence': 0.55,
    },
    '30min': {
        'cup_min_length': 20,
        'cup_max_length': 70,
        'handle_min_length': 4,
        'handle_max_length': 15,
        'min_cup_depth': 0.07,
        'max_cup_depth': 0.40,
        'max_handle_depth': 0.50,
        'rim_tolerance': 0.03,
        'min_confidence': 0.55,
    },
    '1h': {
        'cup_min_length': 20,
        'cup_max_length': 60,
        'handle_min_length': 4,
        'handle_max_length': 12,
        'min_cup_depth': 0.08,
        'max_cup_depth': 0.40,
        'max_handle_depth': 0.50,
        'rim_tolerance': 0.03,
        'min_confidence': 0.50,
    },
    '4h': {
        'cup_min_length': 15,
        'cup_max_length': 50,
        'handle_min_length': 3,
        'handle_max_length': 10,
        'min_cup_depth': 0.10,
        'max_cup_depth': 0.45,
        'max_handle_depth': 0.50,
        'rim_tolerance': 0.035,
        'min_confidence': 0.50,
    },
    '1d': {
        'cup_min_length': 15,      # ~3 weeks minimum
        'cup_max_length': 65,      # ~3 months maximum
        'handle_min_length': 3,    # ~3 days minimum
        'handle_max_length': 10,   # ~2 weeks maximum
        'min_cup_depth': 0.12,     # 12% minimum depth
        'max_cup_depth': 0.50,     # 50% maximum depth
        'max_handle_depth': 0.50,  # Handle max 50% of cup
        'rim_tolerance': 0.04,     # 4% rim tolerance
        'min_confidence': 0.45,
    },
    '1w': {
        'cup_min_length': 7,       # ~7 weeks minimum
        'cup_max_length': 26,      # ~6 months maximum
        'handle_min_length': 2,
        'handle_max_length': 6,
        'min_cup_depth': 0.15,
        'max_cup_depth': 0.55,
        'max_handle_depth': 0.50,
        'rim_tolerance': 0.05,
        'min_confidence': 0.45,
    },
}


def detect_timeframe(data: pd.DataFrame) -> str:
    """Auto-detect timeframe from DataFrame index."""
    if len(data) < 2:
        return '1d'

    time_diffs = pd.Series(data.index).diff().dropna()
    if len(time_diffs) == 0:
        return '1d'

    median_diff = time_diffs.median()

    if hasattr(median_diff, 'total_seconds'):
        minutes = median_diff.total_seconds() / 60
    else:
        return '1d'

    if minutes <= 7:
        return '5min'
    elif minutes <= 20:
        return '15min'
    elif minutes <= 45:
        return '30min'
    elif minutes <= 90:
        return '1h'
    elif minutes <= 300:
        return '4h'
    elif minutes <= 1500:
        return '1d'
    else:
        return '1w'


class CupAndHandleStrategy(BaseStrategy):
    """
    Cup and Handle Pattern Strategy

    TIMEFRAME-AWARE: Parameters automatically adjust based on data timeframe.

    Pattern characteristics:
    1. CUP: U-shaped bottom formation
       - Left rim: Prior high before decline
       - Bottom: Rounded (not V-shaped) recovery
       - Right rim: Recovery to approximately left rim level
       - Depth: 12-50% decline typical

    2. HANDLE: Small consolidation after cup
       - Pullback: Maximum 50% of cup depth
       - Duration: 1-4 weeks (daily)
       - Shape: Downward drift or tight range

    3. BREAKOUT: Close above rim resistance
       - Entry: Above right rim
       - Stop: Below handle low
       - Target: Cup depth added to breakout

    Best used on daily/weekly charts for swing trading (3-10 day holds).
    """

    def __init__(
        self,
        timeframe: str = 'auto',
        cup_min_length: int = None,
        cup_max_length: int = None,
        handle_min_length: int = None,
        handle_max_length: int = None,
        min_cup_depth: float = None,
        max_cup_depth: float = None,
        max_handle_depth: float = None,
        rim_tolerance: float = None,
        min_confidence: float = None,
        **kwargs
    ):
        """
        Initialize Cup and Handle strategy.

        Args:
            timeframe: 'auto' for auto-detection, or specific timeframe
            cup_min_length: Minimum candles for cup formation
            cup_max_length: Maximum candles for cup
            handle_min_length: Minimum candles for handle
            handle_max_length: Maximum candles for handle
            min_cup_depth: Minimum cup depth as decimal
            max_cup_depth: Maximum cup depth as decimal
            max_handle_depth: Handle depth as fraction of cup depth
            rim_tolerance: How close left/right rims should be
            min_confidence: Minimum confidence threshold
        """
        self.timeframe = timeframe
        self._custom_params = {
            'cup_min_length': cup_min_length,
            'cup_max_length': cup_max_length,
            'handle_min_length': handle_min_length,
            'handle_max_length': handle_max_length,
            'min_cup_depth': min_cup_depth,
            'max_cup_depth': max_cup_depth,
            'max_handle_depth': max_handle_depth,
            'rim_tolerance': rim_tolerance,
            'min_confidence': min_confidence,
        }
        super().__init__(**kwargs)

    def _get_params(self, data: pd.DataFrame) -> Dict:
        """Get parameters for current timeframe."""
        if self.timeframe == 'auto':
            tf = detect_timeframe(data)
        else:
            tf = self.timeframe

        if tf not in TIMEFRAME_PARAMS:
            tf = '1d'

        params = TIMEFRAME_PARAMS[tf].copy()

        # Override with custom params
        for key, value in self._custom_params.items():
            if value is not None:
                params[key] = value

        params['detected_timeframe'] = tf
        return params

    def get_metadata(self) -> StrategyMetadata:
        return StrategyMetadata(
            name="Cup and Handle",
            category=PatternCategory.TECHNICAL,
            description="Bullish continuation/reversal pattern: U-shaped cup "
                        "followed by handle consolidation, breakout above rim signals entry",
            version="1.0.0",
            author="PattrenStocks",
            min_candles=50,
            timeframes=['5min', '15min', '30min', '1h', '4h', '1d', '1w'],
            parameters={
                'timeframe': self.timeframe,
                **{k: v for k, v in self._custom_params.items() if v is not None}
            }
        )

    def _find_local_maxima(
        self,
        data: pd.Series,
        order: int = 5
    ) -> np.ndarray:
        """Find local maxima in price series."""
        return argrelextrema(data.values, np.greater_equal, order=order)[0]

    def _find_local_minima(
        self,
        data: pd.Series,
        order: int = 5
    ) -> np.ndarray:
        """Find local minima in price series."""
        return argrelextrema(data.values, np.less_equal, order=order)[0]

    def _measure_cup_roundness(
        self,
        data: pd.DataFrame,
        cup_start: int,
        cup_bottom: int,
        cup_end: int
    ) -> float:
        """
        Measure how U-shaped (vs V-shaped) the cup is.

        Returns score from 0 (V-shape) to 1 (perfect U).
        """
        cup_data = data.iloc[cup_start:cup_end+1]
        n = len(cup_data)

        if n < 5:
            return 0.0

        # Ideal U-shape: prices follow parabolic curve
        closes = cup_data['close'].values
        x = np.linspace(-1, 1, n)

        # Fit quadratic (parabola) to data
        try:
            coeffs = np.polyfit(x, closes, 2)
            fitted = np.polyval(coeffs, x)

            # R² of quadratic fit
            ss_res = np.sum((closes - fitted) ** 2)
            ss_tot = np.sum((closes - np.mean(closes)) ** 2)

            if ss_tot == 0:
                return 0.0

            r2 = 1 - (ss_res / ss_tot)

            # Cup should be concave up (positive leading coefficient)
            if coeffs[0] <= 0:
                return 0.0

            return max(0.0, min(1.0, r2))

        except Exception:
            return 0.0

    def _find_cup(
        self,
        data: pd.DataFrame,
        end_idx: int,
        params: Dict
    ) -> Optional[Dict]:
        """
        Find cup formation ending near end_idx.

        Returns:
            Dict with cup info or None if not found
        """
        min_len = params['cup_min_length']
        max_len = params['cup_max_length']
        min_depth = params['min_cup_depth']
        max_depth = params['max_cup_depth']
        rim_tol = params['rim_tolerance']

        # Search window for cup
        search_start = max(0, end_idx - max_len)
        search_end = end_idx

        if search_end - search_start < min_len:
            return None

        search_data = data.iloc[search_start:search_end+1]

        # Find local maxima (potential rim points)
        highs = search_data['high']
        maxima_idx = self._find_local_maxima(highs, order=3)

        if len(maxima_idx) < 2:
            return None

        # Try different combinations of left rim, bottom, right rim
        best_cup = None
        best_score = 0

        for i, left_rel_idx in enumerate(maxima_idx[:-1]):
            left_idx = search_start + left_rel_idx
            left_rim = data.iloc[left_idx]['high']

            for right_rel_idx in maxima_idx[i+1:]:
                right_idx = search_start + right_rel_idx
                right_rim = data.iloc[right_idx]['high']

                # Check rim tolerance
                rim_diff = abs(left_rim - right_rim) / max(left_rim, right_rim)
                if rim_diff > rim_tol:
                    continue

                # Cup width
                cup_width = right_idx - left_idx
                if cup_width < min_len or cup_width > max_len:
                    continue

                # Find cup bottom
                cup_data = data.iloc[left_idx:right_idx+1]
                bottom_rel_idx = cup_data['low'].idxmin()
                bottom_idx = data.index.get_loc(bottom_rel_idx)
                bottom_price = cup_data['low'].min()

                # Cup depth
                rim_avg = (left_rim + right_rim) / 2
                cup_depth = (rim_avg - bottom_price) / rim_avg

                if cup_depth < min_depth or cup_depth > max_depth:
                    continue

                # Bottom should be roughly in middle (not too early/late)
                bottom_position = (bottom_idx - left_idx) / cup_width
                if bottom_position < 0.3 or bottom_position > 0.7:
                    continue

                # Measure roundness
                roundness = self._measure_cup_roundness(
                    data, left_idx, bottom_idx, right_idx
                )

                if roundness < 0.4:  # Too V-shaped
                    continue

                # Score this cup
                score = roundness * (1 - rim_diff) * (1 - abs(bottom_position - 0.5))

                if score > best_score:
                    best_score = score
                    best_cup = {
                        'left_rim_idx': left_idx,
                        'right_rim_idx': right_idx,
                        'bottom_idx': bottom_idx,
                        'left_rim': left_rim,
                        'right_rim': right_rim,
                        'rim_avg': rim_avg,
                        'bottom_price': bottom_price,
                        'cup_depth': cup_depth,
                        'cup_width': cup_width,
                        'roundness': roundness,
                        'rim_diff': rim_diff,
                    }

        return best_cup

    def _find_handle(
        self,
        data: pd.DataFrame,
        cup_info: Dict,
        end_idx: int,
        params: Dict
    ) -> Optional[Dict]:
        """
        Find handle formation after cup.

        Returns:
            Dict with handle info or None
        """
        min_len = params['handle_min_length']
        max_len = params['handle_max_length']
        max_depth = params['max_handle_depth']

        handle_start = cup_info['right_rim_idx'] + 1
        handle_end = min(handle_start + max_len, end_idx)

        if handle_end - handle_start < min_len:
            return None

        handle_data = data.iloc[handle_start:handle_end+1]

        if len(handle_data) < min_len:
            return None

        # Handle characteristics
        handle_high = handle_data['high'].max()
        handle_low = handle_data['low'].min()

        # Handle should stay below cup rim (mostly)
        if handle_high > cup_info['rim_avg'] * 1.02:
            return None

        # Handle depth (as fraction of cup depth)
        cup_depth_abs = cup_info['rim_avg'] - cup_info['bottom_price']
        handle_depth_abs = cup_info['rim_avg'] - handle_low
        handle_depth_ratio = handle_depth_abs / cup_depth_abs if cup_depth_abs > 0 else 1.0

        if handle_depth_ratio > max_depth:
            return None

        # Handle should have downward or sideways drift
        handle_closes = handle_data['close'].values
        x = np.arange(len(handle_closes))

        try:
            slope, _, r_value, _, _ = scipy_stats.linregress(x, handle_closes)
            # Normalize slope
            norm_slope = slope / handle_data['close'].mean()

            # Handle shouldn't be strongly upward
            if norm_slope > 0.01:  # Too bullish for a handle
                return None

        except Exception:
            norm_slope = 0
            r_value = 0

        return {
            'handle_start_idx': handle_start,
            'handle_end_idx': handle_end,
            'handle_high': handle_high,
            'handle_low': handle_low,
            'handle_depth_ratio': handle_depth_ratio,
            'handle_slope': norm_slope,
            'handle_r2': r_value ** 2,
            'handle_length': handle_end - handle_start + 1,
        }

    def _check_breakout(
        self,
        data: pd.DataFrame,
        cup_info: Dict,
        handle_info: Dict,
        idx: int
    ) -> Optional[Dict]:
        """Check if current candle is a breakout above rim."""
        if idx >= len(data):
            return None

        current = data.iloc[idx]
        rim = cup_info['rim_avg']

        # Breakout: Close above rim
        if current['close'] <= rim:
            return None

        # Strong breakout: High significantly above rim
        breakout_strength = (current['close'] - rim) / rim

        # Volume confirmation
        volume_factor = 1.0
        if idx > 5:
            avg_volume = data.iloc[idx-5:idx]['volume'].mean()
            if avg_volume > 0 and current['volume'] > avg_volume * 1.3:
                volume_factor = 1.25

        return {
            'breakout_price': current['close'],
            'breakout_idx': idx,
            'breakout_strength': breakout_strength,
            'volume_factor': volume_factor,
        }

    def _calculate_targets(
        self,
        cup_info: Dict,
        handle_info: Dict,
        breakout_info: Dict
    ) -> Dict:
        """Calculate entry, stop, and target prices."""
        entry = breakout_info['breakout_price']
        stop = handle_info['handle_low'] * 0.98  # 2% below handle low

        # Target: Cup depth projected from rim
        cup_depth_abs = cup_info['rim_avg'] - cup_info['bottom_price']
        target = cup_info['rim_avg'] + cup_depth_abs

        # Risk/Reward
        risk = entry - stop
        reward = target - entry
        rr_ratio = reward / risk if risk > 0 else 0

        return {
            'entry_price': entry,
            'stop_loss': stop,
            'target_price': target,
            'cup_depth_projection': cup_depth_abs,
            'risk': risk,
            'reward': reward,
            'risk_reward_ratio': rr_ratio,
        }

    def _calculate_confidence(
        self,
        cup_info: Dict,
        handle_info: Dict,
        breakout_info: Dict,
        params: Dict
    ) -> float:
        """Calculate pattern confidence score (0-1)."""
        confidence = 0.45  # Base confidence

        # Cup roundness (most important)
        roundness = cup_info['roundness']
        if roundness >= 0.7:
            confidence += 0.15
        elif roundness >= 0.5:
            confidence += 0.08

        # Rim alignment
        rim_diff = cup_info['rim_diff']
        if rim_diff < 0.02:
            confidence += 0.10
        elif rim_diff < 0.04:
            confidence += 0.05

        # Cup depth (ideal: 15-35%)
        depth = cup_info['cup_depth']
        if 0.15 <= depth <= 0.35:
            confidence += 0.08
        elif 0.12 <= depth <= 0.45:
            confidence += 0.04

        # Handle depth (shallower is better)
        handle_depth = handle_info['handle_depth_ratio']
        if handle_depth < 0.3:
            confidence += 0.08
        elif handle_depth < 0.45:
            confidence += 0.04

        # Volume confirmation
        confidence += (breakout_info['volume_factor'] - 1.0) * 0.4

        # Risk/Reward
        targets = self._calculate_targets(cup_info, handle_info, breakout_info)
        if targets['risk_reward_ratio'] >= 2.5:
            confidence += 0.08
        elif targets['risk_reward_ratio'] >= 1.5:
            confidence += 0.04

        return min(0.95, max(0.0, confidence))

    def _detect_pattern(
        self,
        data: pd.DataFrame,
        idx: int,
        params: Dict
    ) -> Optional[Dict]:
        """Detect Cup and Handle pattern at given index."""
        min_candles = params['cup_max_length'] + params['handle_max_length']

        if idx < min_candles:
            return None

        # Find cup (may end before current idx)
        cup_search_end = idx - params['handle_min_length']
        cup_info = self._find_cup(data, cup_search_end, params)

        if cup_info is None:
            return None

        # Find handle after cup
        handle_info = self._find_handle(data, cup_info, idx, params)

        if handle_info is None:
            return None

        # Check for breakout
        breakout_info = self._check_breakout(data, cup_info, handle_info, idx)

        if breakout_info is None:
            return None

        # Calculate confidence
        confidence = self._calculate_confidence(
            cup_info, handle_info, breakout_info, params
        )

        if confidence < params['min_confidence']:
            return None

        # Calculate targets
        targets = self._calculate_targets(cup_info, handle_info, breakout_info)

        return {
            'detected': True,
            'signal': SignalType.BUY.value,
            'confidence': confidence,
            'cup': cup_info,
            'handle': handle_info,
            'breakout': breakout_info,
            'targets': targets,
            'timeframe': params['detected_timeframe'],
        }

    def generate_signals(self, data: pd.DataFrame) -> pd.Series:
        """Generate trading signals for OHLCV data."""
        self.validate_data(data)
        params = self._get_params(data)

        signals = pd.Series(SignalType.HOLD.value, index=data.index)
        min_idx = params['cup_max_length'] + params['handle_max_length']

        for i in range(min_idx, len(data)):
            pattern = self._detect_pattern(data, i, params)
            if pattern is not None and pattern['detected']:
                signals.iloc[i] = pattern['signal']

        return signals

    def get_confidence_scores(self, data: pd.DataFrame) -> pd.Series:
        """Return confidence scores for each signal."""
        self.validate_data(data)
        params = self._get_params(data)

        confidences = pd.Series(0.0, index=data.index)
        min_idx = params['cup_max_length'] + params['handle_max_length']

        for i in range(min_idx, len(data)):
            pattern = self._detect_pattern(data, i, params)
            if pattern is not None and pattern['detected']:
                confidences.iloc[i] = pattern['confidence']

        return confidences

    def get_pattern_details(self, data: pd.DataFrame, idx: int) -> Optional[Dict]:
        """Get detailed pattern information at specific index."""
        params = self._get_params(data)
        return self._detect_pattern(data, idx, params)


if __name__ == '__main__':
    # Test the strategy
    import yfinance as yf

    print("\n=== Cup and Handle Strategy Test ===\n")

    ticker = yf.Ticker("AAPL")
    data = ticker.history(period="1y")

    if not data.empty:
        # Rename columns to lowercase
        data.columns = data.columns.str.lower()

        strategy = CupAndHandleStrategy()
        print(f"Strategy: {strategy.get_metadata().name}")
        print(f"Data points: {len(data)}")

        signals = strategy.generate_signals(data)
        confidences = strategy.get_confidence_scores(data)

        buy_signals = signals[signals == 1]
        print(f"\nBuy signals found: {len(buy_signals)}")

        if len(buy_signals) > 0:
            print("\nRecent signals:")
            for date, signal in buy_signals.tail(5).items():
                conf = confidences.loc[date]
                print(f"  {date.strftime('%Y-%m-%d')}: BUY (confidence: {conf:.2f})")
    else:
        print("Failed to fetch data")
