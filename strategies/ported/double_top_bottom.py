"""
Double Top and Double Bottom Patterns

Ported from patternDetection.js (lines 88-209)

Pattern Description:
- Double Top: Bearish reversal - two peaks at similar height
- Double Bottom: Bullish reversal - two valleys at similar height
- Entry: When price breaks through the support/resistance level
- Target: Distance from peaks/valleys to support/resistance
"""

import pandas as pd
import numpy as np
from strategies.base import BaseStrategy, StrategyMetadata, PatternCategory, SignalType


class DoubleTopStrategy(BaseStrategy):
    """
    Double Top bearish reversal pattern detection and trading.

    Two peaks at similar height (within 2%) followed by price breaking below
    the valley between them.
    """

    def __init__(self, min_confidence: float = 0.7, lookback: int = 20):
        super().__init__(min_confidence=min_confidence, lookback=lookback)
        self.lookback = lookback
        self.min_confidence = min_confidence

    def get_metadata(self) -> StrategyMetadata:
        return StrategyMetadata(
            name="Double Top",
            category=PatternCategory.TECHNICAL,
            description="Bearish reversal - two peaks at similar height",
            version="1.0.0",
            author="PattrenStocks (ported from patternDetection.js)",
            min_candles=20,
            timeframes=['5min', '15min', '30min', '1h', '1d'],
            parameters={'min_confidence': 0.7, 'lookback': 20}
        )

    def generate_signals(self, data: pd.DataFrame) -> pd.Series:
        """Generate BUY signals when double top pattern is detected"""
        signals = pd.Series(0, index=data.index)
        confidences = self.get_confidence_scores(data)
        signals[confidences >= self.min_confidence] = SignalType.BUY.value
        return signals

    def get_confidence_scores(self, data: pd.DataFrame) -> pd.Series:
        """Calculate confidence scores for double top pattern"""
        confidences = pd.Series(0.0, index=data.index)

        if len(data) < self.lookback:
            return confidences

        for i in range(self.lookback, len(data)):
            window = data.iloc[i - self.lookback:i + 1]
            pattern_info = self._detect_pattern(window)
            if pattern_info['detected']:
                confidences.iloc[i] = pattern_info['confidence']

        return confidences

    def _detect_pattern(self, window: pd.DataFrame) -> dict:
        """Detect double top pattern"""
        if len(window) < 20:
            return {'detected': False, 'confidence': 0.0}

        try:
            highs = window['high'].values
            lows = window['low'].values
            closes = window['close'].values

            # Find peaks
            peaks = []
            for i in range(1, len(highs) - 1):
                if highs[i] > highs[i - 1] and highs[i] > highs[i + 1]:
                    peaks.append(i)

            if len(peaks) < 2:
                return {'detected': False, 'confidence': 0.0}

            # Check last two peaks
            for i in range(max(0, len(peaks) - 2), len(peaks) - 1):
                first_peak_idx = peaks[i]
                second_peak_idx = peaks[i + 1]

                first_peak_price = highs[first_peak_idx]
                second_peak_price = highs[second_peak_idx]

                # Peaks should be similar (within 2%)
                price_diff = abs(first_peak_price - second_peak_price)
                avg_price = (first_peak_price + second_peak_price) / 2

                if price_diff / avg_price < 0.02:
                    # Find valley between peaks
                    valley_idx = first_peak_idx
                    valley_price = lows[first_peak_idx]
                    for j in range(first_peak_idx, second_peak_idx + 1):
                        if lows[j] < valley_price:
                            valley_price = lows[j]
                            valley_idx = j

                    current_price = closes[-1]

                    # Confidence based on breakout
                    confidence = 0.6
                    if current_price < valley_price:
                        confidence = 0.9
                    elif current_price < avg_price * 0.98:
                        confidence = 0.75

                    return {
                        'detected': True,
                        'confidence': confidence,
                        'pattern_type': 'double_top',
                        'direction': 'bearish',
                        'first_peak': first_peak_price,
                        'second_peak': second_peak_price,
                        'support_level': valley_price,
                        'target': valley_price - (avg_price - valley_price)
                    }

        except Exception:
            pass

        return {'detected': False, 'confidence': 0.0}


class DoubleBottomStrategy(BaseStrategy):
    """
    Double Bottom bullish reversal pattern detection and trading.

    Two valleys at similar price (within 2%) followed by price breaking above
    the peak between them.
    """

    def __init__(self, min_confidence: float = 0.7, lookback: int = 20):
        super().__init__(min_confidence=min_confidence, lookback=lookback)
        self.lookback = lookback
        self.min_confidence = min_confidence

    def get_metadata(self) -> StrategyMetadata:
        return StrategyMetadata(
            name="Double Bottom",
            category=PatternCategory.TECHNICAL,
            description="Bullish reversal - two valleys at similar price",
            version="1.0.0",
            author="PattrenStocks (ported from patternDetection.js)",
            min_candles=20,
            timeframes=['5min', '15min', '30min', '1h', '1d'],
            parameters={'min_confidence': 0.7, 'lookback': 20}
        )

    def generate_signals(self, data: pd.DataFrame) -> pd.Series:
        """Generate BUY signals when double bottom pattern is detected"""
        signals = pd.Series(0, index=data.index)
        confidences = self.get_confidence_scores(data)
        signals[confidences >= self.min_confidence] = SignalType.BUY.value
        return signals

    def get_confidence_scores(self, data: pd.DataFrame) -> pd.Series:
        """Calculate confidence scores for double bottom pattern"""
        confidences = pd.Series(0.0, index=data.index)

        if len(data) < self.lookback:
            return confidences

        for i in range(self.lookback, len(data)):
            window = data.iloc[i - self.lookback:i + 1]
            pattern_info = self._detect_pattern(window)
            if pattern_info['detected']:
                confidences.iloc[i] = pattern_info['confidence']

        return confidences

    def _detect_pattern(self, window: pd.DataFrame) -> dict:
        """Detect double bottom pattern"""
        if len(window) < 20:
            return {'detected': False, 'confidence': 0.0}

        try:
            lows = window['low'].values
            highs = window['high'].values
            closes = window['close'].values

            # Find valleys
            valleys = []
            for i in range(1, len(lows) - 1):
                if lows[i] < lows[i - 1] and lows[i] < lows[i + 1]:
                    valleys.append(i)

            if len(valleys) < 2:
                return {'detected': False, 'confidence': 0.0}

            # Check last two valleys
            for i in range(max(0, len(valleys) - 2), len(valleys) - 1):
                first_valley_idx = valleys[i]
                second_valley_idx = valleys[i + 1]

                first_valley_price = lows[first_valley_idx]
                second_valley_price = lows[second_valley_idx]

                # Valleys should be similar (within 2%)
                price_diff = abs(first_valley_price - second_valley_price)
                avg_price = (first_valley_price + second_valley_price) / 2

                if price_diff / avg_price < 0.02:
                    # Find peak between valleys
                    peak_idx = first_valley_idx
                    peak_price = highs[first_valley_idx]
                    for j in range(first_valley_idx, second_valley_idx + 1):
                        if highs[j] > peak_price:
                            peak_price = highs[j]
                            peak_idx = j

                    current_price = closes[-1]

                    # Confidence based on breakout
                    confidence = 0.6
                    if current_price > peak_price:
                        confidence = 0.9
                    elif current_price > avg_price * 1.02:
                        confidence = 0.75

                    return {
                        'detected': True,
                        'confidence': confidence,
                        'pattern_type': 'double_bottom',
                        'direction': 'bullish',
                        'first_valley': first_valley_price,
                        'second_valley': second_valley_price,
                        'resistance_level': peak_price,
                        'target': peak_price + (peak_price - avg_price)
                    }

        except Exception:
            pass

        return {'detected': False, 'confidence': 0.0}
