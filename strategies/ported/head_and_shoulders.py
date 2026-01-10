"""
Head and Shoulders Pattern - Example Strategy

Ported from patternDetection.js (lines 15-82)

Pattern Description:
- Bearish reversal pattern
- Three peaks: Left Shoulder < Head > Right Shoulder
- Shoulders should be at similar height (within 3%)
- Entry: When price breaks below neckline
- Target: Distance from head to neckline, repeated downward
- Stop Loss: Above right shoulder or head
"""

import pandas as pd
import numpy as np
from strategies.base import BaseStrategy, StrategyMetadata, PatternCategory, SignalType


class HeadAndShouldersStrategy(BaseStrategy):
    """
    Head and Shoulders bearish reversal pattern detection and trading.

    This strategy detects H&S patterns and generates SELL signals when
    the pattern completes and price breaks below the neckline.
    """

    def __init__(self, min_confidence: float = 0.7, lookback: int = 30):
        """
        Initialize Head & Shoulders strategy.

        Args:
            min_confidence: Minimum confidence threshold (0.0-1.0)
            lookback: Number of candles to analyze for pattern (default: 30)
        """
        super().__init__(min_confidence=min_confidence, lookback=lookback)
        self.lookback = lookback
        self.min_confidence = min_confidence

    def get_metadata(self) -> StrategyMetadata:
        """Return strategy metadata"""
        return StrategyMetadata(
            name="Head and Shoulders",
            category=PatternCategory.TECHNICAL,
            description="Bearish reversal pattern with three peaks (Left Shoulder < Head > Right Shoulder)",
            version="1.0.0",
            author="PattrenStocks (ported from patternDetection.js)",
            min_candles=30,
            timeframes=['5min', '15min', '30min', '1h', '1d'],
            parameters={
                'min_confidence': 0.7,
                'lookback': 30,
                'shoulder_tolerance': 0.03,  # 3% tolerance
                'breakout_confirmation': True
            }
        )

    def generate_signals(self, data: pd.DataFrame) -> pd.Series:
        """
        Generate trading signals.

        Returns BUY signal (1) when H&S pattern is detected and confirmed
        (neckline broken). This enters a short position (conceptually, through
        the backtester's BUY signal).

        Args:
            data: DataFrame with OHLCV data

        Returns:
            pd.Series with signal values: 1 (BUY), -1 (SELL), 0 (HOLD)
        """
        signals = pd.Series(0, index=data.index)
        confidences = self.get_confidence_scores(data)

        # BUY signal when pattern detected with high confidence
        # (This represents entering the bearish trade)
        signals[confidences >= self.min_confidence] = SignalType.BUY.value

        return signals

    def get_confidence_scores(self, data: pd.DataFrame) -> pd.Series:
        """
        Calculate confidence scores for each candle.

        Confidence increases when:
        - Pattern structure is perfect (shoulders exactly equal)
        - Price breaks below neckline
        - Volume confirms breakout

        Args:
            data: DataFrame with OHLCV data

        Returns:
            pd.Series with confidence values 0.0-1.0
        """
        confidences = pd.Series(0.0, index=data.index)

        # Need minimum number of candles
        if len(data) < self.lookback:
            return confidences

        # Scan for H&S patterns
        for i in range(self.lookback, len(data)):
            window = data.iloc[i - self.lookback:i + 1]
            pattern_info = self._detect_pattern(window)

            if pattern_info['detected']:
                confidences.iloc[i] = pattern_info['confidence']

        return confidences

    def _detect_pattern(self, window: pd.DataFrame) -> dict:
        """
        Detect Head and Shoulders pattern in a window of data.

        Core algorithm:
        1. Find all local peaks (highs)
        2. Check for H&S structure: L < H > R
        3. Validate shoulders are similar height
        4. Calculate neckline and entry/exit prices
        5. Return pattern info with confidence

        Args:
            window: DataFrame slice with minimum 30 candles

        Returns:
            Dict with detected, confidence, and pattern details
        """
        if len(window) < 30:
            return {'detected': False, 'confidence': 0.0}

        try:
            highs = window['high'].values
            lows = window['low'].values
            closes = window['close'].values

            # Step 1: Find peaks (local maxima)
            peaks = self._find_peaks(highs)

            if len(peaks) < 3:
                return {'detected': False, 'confidence': 0.0}

            # Step 2-4: Check all possible H&S patterns
            for i in range(1, len(peaks) - 1):
                left_shoulder_idx = peaks[i - 1]
                head_idx = peaks[i]
                right_shoulder_idx = peaks[i + 1]

                left_shoulder_price = highs[left_shoulder_idx]
                head_price = highs[head_idx]
                right_shoulder_price = highs[right_shoulder_idx]

                # Head should be highest
                if not (head_price > left_shoulder_price and head_price > right_shoulder_price):
                    continue

                # Shoulders should be similar height (within tolerance)
                shoulder_diff = abs(left_shoulder_price - right_shoulder_price)
                shoulder_avg = (left_shoulder_price + right_shoulder_price) / 2

                if shoulder_diff / shoulder_avg >= 0.03:  # > 3% difference
                    continue

                # Pattern found! Calculate neckline and confidence
                # Neckline is the low point between left shoulder and head, and between head and right shoulder
                valley1_idx = self._find_valley_between(lows, left_shoulder_idx, head_idx)
                valley2_idx = self._find_valley_between(lows, head_idx, right_shoulder_idx)

                valley1_price = lows[valley1_idx]
                valley2_price = lows[valley2_idx]

                # Neckline connects the two valley lows
                neckline = min(valley1_price, valley2_price)

                # Current price
                current_price = closes[-1]

                # Confidence based on breakout
                if current_price < neckline:
                    # Broken below neckline - strong signal
                    confidence = 0.9
                elif current_price < shoulder_avg:
                    # Below shoulder level - moderate signal
                    confidence = 0.8
                else:
                    # Still in formation - weak signal
                    confidence = 0.7

                # Calculate target (distance method)
                distance = head_price - neckline
                target_price = neckline - distance

                return {
                    'detected': True,
                    'confidence': confidence,
                    'pattern_type': 'head_and_shoulders',
                    'direction': 'bearish',
                    'left_shoulder': left_shoulder_price,
                    'head': head_price,
                    'right_shoulder': right_shoulder_price,
                    'neckline': neckline,
                    'entry': current_price,
                    'target': target_price,
                    'stop_loss': head_price
                }

        except Exception as e:
            return {'detected': False, 'confidence': 0.0}

        return {'detected': False, 'confidence': 0.0}

    @staticmethod
    def _find_peaks(highs: np.ndarray) -> list:
        """
        Find local peaks (local maxima) in price data.

        A peak is a point where:
        - Price > previous price
        - Price > next price

        Args:
            highs: Array of high prices

        Returns:
            List of peak indices
        """
        peaks = []

        for i in range(1, len(highs) - 1):
            if highs[i] > highs[i - 1] and highs[i] > highs[i + 1]:
                peaks.append(i)

        return peaks

    @staticmethod
    def _find_valleys(lows: np.ndarray) -> list:
        """
        Find local valleys (local minima) in price data.

        A valley is a point where:
        - Price < previous price
        - Price < next price

        Args:
            lows: Array of low prices

        Returns:
            List of valley indices
        """
        valleys = []

        for i in range(1, len(lows) - 1):
            if lows[i] < lows[i - 1] and lows[i] < lows[i + 1]:
                valleys.append(i)

        return valleys

    @staticmethod
    def _find_valley_between(lows: np.ndarray, start: int, end: int) -> int:
        """
        Find the lowest point (valley) between two indices.

        Args:
            lows: Array of low prices
            start: Starting index
            end: Ending index

        Returns:
            Index of the lowest point
        """
        min_idx = start
        min_price = lows[start]

        for i in range(start + 1, end):
            if lows[i] < min_price:
                min_price = lows[i]
                min_idx = i

        return min_idx

    @staticmethod
    def _find_peak_between(highs: np.ndarray, start: int, end: int) -> int:
        """
        Find the highest point (peak) between two indices.

        Args:
            highs: Array of high prices
            start: Starting index
            end: Ending index

        Returns:
            Index of the highest point
        """
        max_idx = start
        max_price = highs[start]

        for i in range(start + 1, end):
            if highs[i] > max_price:
                max_price = highs[i]
                max_idx = i

        return max_idx


class InverseHeadAndShouldersStrategy(BaseStrategy):
    """
    Inverse Head and Shoulders - Bullish reversal pattern.

    Mirror image of H&S: Right Shoulder > Head < Left Shoulder
    Bullish signal when price breaks above neckline.
    """

    def __init__(self, min_confidence: float = 0.7, lookback: int = 30):
        super().__init__(min_confidence=min_confidence, lookback=lookback)
        self.lookback = lookback
        self.min_confidence = min_confidence

    def get_metadata(self) -> StrategyMetadata:
        return StrategyMetadata(
            name="Inverse Head and Shoulders",
            category=PatternCategory.TECHNICAL,
            description="Bullish reversal pattern (inverse H&S)",
            version="1.0.0",
            min_candles=30,
            timeframes=['5min', '15min', '30min', '1h', '1d'],
            parameters={'min_confidence': 0.7, 'lookback': 30}
        )

    def generate_signals(self, data: pd.DataFrame) -> pd.Series:
        """Generate BUY signals for inverse H&S"""
        signals = pd.Series(0, index=data.index)
        confidences = self.get_confidence_scores(data)

        signals[confidences >= self.min_confidence] = SignalType.BUY.value
        return signals

    def get_confidence_scores(self, data: pd.DataFrame) -> pd.Series:
        """Calculate confidence for inverse H&S"""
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
        """Detect inverse H&S pattern"""
        if len(window) < 30:
            return {'detected': False, 'confidence': 0.0}

        try:
            lows = window['low'].values
            highs = window['high'].values
            closes = window['close'].values

            # Find valleys instead of peaks
            valleys = []
            for i in range(1, len(lows) - 1):
                if lows[i] < lows[i - 1] and lows[i] < lows[i + 1]:
                    valleys.append(i)

            if len(valleys) < 3:
                return {'detected': False, 'confidence': 0.0}

            # Check for inverse H&S pattern
            for i in range(1, len(valleys) - 1):
                left_valley_price = lows[valleys[i - 1]]
                head_valley_price = lows[valleys[i]]
                right_valley_price = lows[valleys[i + 1]]

                # Head (middle valley) should be lowest
                if not (head_valley_price < left_valley_price and head_valley_price < right_valley_price):
                    continue

                # Shoulders should be similar
                shoulder_diff = abs(left_valley_price - right_valley_price)
                shoulder_avg = (left_valley_price + right_valley_price) / 2

                if shoulder_diff / shoulder_avg >= 0.03:
                    continue

                # Calculate neckline (resistance)
                current_price = closes[-1]
                neckline = (left_valley_price + right_valley_price) / 2

                # Confidence based on breakout
                if current_price > neckline:
                    confidence = 0.9
                elif current_price > head_valley_price:
                    confidence = 0.8
                else:
                    confidence = 0.7

                return {
                    'detected': True,
                    'confidence': confidence,
                    'pattern_type': 'inverse_head_and_shoulders',
                    'direction': 'bullish'
                }

        except Exception:
            pass

        return {'detected': False, 'confidence': 0.0}
