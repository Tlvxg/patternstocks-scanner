"""
BaseStrategy - Abstract base class for ALL trading strategies

This is the foundation of the generic testing framework.
ANY strategy that implements these 3 methods can be tested automatically.
"""

from abc import ABC, abstractmethod
from typing import Dict, List, Any
import pandas as pd
from dataclasses import dataclass
from enum import Enum


class SignalType(Enum):
    """Trading signal types"""
    BUY = 1
    SELL = -1
    HOLD = 0


class PatternCategory(Enum):
    """Pattern categories"""
    TECHNICAL = "technical"
    CANDLESTICK = "candlestick"
    VOLUME = "volume"
    CUSTOM_AI = "custom_ai"


@dataclass
class StrategyMetadata:
    """Strategy registration metadata"""
    name: str
    category: PatternCategory
    description: str
    version: str = "1.0.0"
    author: str = "PattrenStocks"
    min_candles: int = 20
    timeframes: List[str] = None
    parameters: Dict[str, Any] = None

    def __post_init__(self):
        if self.timeframes is None:
            self.timeframes = ['5min', '15min', '30min', '1h', '1d']
        if self.parameters is None:
            self.parameters = {}


class BaseStrategy(ABC):
    """
    Abstract base class for ALL trading strategies.

    Design Philosophy:
    - Stateless: Each call is independent
    - Generic: Works with ANY OHLCV data
    - Vectorized: Operates on entire DataFrame for performance
    - Testable: Clear input/output contracts

    To create a new strategy:
    1. Inherit from BaseStrategy
    2. Implement get_metadata() - Return strategy info
    3. Implement generate_signals() - Return buy/sell/hold signals
    4. Implement get_confidence_scores() - Return confidence 0.0-1.0
    """

    def __init__(self, **kwargs):
        """
        Initialize strategy with parameters.

        Args:
            **kwargs: Strategy-specific parameters
        """
        self.params = kwargs
        self._validate_params()

    def _validate_params(self):
        """Override to validate parameters in subclass"""
        pass

    @abstractmethod
    def get_metadata(self) -> StrategyMetadata:
        """
        Return strategy metadata.

        Returns:
            StrategyMetadata with strategy information

        Example:
            def get_metadata(self) -> StrategyMetadata:
                return StrategyMetadata(
                    name="Bull Flag",
                    category=PatternCategory.TECHNICAL,
                    description="Bullish continuation pattern",
                    version="1.0.0",
                    min_candles=20,
                    timeframes=['15min', '30min', '1h', '1d'],
                    parameters={'min_confidence': 0.7}
                )
        """
        pass

    @abstractmethod
    def generate_signals(self, data: pd.DataFrame) -> pd.Series:
        """
        Generate trading signals for OHLCV data.

        This is the core strategy logic. It must return a Series with
        buy/sell/hold signals based on your pattern detection algorithm.

        Args:
            data: DataFrame with columns ['open', 'high', 'low', 'close', 'volume']
                  Must have DatetimeIndex
                  Expected minimum rows: strategy's min_candles

        Returns:
            pd.Series with same index as input data
            Values: 1 (BUY), -1 (SELL), 0 (HOLD)

        Example:
            def generate_signals(self, data: pd.DataFrame) -> pd.Series:
                signals = pd.Series(0, index=data.index)

                for i in range(self.lookback, len(data)):
                    window = data.iloc[i-self.lookback:i+1]
                    if self._detect_pattern(window):
                        signals.iloc[i] = SignalType.BUY.value

                return signals
        """
        pass

    @abstractmethod
    def get_confidence_scores(self, data: pd.DataFrame) -> pd.Series:
        """
        Return confidence scores for each signal.

        Confidence reflects how strong/reliable the signal is.
        Used by backtester to filter low-confidence signals.

        Args:
            data: Same DataFrame as generate_signals()

        Returns:
            pd.Series with same index as input data
            Values: 0.0 (no confidence) to 1.0 (maximum confidence)

        Example:
            def get_confidence_scores(self, data: pd.DataFrame) -> pd.Series:
                confidences = pd.Series(0.0, index=data.index)

                for i in range(self.lookback, len(data)):
                    window = data.iloc[i-self.lookback:i+1]
                    pattern = self._detect_pattern(window)
                    if pattern['detected']:
                        confidences.iloc[i] = pattern['confidence']

                return confidences
        """
        pass

    def validate_data(self, data: pd.DataFrame) -> bool:
        """
        Validate that input data has required columns and structure.

        Args:
            data: Input DataFrame

        Returns:
            bool: True if valid, raises ValueError otherwise
        """
        required_cols = ['open', 'high', 'low', 'close', 'volume']

        # Check columns
        for col in required_cols:
            if col not in data.columns:
                raise ValueError(f"Missing required column: {col}")

        # Check index
        if not isinstance(data.index, pd.DatetimeIndex):
            raise ValueError("DataFrame index must be DatetimeIndex")

        # Check minimum rows
        metadata = self.get_metadata()
        if len(data) < metadata.min_candles:
            raise ValueError(
                f"Not enough data. Minimum {metadata.min_candles} candles required, "
                f"got {len(data)}"
            )

        return True

    def preprocess_data(self, data: pd.DataFrame) -> pd.DataFrame:
        """
        Optional: Preprocess data before signal generation.

        Override this method if you need to add indicators or normalize data.

        Args:
            data: Input DataFrame

        Returns:
            Processed DataFrame

        Example:
            def preprocess_data(self, data: pd.DataFrame) -> pd.DataFrame:
                data = data.copy()
                data['sma_20'] = data['close'].rolling(20).mean()
                data['atr'] = self._calculate_atr(data)
                return data
        """
        return data

    def __repr__(self) -> str:
        metadata = self.get_metadata()
        return f"<{metadata.name} Strategy v{metadata.version}>"


# Example implementation for reference
class DummyStrategy(BaseStrategy):
    """Dummy strategy that just returns random signals (for testing)"""

    def get_metadata(self) -> StrategyMetadata:
        return StrategyMetadata(
            name="Dummy Strategy",
            category=PatternCategory.CUSTOM_AI,
            description="Dummy strategy for testing (always returns HOLD)",
            version="1.0.0",
            min_candles=1,
            timeframes=['5min', '1h', '1d']
        )

    def generate_signals(self, data: pd.DataFrame) -> pd.Series:
        """Always returns HOLD"""
        return pd.Series(0, index=data.index)

    def get_confidence_scores(self, data: pd.DataFrame) -> pd.Series:
        """Always returns 0.5 confidence"""
        return pd.Series(0.5, index=data.index)
