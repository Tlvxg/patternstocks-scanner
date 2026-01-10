"""
Doji and Hammer Candlestick Patterns

Ported from patternDetection.js (lines 214-397)

Pattern Description:
- Doji: Indecision candle - open and close at similar prices with long wicks
- Hammer: Reversal candle - small body with long lower wick (bullish)
"""

import pandas as pd
import numpy as np
from strategies.base import BaseStrategy, StrategyMetadata, PatternCategory, SignalType


class DojiStrategy(BaseStrategy):
    """
    Doji candlestick pattern detection.

    Doji indicates indecision in the market - open and close at similar prices
    with long wicks above and below the body.
    """

    def __init__(self, min_confidence: float = 0.7, lookback: int = 5):
        super().__init__(min_confidence=min_confidence, lookback=lookback)
        self.lookback = lookback
        self.min_confidence = min_confidence

    def get_metadata(self) -> StrategyMetadata:
        return StrategyMetadata(
            name="Doji",
            category=PatternCategory.CANDLESTICK,
            description="Indecision candle with long wicks and similar open/close",
            version="1.0.0",
            author="PattrenStocks (ported from patternDetection.js)",
            min_candles=5,
            timeframes=['5min', '15min', '30min', '1h', '1d'],
            parameters={'min_confidence': 0.7, 'lookback': 5}
        )

    def generate_signals(self, data: pd.DataFrame) -> pd.Series:
        """Generate BUY signals when doji pattern is detected"""
        signals = pd.Series(0, index=data.index)
        confidences = self.get_confidence_scores(data)
        signals[confidences >= self.min_confidence] = SignalType.BUY.value
        return signals

    def get_confidence_scores(self, data: pd.DataFrame) -> pd.Series:
        """Calculate confidence scores for doji pattern"""
        confidences = pd.Series(0.0, index=data.index)

        for i in range(len(data)):
            if i == 0:
                continue

            row = data.iloc[i]
            open_price = row['open']
            close_price = row['close']
            high = row['high']
            low = row['low']

            # Doji: open and close at similar prices
            body_height = abs(close_price - open_price)
            total_height = high - low

            if total_height == 0:
                continue

            body_ratio = body_height / total_height

            # Doji should have small body (< 10% of total height)
            # and long wicks (total height > 5x the body)
            if body_ratio < 0.1 and total_height > body_height * 5:
                # Calculate wicks
                upper_wick = high - max(open_price, close_price)
                lower_wick = min(open_price, close_price) - low

                # Both wicks should be significant
                if upper_wick > body_height * 2 and lower_wick > body_height * 2:
                    confidence = 0.9
                else:
                    confidence = 0.7

                confidences.iloc[i] = confidence

        return confidences

    def _detect_pattern(self, candle: pd.Series) -> dict:
        """Check if candle is a doji"""
        open_price = candle['open']
        close_price = candle['close']
        high = candle['high']
        low = candle['low']

        body_height = abs(close_price - open_price)
        total_height = high - low

        if total_height == 0:
            return {'detected': False, 'confidence': 0.0}

        body_ratio = body_height / total_height

        if body_ratio < 0.1 and total_height > body_height * 5:
            return {'detected': True, 'confidence': 0.85, 'pattern_type': 'doji'}

        return {'detected': False, 'confidence': 0.0}


class HammerStrategy(BaseStrategy):
    """
    Hammer candlestick pattern detection.

    Bullish reversal pattern - small body (at top) with long lower wick.
    Indicates rejection of lower prices and buying pressure.
    """

    def __init__(self, min_confidence: float = 0.7, lookback: int = 5):
        super().__init__(min_confidence=min_confidence, lookback=lookback)
        self.lookback = lookback
        self.min_confidence = min_confidence

    def get_metadata(self) -> StrategyMetadata:
        return StrategyMetadata(
            name="Hammer",
            category=PatternCategory.CANDLESTICK,
            description="Bullish reversal - small body with long lower wick",
            version="1.0.0",
            author="PattrenStocks (ported from patternDetection.js)",
            min_candles=5,
            timeframes=['5min', '15min', '30min', '1h', '1d'],
            parameters={'min_confidence': 0.7, 'lookback': 5}
        )

    def generate_signals(self, data: pd.DataFrame) -> pd.Series:
        """Generate BUY signals when hammer pattern is detected"""
        signals = pd.Series(0, index=data.index)
        confidences = self.get_confidence_scores(data)
        signals[confidences >= self.min_confidence] = SignalType.BUY.value
        return signals

    def get_confidence_scores(self, data: pd.DataFrame) -> pd.Series:
        """Calculate confidence scores for hammer pattern"""
        confidences = pd.Series(0.0, index=data.index)

        for i in range(len(data)):
            if i == 0:
                continue

            row = data.iloc[i]
            open_price = row['open']
            close_price = row['close']
            high = row['high']
            low = row['low']

            # Hammer: small body at top, long lower wick
            body_height = abs(close_price - open_price)
            total_height = high - low

            if total_height == 0:
                continue

            # Body should be small (< 30% of total)
            body_ratio = body_height / total_height

            # Wick at bottom should be long (at least 2x body)
            lower_wick = min(open_price, close_price) - low
            upper_wick = high - max(open_price, close_price)

            if body_ratio < 0.3 and lower_wick > body_height * 2 and upper_wick < body_height:
                confidence = 0.85
                confidences.iloc[i] = confidence

        return confidences

    def _detect_pattern(self, candle: pd.Series) -> dict:
        """Check if candle is a hammer"""
        open_price = candle['open']
        close_price = candle['close']
        high = candle['high']
        low = candle['low']

        body_height = abs(close_price - open_price)
        total_height = high - low

        if total_height == 0:
            return {'detected': False, 'confidence': 0.0}

        body_ratio = body_height / total_height
        lower_wick = min(open_price, close_price) - low
        upper_wick = high - max(open_price, close_price)

        if body_ratio < 0.3 and lower_wick > body_height * 2 and upper_wick < body_height:
            return {'detected': True, 'confidence': 0.85, 'pattern_type': 'hammer'}

        return {'detected': False, 'confidence': 0.0}
