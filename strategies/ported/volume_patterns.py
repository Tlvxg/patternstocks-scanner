"""
Volume Patterns - Volume Spike and Volume Breakout

Ported from patternDetection.js (lines 401-569)

Pattern Description:
- Volume Spike: Significantly higher volume on price move
- Volume Breakout: Price breakout with confirming volume increase
"""

import pandas as pd
import numpy as np
from strategies.base import BaseStrategy, StrategyMetadata, PatternCategory, SignalType


class VolumeSpikeStrategy(BaseStrategy):
    """
    Volume Spike pattern detection.

    Detects when volume is significantly higher than average,
    indicating increased interest in the stock.
    """

    def __init__(self, min_confidence: float = 0.7, lookback: int = 20):
        super().__init__(min_confidence=min_confidence, lookback=lookback)
        self.lookback = lookback
        self.min_confidence = min_confidence

    def get_metadata(self) -> StrategyMetadata:
        return StrategyMetadata(
            name="Volume Spike",
            category=PatternCategory.VOLUME,
            description="Volume spike indicating increased market interest",
            version="1.0.0",
            author="PattrenStocks (ported from patternDetection.js)",
            min_candles=20,
            timeframes=['5min', '15min', '30min', '1h', '1d'],
            parameters={'min_confidence': 0.7, 'lookback': 20}
        )

    def generate_signals(self, data: pd.DataFrame) -> pd.Series:
        """Generate BUY signals when volume spike is detected"""
        signals = pd.Series(0, index=data.index)
        confidences = self.get_confidence_scores(data)
        signals[confidences >= self.min_confidence] = SignalType.BUY.value
        return signals

    def get_confidence_scores(self, data: pd.DataFrame) -> pd.Series:
        """Calculate confidence scores for volume spike pattern"""
        confidences = pd.Series(0.0, index=data.index)

        if len(data) < self.lookback:
            return confidences

        for i in range(self.lookback, len(data)):
            window = data.iloc[i - self.lookback:i + 1]

            # Current volume
            curr_volume = window.iloc[-1]['volume']

            # Average volume of previous candles
            avg_volume = window.iloc[:-1]['volume'].mean()

            if avg_volume == 0:
                continue

            # Volume spike if current > 1.5x average
            volume_ratio = curr_volume / avg_volume

            if volume_ratio > 1.5:
                # Higher confidence for bigger spikes
                confidence = min(0.9, 0.6 + (volume_ratio - 1.5) * 0.2)
                confidences.iloc[i] = confidence

        return confidences


class VolumeBreakoutStrategy(BaseStrategy):
    """
    Volume Breakout pattern detection.

    Detects price breakouts (breaking above/below key levels)
    with confirming volume increase.
    """

    def __init__(self, min_confidence: float = 0.7, lookback: int = 20):
        super().__init__(min_confidence=min_confidence, lookback=lookback)
        self.lookback = lookback
        self.min_confidence = min_confidence

    def get_metadata(self) -> StrategyMetadata:
        return StrategyMetadata(
            name="Volume Breakout",
            category=PatternCategory.VOLUME,
            description="Price breakout with confirming volume increase",
            version="1.0.0",
            author="PattrenStocks (ported from patternDetection.js)",
            min_candles=20,
            timeframes=['5min', '15min', '30min', '1h', '1d'],
            parameters={'min_confidence': 0.7, 'lookback': 20}
        )

    def generate_signals(self, data: pd.DataFrame) -> pd.Series:
        """Generate BUY signals when volume breakout is detected"""
        signals = pd.Series(0, index=data.index)
        confidences = self.get_confidence_scores(data)
        signals[confidences >= self.min_confidence] = SignalType.BUY.value
        return signals

    def get_confidence_scores(self, data: pd.DataFrame) -> pd.Series:
        """Calculate confidence scores for volume breakout pattern"""
        confidences = pd.Series(0.0, index=data.index)

        if len(data) < self.lookback:
            return confidences

        for i in range(self.lookback, len(data)):
            window = data.iloc[i - self.lookback:i + 1]

            # Current values
            curr_close = window.iloc[-1]['close']
            curr_volume = window.iloc[-1]['volume']
            curr_high = window.iloc[-1]['high']

            # Historical values
            prev_window = window.iloc[:-1]
            resistance = prev_window['high'].max()
            support = prev_window['low'].min()
            avg_volume = prev_window['volume'].mean()
            avg_close = prev_window['close'].mean()

            if avg_volume == 0 or avg_close == 0:
                continue

            # Check for breakout
            volume_ratio = curr_volume / avg_volume
            bullish_breakout = curr_close > resistance
            bearish_breakout = curr_close < support

            # Confidence increases if:
            # 1. Price breaks above resistance with volume > 1.5x average
            # 2. Breakout is clean (large move)
            if bullish_breakout and volume_ratio > 1.5:
                breakout_size = (curr_close - resistance) / resistance
                confidence = min(0.9, 0.7 + breakout_size * 10)
                confidences.iloc[i] = confidence

            elif bearish_breakout and volume_ratio > 1.5:
                breakout_size = (support - curr_close) / support
                confidence = min(0.9, 0.7 + breakout_size * 10)
                confidences.iloc[i] = confidence

        return confidences
