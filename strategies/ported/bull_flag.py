"""
Bull Flag Pattern Detection Strategy

Detects bullish continuation patterns consisting of:
1. Strong uptrend (the "pole") - 10-25% gain in short period
2. Consolidation phase (the "flag") - pullback with lower highs/lows
3. Breakout above flag resistance - continuation signal

TIMEFRAME-AWARE: Parameters auto-adjust based on data timeframe.

Reference: Bulkowski's Encyclopedia of Chart Patterns
- Historical win rate: ~67% for bull flags
- Average gain: 23% post-breakout
"""

import pandas as pd
import numpy as np
from scipy import stats as scipy_stats
from typing import Dict, Tuple, Optional

from strategies.base import BaseStrategy, StrategyMetadata, PatternCategory, SignalType


# Timeframe-specific parameter presets
TIMEFRAME_PARAMS = {
    '5min': {
        'pole_lookback': 20,       # Candles for pole detection
        'flag_lookback': 15,       # Candles for flag consolidation
        'min_pole_gain': 0.02,     # Minimum pole gain (2%)
        'max_pole_gain': 0.15,     # Maximum pole gain (15%)
        'max_flag_pullback': 0.5,  # Max pullback as % of pole (50%)
        'min_flag_pullback': 0.1,  # Min pullback (10%)
        'min_confidence': 0.60,
    },
    '15min': {
        'pole_lookback': 18,
        'flag_lookback': 12,
        'min_pole_gain': 0.025,
        'max_pole_gain': 0.15,
        'max_flag_pullback': 0.5,
        'min_flag_pullback': 0.1,
        'min_confidence': 0.55,
    },
    '30min': {
        'pole_lookback': 15,
        'flag_lookback': 10,
        'min_pole_gain': 0.03,
        'max_pole_gain': 0.18,
        'max_flag_pullback': 0.55,
        'min_flag_pullback': 0.1,
        'min_confidence': 0.55,
    },
    '1h': {
        'pole_lookback': 15,
        'flag_lookback': 10,
        'min_pole_gain': 0.04,
        'max_pole_gain': 0.20,
        'max_flag_pullback': 0.55,
        'min_flag_pullback': 0.1,
        'min_confidence': 0.50,
    },
    '4h': {
        'pole_lookback': 12,
        'flag_lookback': 8,
        'min_pole_gain': 0.05,
        'max_pole_gain': 0.25,
        'max_flag_pullback': 0.60,
        'min_flag_pullback': 0.15,
        'min_confidence': 0.50,
    },
    '1d': {
        'pole_lookback': 10,
        'flag_lookback': 7,
        'min_pole_gain': 0.08,     # Daily needs stronger pole (8%+)
        'max_pole_gain': 0.35,     # Up to 35% for daily
        'max_flag_pullback': 0.65,
        'min_flag_pullback': 0.15,
        'min_confidence': 0.45,
    },
    '1w': {
        'pole_lookback': 8,
        'flag_lookback': 5,
        'min_pole_gain': 0.10,
        'max_pole_gain': 0.50,
        'max_flag_pullback': 0.70,
        'min_flag_pullback': 0.20,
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


class BullFlagStrategy(BaseStrategy):
    """
    Bull Flag Continuation Pattern Strategy

    TIMEFRAME-AWARE: Parameters automatically adjust based on data timeframe.

    Pattern characteristics:
    1. POLE: Strong upward move (10-25% gain in short period)
       - Steep angle of ascent
       - Often accompanied by high volume

    2. FLAG: Consolidation phase (pullback 30-50% of pole)
       - Downward or sideways channel
       - Lower highs and lower lows (or parallel channel)
       - Decreasing volume during consolidation

    3. BREAKOUT: Price breaks above flag resistance
       - Generates BUY signal
       - Target: Pole height added to breakout point

    Entry: Above flag resistance on breakout
    Stop: Below flag low
    Target: Pole height projected from breakout
    """

    def __init__(
        self,
        timeframe: str = 'auto',
        pole_lookback: int = None,
        flag_lookback: int = None,
        min_pole_gain: float = None,
        max_pole_gain: float = None,
        max_flag_pullback: float = None,
        min_flag_pullback: float = None,
        min_confidence: float = None,
        **kwargs
    ):
        """
        Initialize Bull Flag strategy.

        Args:
            timeframe: 'auto' for auto-detection, or specific ('5min', '1h', '1d')
            pole_lookback: Number of candles for pole detection
            flag_lookback: Number of candles for flag consolidation
            min_pole_gain: Minimum gain for valid pole (decimal)
            max_pole_gain: Maximum gain for valid pole (decimal)
            max_flag_pullback: Maximum pullback as fraction of pole
            min_flag_pullback: Minimum pullback as fraction of pole
            min_confidence: Minimum confidence threshold
        """
        self.timeframe = timeframe
        self._custom_params = {
            'pole_lookback': pole_lookback,
            'flag_lookback': flag_lookback,
            'min_pole_gain': min_pole_gain,
            'max_pole_gain': max_pole_gain,
            'max_flag_pullback': max_flag_pullback,
            'min_flag_pullback': min_flag_pullback,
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
            name="Bull Flag",
            category=PatternCategory.TECHNICAL,
            description="Bullish continuation pattern: strong uptrend (pole) "
                        "followed by consolidation (flag), breakout signals continuation",
            version="1.0.0",
            author="PattrenStocks",
            min_candles=30,
            timeframes=['5min', '15min', '30min', '1h', '4h', '1d', '1w'],
            parameters={
                'timeframe': self.timeframe,
                **{k: v for k, v in self._custom_params.items() if v is not None}
            }
        )

    def _find_pole(
        self,
        data: pd.DataFrame,
        end_idx: int,
        params: Dict
    ) -> Optional[Dict]:
        """
        Find the pole (strong uptrend) before flag formation.

        Returns:
            Dict with pole info or None if not found
        """
        lookback = params['pole_lookback']
        min_gain = params['min_pole_gain']
        max_gain = params['max_pole_gain']

        if end_idx < lookback:
            return None

        # Get pole window
        start_idx = end_idx - lookback
        pole_data = data.iloc[start_idx:end_idx]

        # Find pole bottom (lowest low) and top (highest high)
        pole_low_idx = pole_data['low'].idxmin()
        pole_high_idx = pole_data['high'].idxmax()

        pole_low = pole_data['low'].min()
        pole_high = pole_data['high'].max()

        # Pole must be ascending (low before high)
        if pole_low_idx >= pole_high_idx:
            return None

        # Calculate gain
        if pole_low <= 0:
            return None
        pole_gain = (pole_high - pole_low) / pole_low

        # Validate gain range
        if pole_gain < min_gain or pole_gain > max_gain:
            return None

        # Calculate pole angle/steepness using linear regression
        pole_closes = pole_data['close'].values
        x = np.arange(len(pole_closes))
        slope, _, r_value, _, _ = scipy_stats.linregress(x, pole_closes)

        # Pole should be strongly upward
        if slope <= 0:
            return None

        # Normalize slope by price
        norm_slope = slope / pole_data['close'].mean()

        return {
            'pole_low': pole_low,
            'pole_high': pole_high,
            'pole_gain': pole_gain,
            'pole_height': pole_high - pole_low,
            'pole_slope': norm_slope,
            'pole_r2': r_value ** 2,
            'pole_start_idx': start_idx,
            'pole_end_idx': end_idx - 1,
        }

    def _find_flag(
        self,
        data: pd.DataFrame,
        pole_info: Dict,
        end_idx: int,
        params: Dict
    ) -> Optional[Dict]:
        """
        Find the flag (consolidation) after pole.

        Returns:
            Dict with flag info or None if not found
        """
        flag_lookback = params['flag_lookback']
        max_pullback = params['max_flag_pullback']
        min_pullback = params['min_flag_pullback']

        flag_start = pole_info['pole_end_idx'] + 1
        flag_end = min(flag_start + flag_lookback, len(data))

        if flag_end > end_idx or flag_end - flag_start < 3:
            return None

        flag_data = data.iloc[flag_start:flag_end]

        # Flag characteristics
        flag_high = flag_data['high'].max()
        flag_low = flag_data['low'].min()

        # Pullback from pole high
        pullback = (pole_info['pole_high'] - flag_low) / pole_info['pole_height']

        # Validate pullback range
        if pullback < min_pullback or pullback > max_pullback:
            return None

        # Flag should form below pole high
        if flag_high >= pole_info['pole_high']:
            return None

        # Check for downward or sideways trend in flag (not strongly up)
        flag_closes = flag_data['close'].values
        x = np.arange(len(flag_closes))
        slope, intercept, r_value, _, _ = scipy_stats.linregress(x, flag_closes)

        # Flag shouldn't be strongly upward (would invalidate pattern)
        norm_slope = slope / flag_data['close'].mean()
        if norm_slope > pole_info['pole_slope'] * 0.3:  # Flag slope < 30% of pole
            return None

        # Calculate flag channel boundaries
        flag_resistance = flag_data['high'].rolling(3).max().iloc[-1]
        flag_support = flag_data['low'].rolling(3).min().iloc[-1]

        return {
            'flag_high': flag_high,
            'flag_low': flag_low,
            'flag_resistance': flag_resistance,
            'flag_support': flag_support,
            'pullback': pullback,
            'flag_slope': norm_slope,
            'flag_r2': r_value ** 2,
            'flag_start_idx': flag_start,
            'flag_end_idx': flag_end - 1,
        }

    def _check_breakout(
        self,
        data: pd.DataFrame,
        flag_info: Dict,
        idx: int
    ) -> Optional[Dict]:
        """
        Check if current candle is a breakout above flag resistance.

        Returns:
            Dict with breakout info or None
        """
        if idx >= len(data):
            return None

        current = data.iloc[idx]

        # Breakout: Close above flag resistance
        if current['close'] <= flag_info['flag_resistance']:
            return None

        # Additional confirmation: High should be above resistance
        if current['high'] <= flag_info['flag_resistance']:
            return None

        # Volume confirmation (if available) - breakout on higher volume
        volume_factor = 1.0
        if idx > 5:
            avg_volume = data.iloc[idx-5:idx]['volume'].mean()
            if avg_volume > 0 and current['volume'] > avg_volume * 1.2:
                volume_factor = 1.2  # Boost confidence

        return {
            'breakout_price': current['close'],
            'breakout_high': current['high'],
            'volume_factor': volume_factor,
            'breakout_idx': idx,
        }

    def _calculate_targets(
        self,
        pole_info: Dict,
        flag_info: Dict,
        breakout_info: Dict
    ) -> Dict:
        """Calculate entry, stop, and target prices."""
        entry = breakout_info['breakout_price']
        stop = flag_info['flag_low'] * 0.99  # 1% below flag low

        # Target: Pole height projected from breakout
        target = entry + pole_info['pole_height']

        # Risk/Reward ratio
        risk = entry - stop
        reward = target - entry
        rr_ratio = reward / risk if risk > 0 else 0

        return {
            'entry_price': entry,
            'stop_loss': stop,
            'target_price': target,
            'risk': risk,
            'reward': reward,
            'risk_reward_ratio': rr_ratio,
        }

    def _calculate_confidence(
        self,
        pole_info: Dict,
        flag_info: Dict,
        breakout_info: Dict,
        params: Dict
    ) -> float:
        """Calculate pattern confidence score (0-1)."""
        confidence = 0.5  # Base confidence

        # Pole strength (higher gain = stronger)
        pole_gain = pole_info['pole_gain']
        if pole_gain >= 0.15:
            confidence += 0.1
        elif pole_gain >= 0.10:
            confidence += 0.05

        # Pole linearity (R² > 0.7 is good)
        if pole_info['pole_r2'] > 0.8:
            confidence += 0.1
        elif pole_info['pole_r2'] > 0.6:
            confidence += 0.05

        # Pullback depth (ideal: 30-50%)
        pullback = flag_info['pullback']
        if 0.3 <= pullback <= 0.5:
            confidence += 0.1
        elif 0.2 <= pullback <= 0.6:
            confidence += 0.05

        # Volume confirmation
        confidence += (breakout_info['volume_factor'] - 1.0) * 0.5

        # Risk/Reward (good if > 2)
        targets = self._calculate_targets(pole_info, flag_info, breakout_info)
        if targets['risk_reward_ratio'] >= 3:
            confidence += 0.1
        elif targets['risk_reward_ratio'] >= 2:
            confidence += 0.05

        return min(0.95, max(0.0, confidence))

    def _detect_pattern(
        self,
        data: pd.DataFrame,
        idx: int,
        params: Dict
    ) -> Optional[Dict]:
        """
        Detect Bull Flag pattern at given index.

        Returns:
            Dict with pattern info or None if no pattern
        """
        min_candles = params['pole_lookback'] + params['flag_lookback'] + 1

        if idx < min_candles:
            return None

        # Look for pole ending before flag
        pole_end = idx - params['flag_lookback']

        # Find pole
        pole_info = self._find_pole(data, pole_end, params)
        if pole_info is None:
            return None

        # Find flag
        flag_info = self._find_flag(data, pole_info, idx, params)
        if flag_info is None:
            return None

        # Check for breakout
        breakout_info = self._check_breakout(data, flag_info, idx)
        if breakout_info is None:
            return None

        # Calculate confidence
        confidence = self._calculate_confidence(
            pole_info, flag_info, breakout_info, params
        )

        if confidence < params['min_confidence']:
            return None

        # Calculate targets
        targets = self._calculate_targets(pole_info, flag_info, breakout_info)

        return {
            'detected': True,
            'signal': SignalType.BUY.value,
            'confidence': confidence,
            'pole': pole_info,
            'flag': flag_info,
            'breakout': breakout_info,
            'targets': targets,
            'timeframe': params['detected_timeframe'],
        }

    def generate_signals(self, data: pd.DataFrame) -> pd.Series:
        """Generate trading signals for OHLCV data."""
        self.validate_data(data)
        params = self._get_params(data)

        signals = pd.Series(SignalType.HOLD.value, index=data.index)
        min_idx = params['pole_lookback'] + params['flag_lookback'] + 1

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
        min_idx = params['pole_lookback'] + params['flag_lookback'] + 1

        for i in range(min_idx, len(data)):
            pattern = self._detect_pattern(data, i, params)
            if pattern is not None and pattern['detected']:
                confidences.iloc[i] = pattern['confidence']

        return confidences

    def get_pattern_details(self, data: pd.DataFrame, idx: int) -> Optional[Dict]:
        """
        Get detailed pattern information at specific index.

        Useful for debugging and alert generation.
        """
        params = self._get_params(data)
        return self._detect_pattern(data, idx, params)


class BearFlagStrategy(BaseStrategy):
    """
    Bear Flag Continuation Pattern Strategy (Inverse of Bull Flag)

    Pattern characteristics:
    1. POLE: Strong downward move
    2. FLAG: Consolidation with upward bias (retracement)
    3. BREAKOUT: Price breaks below flag support

    Generates SELL signals on breakout.
    """

    def __init__(
        self,
        timeframe: str = 'auto',
        **kwargs
    ):
        self.timeframe = timeframe
        self._bull_flag = BullFlagStrategy(timeframe=timeframe, **kwargs)
        super().__init__(**kwargs)

    def get_metadata(self) -> StrategyMetadata:
        return StrategyMetadata(
            name="Bear Flag",
            category=PatternCategory.TECHNICAL,
            description="Bearish continuation pattern: strong downtrend (pole) "
                        "followed by consolidation (flag), breakdown signals continuation",
            version="1.0.0",
            author="PattrenStocks",
            min_candles=30,
            timeframes=['5min', '15min', '30min', '1h', '4h', '1d', '1w'],
        )

    def generate_signals(self, data: pd.DataFrame) -> pd.Series:
        """Generate signals by inverting the data and using Bull Flag logic."""
        # Invert OHLC data
        inverted = data.copy()
        max_price = data['high'].max() * 2

        inverted['open'] = max_price - data['open']
        inverted['high'] = max_price - data['low']  # Swap high/low
        inverted['low'] = max_price - data['high']
        inverted['close'] = max_price - data['close']

        # Get Bull Flag signals on inverted data
        bull_signals = self._bull_flag.generate_signals(inverted)

        # Convert BUY to SELL
        signals = bull_signals.copy()
        signals[bull_signals == SignalType.BUY.value] = SignalType.SELL.value

        return signals

    def get_confidence_scores(self, data: pd.DataFrame) -> pd.Series:
        """Return confidence scores using inverted data."""
        inverted = data.copy()
        max_price = data['high'].max() * 2

        inverted['open'] = max_price - data['open']
        inverted['high'] = max_price - data['low']
        inverted['low'] = max_price - data['high']
        inverted['close'] = max_price - data['close']

        return self._bull_flag.get_confidence_scores(inverted)


if __name__ == '__main__':
    # Test the strategy
    import yfinance as yf

    print("\n=== Bull Flag Strategy Test ===\n")

    ticker = yf.Ticker("AAPL")
    data = ticker.history(period="6mo")

    if not data.empty:
        # Rename columns to lowercase
        data.columns = data.columns.str.lower()

        strategy = BullFlagStrategy()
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
