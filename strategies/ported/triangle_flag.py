"""
Triangle Flag Pattern Detection Strategy

Detects ascending triangle patterns (flat/declining highs + rising lows)
and generates SHORT signals on breakout above resistance.

TIMEFRAME-AWARE: Parameters auto-adjust based on data timeframe.

Parameters vary by timeframe:
- 5min:  Fast-moving, tight parameters, more signals
- 15min: Moderate parameters
- 1h:    Balanced parameters
- 4h:    Wider parameters
- 1d:    Wide parameters, fewer but more reliable signals
"""

import pandas as pd
import numpy as np
from scipy import stats as scipy_stats
from typing import Dict, List, Tuple, Optional

from strategies.base import BaseStrategy, StrategyMetadata, PatternCategory, SignalType


# Timeframe-specific parameter presets
TIMEFRAME_PARAMS = {
    '5min': {
        'lookback': 40,
        'pivot_window': 3,
        'max_high_slope': 0.0002,
        'min_low_slope': 0.0005,
        'min_r2': 0.7,
        'min_confidence': 0.6,
    },
    '15min': {
        'lookback': 35,
        'pivot_window': 3,
        'max_high_slope': 0.0003,
        'min_low_slope': 0.0004,
        'min_r2': 0.65,
        'min_confidence': 0.55,
    },
    '30min': {
        'lookback': 30,
        'pivot_window': 3,
        'max_high_slope': 0.0005,
        'min_low_slope': 0.0003,
        'min_r2': 0.6,
        'min_confidence': 0.5,
    },
    '1h': {
        'lookback': 30,
        'pivot_window': 3,
        'max_high_slope': 0.001,
        'min_low_slope': 0.0003,
        'min_r2': 0.55,
        'min_confidence': 0.5,
    },
    '4h': {
        'lookback': 25,
        'pivot_window': 2,
        'max_high_slope': 0.002,
        'min_low_slope': 0.0002,
        'min_r2': 0.5,
        'min_confidence': 0.45,
    },
    '1d': {
        'lookback': 20,
        'pivot_window': 2,
        'max_high_slope': 0.005,      # Much wider for daily - stocks move more
        'min_low_slope': 0.0001,      # Lower threshold - daily trends are slower
        'min_r2': 0.45,               # More relaxed fit requirement
        'min_confidence': 0.4,
    },
    '1w': {
        'lookback': 15,
        'pivot_window': 2,
        'max_high_slope': 0.01,
        'min_low_slope': 0.0001,
        'min_r2': 0.4,
        'min_confidence': 0.4,
    },
}


def detect_timeframe(data: pd.DataFrame) -> str:
    """
    Auto-detect timeframe from DataFrame index.

    Returns: '5min', '15min', '30min', '1h', '4h', '1d', '1w'
    """
    if len(data) < 2:
        return '1d'

    # Calculate median time difference
    time_diffs = pd.Series(data.index).diff().dropna()
    if len(time_diffs) == 0:
        return '1d'

    median_diff = time_diffs.median()

    # Convert to minutes
    if hasattr(median_diff, 'total_seconds'):
        minutes = median_diff.total_seconds() / 60
    else:
        # Assume daily if can't determine
        return '1d'

    # Classify timeframe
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


class TriangleFlagStrategy(BaseStrategy):
    """
    Triangle Flag / Ascending Triangle Pattern Strategy

    TIMEFRAME-AWARE: Parameters automatically adjust based on data timeframe.

    Pattern characteristics:
    - Flat or slightly declining resistance (pivot highs)
    - Rising support (pivot lows)
    - Price consolidating into apex
    - Breakout above resistance = bearish signal (price rejection)

    This strategy generates SHORT signals expecting price reversal.
    """

    def __init__(self,
                 timeframe: str = 'auto',
                 lookback: int = None,
                 pivot_window: int = None,
                 max_high_slope: float = None,
                 min_low_slope: float = None,
                 min_r2: float = None,
                 min_confidence: float = None,
                 **kwargs):
        """
        Initialize Triangle Flag strategy.

        Args:
            timeframe: '5min', '15min', '30min', '1h', '4h', '1d', '1w', or 'auto'
                      If 'auto', will detect from data. Default: 'auto'
            lookback: Override lookback period (optional)
            pivot_window: Override pivot window (optional)
            max_high_slope: Override max slope for highs (optional)
            min_low_slope: Override min slope for lows (optional)
            min_r2: Override min R² (optional)
            min_confidence: Override min confidence (optional)

        Note: If timeframe='auto', parameters are set when generate_signals() is called.
              If specific parameters are provided, they override timeframe defaults.
        """
        self.timeframe = timeframe
        self._user_overrides = {
            'lookback': lookback,
            'pivot_window': pivot_window,
            'max_high_slope': max_high_slope,
            'min_low_slope': min_low_slope,
            'min_r2': min_r2,
            'min_confidence': min_confidence,
        }

        # Set default parameters (will be updated based on timeframe)
        self._set_params('1d')  # Default to daily
        super().__init__(**kwargs)

    def _set_params(self, timeframe: str):
        """Set parameters based on timeframe, respecting user overrides."""
        base_params = TIMEFRAME_PARAMS.get(timeframe, TIMEFRAME_PARAMS['1d'])

        for key, value in base_params.items():
            # Use user override if provided, otherwise use timeframe default
            override = self._user_overrides.get(key)
            setattr(self, key, override if override is not None else value)

        self._current_timeframe = timeframe

    def get_metadata(self) -> StrategyMetadata:
        return StrategyMetadata(
            name="Triangle Flag",
            category=PatternCategory.TECHNICAL,
            description="Ascending triangle pattern with flat highs and rising lows. "
                        "Generates SHORT signals on breakout. Auto-adjusts for timeframe.",
            version="2.0.0",
            author="PattrenStocks",
            min_candles=max(self.lookback + self.pivot_window + 10, 50),
            timeframes=['5min', '15min', '30min', '1h', '4h', '1d', '1w'],
            parameters={
                'timeframe': self.timeframe,
                'lookback': self.lookback,
                'pivot_window': self.pivot_window,
                'max_high_slope': self.max_high_slope,
                'min_low_slope': self.min_low_slope,
                'min_r2': self.min_r2,
                'min_confidence': self.min_confidence,
            }
        )

    def _add_pivots(self, data: pd.DataFrame) -> pd.DataFrame:
        """
        Detect pivot highs and lows.
        """
        df = data.copy()
        n = len(df)
        w = self.pivot_window

        pivoth = np.zeros(n, dtype=bool)
        pivotl = np.zeros(n, dtype=bool)

        highs = df['high'].values
        lows = df['low'].values

        for i in range(w, n - w):
            # Check pivot high
            is_pivot_high = True
            for j in range(1, w + 1):
                if highs[i] <= highs[i - j] or highs[i] <= highs[i + j]:
                    is_pivot_high = False
                    break
            pivoth[i] = is_pivot_high

            # Check pivot low
            is_pivot_low = True
            for j in range(1, w + 1):
                if lows[i] >= lows[i - j] or lows[i] >= lows[i + j]:
                    is_pivot_low = False
                    break
            pivotl[i] = is_pivot_low

        df['pivoth'] = pivoth
        df['pivotl'] = pivotl

        return df

    def _fit_line(self, points: List[Tuple[int, float]]) -> Optional[Dict]:
        """
        Fit linear regression to points and return slope and R².
        """
        if len(points) < 2:
            return None

        x = np.array([p[0] for p in points])
        y = np.array([p[1] for p in points])

        # Normalize x to avoid numerical issues
        x_norm = x - x[0]

        # Linear regression
        slope, intercept, r_value, _, _ = scipy_stats.linregress(x_norm, y)

        # Normalize slope by mean price for comparability
        mean_price = np.mean(y)
        normalized_slope = slope / mean_price if mean_price > 0 else 0

        return {
            'slope': slope,
            'normalized_slope': normalized_slope,
            'intercept': intercept,
            'r2': r_value ** 2,
            'x_offset': x[0]
        }

    def _detect_flag(self, data: pd.DataFrame, bar_idx: int) -> Optional[Dict]:
        """
        Detect triangle flag pattern ending at bar_idx.
        """
        start_idx = max(0, bar_idx - self.lookback)
        window = data.iloc[start_idx:bar_idx + 1]

        if len(window) < self.lookback // 2:
            return None

        # Collect pivot points
        pivot_highs = []
        pivot_lows = []

        for i in range(len(window)):
            abs_idx = start_idx + i
            if window['pivoth'].iloc[i]:
                pivot_highs.append((abs_idx, window['high'].iloc[i]))
            if window['pivotl'].iloc[i]:
                pivot_lows.append((abs_idx, window['low'].iloc[i]))

        # Need at least 2 of each for trendlines
        if len(pivot_highs) < 2 or len(pivot_lows) < 2:
            return None

        # Fit trendlines
        high_fit = self._fit_line(pivot_highs)
        low_fit = self._fit_line(pivot_lows)

        if high_fit is None or low_fit is None:
            return None

        # Check R² quality
        if high_fit['r2'] < self.min_r2 or low_fit['r2'] < self.min_r2:
            return None

        # Check slope conditions
        high_slope = high_fit['normalized_slope']
        low_slope = low_fit['normalized_slope']

        if high_slope > self.max_high_slope:
            return None  # Highs are rising too much

        if low_slope < self.min_low_slope:
            return None  # Lows not rising enough

        # Calculate current trendline value
        current_idx = bar_idx
        high_line_value = high_fit['intercept'] + high_fit['slope'] * (current_idx - high_fit['x_offset'])

        # Check for breakout above high trendline
        current_high = data['high'].iloc[bar_idx]

        if current_high <= high_line_value:
            return None  # No breakout

        # Pattern detected!
        return {
            'highs': pivot_highs,
            'lows': pivot_lows,
            'slope_high': high_slope,
            'slope_low': low_slope,
            'r2_high': high_fit['r2'],
            'r2_low': low_fit['r2'],
            'resistance_level': high_line_value,
            'breakout_bar': bar_idx
        }

    def _calculate_confidence(self, pattern: Dict) -> float:
        """Calculate confidence score based on pattern quality."""
        r2_score = (pattern['r2_high'] + pattern['r2_low']) / 2

        num_highs = min(len(pattern['highs']), 4)
        num_lows = min(len(pattern['lows']), 4)
        pivot_score = (num_highs + num_lows) / 8

        slope_diff = pattern['slope_low'] - pattern['slope_high']
        slope_score = min(1.0, slope_diff / 0.002)

        confidence = (
            0.4 * r2_score +
            0.3 * pivot_score +
            0.3 * max(0, slope_score)
        )

        return min(1.0, max(0.0, confidence))

    def generate_signals(self, data: pd.DataFrame) -> pd.Series:
        """
        Generate SHORT signals on triangle flag breakout.

        Auto-detects timeframe and adjusts parameters accordingly.
        """
        # Auto-detect and set timeframe parameters
        if self.timeframe == 'auto':
            detected_tf = detect_timeframe(data)
            self._set_params(detected_tf)
        elif self.timeframe in TIMEFRAME_PARAMS:
            self._set_params(self.timeframe)

        signals = pd.Series(0, index=data.index)

        # Add pivots
        df = self._add_pivots(data)

        min_idx = self.lookback + self.pivot_window

        for i in range(min_idx, len(df)):
            pattern = self._detect_flag(df, i)

            if pattern:
                confidence = self._calculate_confidence(pattern)
                if confidence >= self.min_confidence:
                    signals.iloc[i] = SignalType.SELL.value

        return signals

    def get_confidence_scores(self, data: pd.DataFrame) -> pd.Series:
        """Return confidence scores for detected patterns."""
        # Auto-detect and set timeframe parameters
        if self.timeframe == 'auto':
            detected_tf = detect_timeframe(data)
            self._set_params(detected_tf)
        elif self.timeframe in TIMEFRAME_PARAMS:
            self._set_params(self.timeframe)

        confidences = pd.Series(0.0, index=data.index)

        df = self._add_pivots(data)
        min_idx = self.lookback + self.pivot_window

        for i in range(min_idx, len(df)):
            pattern = self._detect_flag(df, i)

            if pattern:
                confidences.iloc[i] = self._calculate_confidence(pattern)

        return confidences


class InverseTriangleFlagStrategy(BaseStrategy):
    """
    Inverse Triangle Flag / Descending Triangle Pattern Strategy

    TIMEFRAME-AWARE: Parameters automatically adjust based on data timeframe.

    Pattern characteristics:
    - Flat or slightly rising support (pivot lows)
    - Declining resistance (pivot highs)
    - Price consolidating into apex
    - Breakout below support = bullish signal (price bounce)

    This strategy generates BUY signals expecting price reversal up.
    """

    def __init__(self,
                 timeframe: str = 'auto',
                 lookback: int = None,
                 pivot_window: int = None,
                 min_high_slope: float = None,
                 max_low_slope: float = None,
                 min_r2: float = None,
                 min_confidence: float = None,
                 **kwargs):
        """
        Initialize Inverse Triangle Flag strategy.
        """
        self.timeframe = timeframe
        self._user_overrides = {
            'lookback': lookback,
            'pivot_window': pivot_window,
            'min_high_slope': min_high_slope,
            'max_low_slope': max_low_slope,
            'min_r2': min_r2,
            'min_confidence': min_confidence,
        }

        self._set_params('1d')
        super().__init__(**kwargs)

    def _set_params(self, timeframe: str):
        """Set parameters based on timeframe."""
        base = TIMEFRAME_PARAMS.get(timeframe, TIMEFRAME_PARAMS['1d'])

        # Inverse: swap slope thresholds
        self.lookback = self._user_overrides.get('lookback') or base['lookback']
        self.pivot_window = self._user_overrides.get('pivot_window') or base['pivot_window']
        self.min_high_slope = self._user_overrides.get('min_high_slope') or -base['min_low_slope']
        self.max_low_slope = self._user_overrides.get('max_low_slope') or base['max_high_slope']
        self.min_r2 = self._user_overrides.get('min_r2') or base['min_r2']
        self.min_confidence = self._user_overrides.get('min_confidence') or base['min_confidence']

        self._current_timeframe = timeframe

    def get_metadata(self) -> StrategyMetadata:
        return StrategyMetadata(
            name="Inverse Triangle Flag",
            category=PatternCategory.TECHNICAL,
            description="Descending triangle pattern with flat lows and declining highs. "
                        "Generates BUY signals on breakout. Auto-adjusts for timeframe.",
            version="2.0.0",
            author="PattrenStocks",
            min_candles=max(self.lookback + self.pivot_window + 10, 50),
            timeframes=['5min', '15min', '30min', '1h', '4h', '1d', '1w'],
            parameters={
                'timeframe': self.timeframe,
                'lookback': self.lookback,
                'pivot_window': self.pivot_window,
                'min_high_slope': self.min_high_slope,
                'max_low_slope': self.max_low_slope,
                'min_r2': self.min_r2,
                'min_confidence': self.min_confidence,
            }
        )

    def _add_pivots(self, data: pd.DataFrame) -> pd.DataFrame:
        """Detect pivot highs and lows."""
        df = data.copy()
        n = len(df)
        w = self.pivot_window

        pivoth = np.zeros(n, dtype=bool)
        pivotl = np.zeros(n, dtype=bool)

        highs = df['high'].values
        lows = df['low'].values

        for i in range(w, n - w):
            is_pivot_high = True
            for j in range(1, w + 1):
                if highs[i] <= highs[i - j] or highs[i] <= highs[i + j]:
                    is_pivot_high = False
                    break
            pivoth[i] = is_pivot_high

            is_pivot_low = True
            for j in range(1, w + 1):
                if lows[i] >= lows[i - j] or lows[i] >= lows[i + j]:
                    is_pivot_low = False
                    break
            pivotl[i] = is_pivot_low

        df['pivoth'] = pivoth
        df['pivotl'] = pivotl

        return df

    def _fit_line(self, points: List[Tuple[int, float]]) -> Optional[Dict]:
        """Fit linear regression to points."""
        if len(points) < 2:
            return None

        x = np.array([p[0] for p in points])
        y = np.array([p[1] for p in points])
        x_norm = x - x[0]

        slope, intercept, r_value, _, _ = scipy_stats.linregress(x_norm, y)
        mean_price = np.mean(y)
        normalized_slope = slope / mean_price if mean_price > 0 else 0

        return {
            'slope': slope,
            'normalized_slope': normalized_slope,
            'intercept': intercept,
            'r2': r_value ** 2,
            'x_offset': x[0]
        }

    def _detect_inverse_flag(self, data: pd.DataFrame, bar_idx: int) -> Optional[Dict]:
        """Detect descending triangle pattern."""
        start_idx = max(0, bar_idx - self.lookback)
        window = data.iloc[start_idx:bar_idx + 1]

        if len(window) < self.lookback // 2:
            return None

        pivot_highs = []
        pivot_lows = []

        for i in range(len(window)):
            abs_idx = start_idx + i
            if window['pivoth'].iloc[i]:
                pivot_highs.append((abs_idx, window['high'].iloc[i]))
            if window['pivotl'].iloc[i]:
                pivot_lows.append((abs_idx, window['low'].iloc[i]))

        if len(pivot_highs) < 2 or len(pivot_lows) < 2:
            return None

        high_fit = self._fit_line(pivot_highs)
        low_fit = self._fit_line(pivot_lows)

        if high_fit is None or low_fit is None:
            return None

        if high_fit['r2'] < self.min_r2 or low_fit['r2'] < self.min_r2:
            return None

        high_slope = high_fit['normalized_slope']
        low_slope = low_fit['normalized_slope']

        # Inverse pattern: declining highs, flat lows
        if high_slope > self.min_high_slope:
            return None  # Highs not declining enough

        if low_slope > self.max_low_slope:
            return None  # Lows rising too much

        # Calculate support level
        current_idx = bar_idx
        low_line_value = low_fit['intercept'] + low_fit['slope'] * (current_idx - low_fit['x_offset'])

        # Check for breakout below support
        current_low = data['low'].iloc[bar_idx]

        if current_low >= low_line_value:
            return None

        return {
            'highs': pivot_highs,
            'lows': pivot_lows,
            'slope_high': high_slope,
            'slope_low': low_slope,
            'r2_high': high_fit['r2'],
            'r2_low': low_fit['r2'],
            'support_level': low_line_value,
            'breakout_bar': bar_idx
        }

    def _calculate_confidence(self, pattern: Dict) -> float:
        """Calculate confidence score."""
        r2_score = (pattern['r2_high'] + pattern['r2_low']) / 2

        num_highs = min(len(pattern['highs']), 4)
        num_lows = min(len(pattern['lows']), 4)
        pivot_score = (num_highs + num_lows) / 8

        slope_diff = pattern['slope_low'] - pattern['slope_high']
        slope_score = min(1.0, abs(slope_diff) / 0.002)

        confidence = (
            0.4 * r2_score +
            0.3 * pivot_score +
            0.3 * max(0, slope_score)
        )

        return min(1.0, max(0.0, confidence))

    def generate_signals(self, data: pd.DataFrame) -> pd.Series:
        """Generate BUY signals on inverse triangle flag breakout."""
        # Auto-detect timeframe
        if self.timeframe == 'auto':
            detected_tf = detect_timeframe(data)
            self._set_params(detected_tf)
        elif self.timeframe in TIMEFRAME_PARAMS:
            self._set_params(self.timeframe)

        signals = pd.Series(0, index=data.index)
        df = self._add_pivots(data)

        min_idx = self.lookback + self.pivot_window

        for i in range(min_idx, len(df)):
            pattern = self._detect_inverse_flag(df, i)

            if pattern:
                confidence = self._calculate_confidence(pattern)
                if confidence >= self.min_confidence:
                    signals.iloc[i] = SignalType.BUY.value

        return signals

    def get_confidence_scores(self, data: pd.DataFrame) -> pd.Series:
        """Return confidence scores for detected patterns."""
        if self.timeframe == 'auto':
            detected_tf = detect_timeframe(data)
            self._set_params(detected_tf)
        elif self.timeframe in TIMEFRAME_PARAMS:
            self._set_params(self.timeframe)

        confidences = pd.Series(0.0, index=data.index)
        df = self._add_pivots(data)

        min_idx = self.lookback + self.pivot_window

        for i in range(min_idx, len(df)):
            pattern = self._detect_inverse_flag(df, i)

            if pattern:
                confidences.iloc[i] = self._calculate_confidence(pattern)

        return confidences
