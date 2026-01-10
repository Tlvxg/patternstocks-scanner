"""
Engulfing Patterns - Bullish and Bearish

Ported from patternDetection.js (lines 255-343)

Pattern Description:
- Bullish Engulfing: Previous bearish candle fully engulfed by bullish candle
- Bearish Engulfing: Previous bullish candle fully engulfed by bearish candle
"""

import pandas as pd
import numpy as np
from strategies.base import BaseStrategy, StrategyMetadata, PatternCategory, SignalType


class BullishEngulfingStrategy(BaseStrategy):
    """
    Bullish Engulfing reversal pattern detection.

    A small bearish candle is fully engulfed by a larger bullish candle.
    Indicates strong buying pressure and potential trend reversal.
    """

    def __init__(self, min_confidence: float = 0.7, lookback: int = 2):
        super().__init__(min_confidence=min_confidence, lookback=lookback)
        self.lookback = lookback
        self.min_confidence = min_confidence

    def get_metadata(self) -> StrategyMetadata:
        return StrategyMetadata(
            name="Bullish Engulfing",
            category=PatternCategory.CANDLESTICK,
            description="Bullish reversal - bearish candle engulfed by bullish candle",
            version="1.0.0",
            author="PattrenStocks (ported from patternDetection.js)",
            min_candles=2,
            timeframes=['5min', '15min', '30min', '1h', '1d'],
            parameters={'min_confidence': 0.7, 'lookback': 2}
        )

    def generate_signals(self, data: pd.DataFrame) -> pd.Series:
        """Generate BUY signals when bullish engulfing is detected"""
        signals = pd.Series(0, index=data.index)
        confidences = self.get_confidence_scores(data)
        signals[confidences >= self.min_confidence] = SignalType.BUY.value
        return signals

    def get_confidence_scores(self, data: pd.DataFrame) -> pd.Series:
        """Calculate confidence scores for bullish engulfing pattern"""
        confidences = pd.Series(0.0, index=data.index)

        for i in range(1, len(data)):
            prev_candle = data.iloc[i - 1]
            curr_candle = data.iloc[i]

            # Previous candle should be bearish (close < open)
            prev_bearish = prev_candle['close'] < prev_candle['open']

            # Current candle should be bullish (close > open)
            curr_bullish = curr_candle['close'] > curr_candle['open']

            if not (prev_bearish and curr_bullish):
                continue

            # Current open should be <= previous close
            # Current close should be >= previous open
            if (curr_candle['open'] <= prev_candle['close'] and
                curr_candle['close'] >= prev_candle['open']):

                # Calculate body sizes
                prev_body = abs(prev_candle['close'] - prev_candle['open'])
                curr_body = abs(curr_candle['close'] - curr_candle['open'])

                # Current body should be significantly larger
                if curr_body > prev_body:
                    confidence = 0.85
                    confidences.iloc[i] = confidence

        return confidences


class BearishEngulfingStrategy(BaseStrategy):
    """
    Bearish Engulfing reversal pattern detection.

    A small bullish candle is fully engulfed by a larger bearish candle.
    Indicates strong selling pressure and potential trend reversal.
    """

    def __init__(self, min_confidence: float = 0.7, lookback: int = 2):
        super().__init__(min_confidence=min_confidence, lookback=lookback)
        self.lookback = lookback
        self.min_confidence = min_confidence

    def get_metadata(self) -> StrategyMetadata:
        return StrategyMetadata(
            name="Bearish Engulfing",
            category=PatternCategory.CANDLESTICK,
            description="Bearish reversal - bullish candle engulfed by bearish candle",
            version="1.0.0",
            author="PattrenStocks (ported from patternDetection.js)",
            min_candles=2,
            timeframes=['5min', '15min', '30min', '1h', '1d'],
            parameters={'min_confidence': 0.7, 'lookback': 2}
        )

    def generate_signals(self, data: pd.DataFrame) -> pd.Series:
        """Generate BUY signals when bearish engulfing is detected"""
        signals = pd.Series(0, index=data.index)
        confidences = self.get_confidence_scores(data)
        signals[confidences >= self.min_confidence] = SignalType.BUY.value
        return signals

    def get_confidence_scores(self, data: pd.DataFrame) -> pd.Series:
        """Calculate confidence scores for bearish engulfing pattern"""
        confidences = pd.Series(0.0, index=data.index)

        for i in range(1, len(data)):
            prev_candle = data.iloc[i - 1]
            curr_candle = data.iloc[i]

            # Previous candle should be bullish (close > open)
            prev_bullish = prev_candle['close'] > prev_candle['open']

            # Current candle should be bearish (close < open)
            curr_bearish = curr_candle['close'] < curr_candle['open']

            if not (prev_bullish and curr_bearish):
                continue

            # Current open should be >= previous close
            # Current close should be <= previous open
            if (curr_candle['open'] >= prev_candle['close'] and
                curr_candle['close'] <= prev_candle['open']):

                # Calculate body sizes
                prev_body = abs(prev_candle['close'] - prev_candle['open'])
                curr_body = abs(curr_candle['close'] - curr_candle['open'])

                # Current body should be significantly larger
                if curr_body > prev_body:
                    confidence = 0.85
                    confidences.iloc[i] = confidence

        return confidences
