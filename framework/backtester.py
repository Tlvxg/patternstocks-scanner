"""
Backtesting Engine - VectorBT-based Strategy Validation

Clean, simple backtester using VectorBT's built-in capabilities.
"""

import pandas as pd
import numpy as np
from dataclasses import dataclass, field
from typing import Dict, Optional, Any
import logging
import vectorbt as vbt

from strategies.base import BaseStrategy
import config

logger = logging.getLogger(__name__)


@dataclass
class BacktestConfig:
    """Backtesting configuration"""
    initial_cash: float = config.INITIAL_CASH
    commission: float = config.COMMISSION
    slippage: float = config.SLIPPAGE
    hold_period: int = config.HOLD_PERIOD
    stop_loss: float = config.STOP_LOSS
    take_profit: float = config.TAKE_PROFIT
    use_sl_tp: bool = config.USE_SL_TP


@dataclass
class BacktestResults:
    """Results from backtest - directly from VectorBT stats"""
    total_return: float = 0.0
    sharpe_ratio: float = 0.0
    max_drawdown: float = 0.0
    win_rate: float = 0.0
    total_trades: int = 0
    profit_factor: float = 0.0

    # Trade metrics
    avg_win: float = 0.0
    avg_loss: float = 0.0
    best_trade: float = 0.0
    worst_trade: float = 0.0

    # VectorBT portfolio reference (for plotting)
    portfolio: Any = field(default=None, repr=False)

    def to_dict(self) -> Dict:
        return {
            'total_return': self.total_return,
            'sharpe_ratio': self.sharpe_ratio,
            'max_drawdown': self.max_drawdown,
            'win_rate': self.win_rate,
            'total_trades': self.total_trades,
            'profit_factor': self.profit_factor,
            'avg_win': self.avg_win,
            'avg_loss': self.avg_loss,
            'best_trade': self.best_trade,
            'worst_trade': self.worst_trade,
        }

    def passes_threshold(self) -> bool:
        """Check if results pass production thresholds"""
        return (
            self.win_rate >= config.MIN_WIN_RATE and
            self.total_trades >= config.MIN_TRADES and
            self.sharpe_ratio >= config.MIN_SHARPE
        )


class Backtester:
    """VectorBT-based backtester"""

    def __init__(self, cfg: Optional[BacktestConfig] = None):
        self.config = cfg or BacktestConfig()
        logger.info(f"Backtester initialized: {self.config}")

    def run(self, strategy: BaseStrategy, data: pd.DataFrame) -> BacktestResults:
        """
        Run backtest using VectorBT.

        Args:
            strategy: Strategy implementing BaseStrategy
            data: OHLCV DataFrame

        Returns:
            BacktestResults with metrics and portfolio reference
        """
        # Validate and preprocess
        strategy.validate_data(data)
        data = strategy.preprocess_data(data)

        # Generate signals
        signals = strategy.generate_signals(data)
        confidences = strategy.get_confidence_scores(data)

        # Filter by confidence
        signals = signals * (confidences >= config.MIN_CONFIDENCE)

        # Convert to entries/exits
        long_entries = (signals == 1)
        short_entries = (signals == -1)

        buy_count = long_entries.sum()
        sell_count = short_entries.sum()
        logger.info(f"Signals: {buy_count} BUY (long), {sell_count} SELL (short)")

        # Determine strategy type
        if buy_count > 0 and sell_count == 0:
            # Long-only strategy
            pf = self._build_portfolio(data['close'], long_entries, pd.Series(False, index=data.index))
        elif sell_count > 0 and buy_count == 0:
            # Short-only strategy
            pf = self._build_short_portfolio(data['close'], short_entries)
        elif buy_count > 0 and sell_count > 0:
            # Mixed: treat -1 as exit signals for long positions
            pf = self._build_portfolio(data['close'], long_entries, short_entries)
        else:
            # No signals
            pf = self._build_portfolio(data['close'], long_entries, pd.Series(False, index=data.index))

        # Extract results
        return self._extract_results(pf)

    def _build_portfolio(
        self,
        close: pd.Series,
        entries: pd.Series,
        exits: pd.Series
    ) -> vbt.Portfolio:
        """Build VectorBT portfolio with optional SL/TP"""

        has_exits = exits.sum() > 0

        # Common parameters
        common_params = {
            'close': close,
            'entries': entries,
            'init_cash': self.config.initial_cash,
            'fees': self.config.commission,
            'slippage': self.config.slippage,
            'freq': 'D'
        }

        # Add SL/TP if enabled
        if self.config.use_sl_tp:
            common_params['sl_stop'] = self.config.stop_loss
            common_params['tp_stop'] = self.config.take_profit
            logger.info(f"Using SL: {self.config.stop_loss*100:.1f}%, TP: {self.config.take_profit*100:.1f}%")

        if has_exits:
            # Use strategy exits (SL/TP will still apply if enabled)
            common_params['exits'] = exits
            pf = vbt.Portfolio.from_signals(**common_params)
        else:
            # Time-based exit + SL/TP
            exit_signals = entries.shift(self.config.hold_period).fillna(False).astype(bool)
            common_params['exits'] = exit_signals
            pf = vbt.Portfolio.from_signals(**common_params)
            logger.info(f"Using time-based exit: {self.config.hold_period} days")

        return pf

    def _build_short_portfolio(
        self,
        close: pd.Series,
        short_entries: pd.Series
    ) -> vbt.Portfolio:
        """Build VectorBT portfolio for SHORT strategy with time-based exit and optional SL/TP"""

        # Time-based exit after hold period
        exit_signals = short_entries.shift(self.config.hold_period).fillna(False).astype(bool)

        common_params = {
            'close': close,
            'short_entries': short_entries,
            'short_exits': exit_signals,
            'init_cash': self.config.initial_cash,
            'fees': self.config.commission,
            'slippage': self.config.slippage,
            'freq': 'D'
        }

        # Add SL/TP if enabled (reversed for shorts)
        if self.config.use_sl_tp:
            common_params['sl_stop'] = self.config.stop_loss
            common_params['tp_stop'] = self.config.take_profit
            logger.info(f"SHORT with SL: {self.config.stop_loss*100:.1f}%, TP: {self.config.take_profit*100:.1f}%")

        pf = vbt.Portfolio.from_signals(**common_params)
        logger.info(f"SHORT strategy with time-based exit: {self.config.hold_period} days")

        return pf

    def _extract_results(self, pf: vbt.Portfolio) -> BacktestResults:
        """Extract metrics from VectorBT portfolio stats"""

        try:
            stats = pf.stats()
            trades_count = int(pf.trades.count()) if hasattr(pf.trades, 'count') else 0

            if trades_count == 0:
                logger.warning("No trades executed")
                return BacktestResults(portfolio=pf)

            def get(key, default=0.0):
                val = stats.get(key, default)
                return default if pd.isna(val) else float(val)

            results = BacktestResults(
                total_return=get('Total Return [%]') / 100,
                sharpe_ratio=get('Sharpe Ratio'),
                max_drawdown=abs(get('Max Drawdown [%]')) / 100,
                win_rate=get('Win Rate [%]') / 100,
                total_trades=trades_count,
                profit_factor=get('Profit Factor'),
                avg_win=get('Avg Winning Trade [%]') / 100,
                avg_loss=get('Avg Losing Trade [%]') / 100,
                best_trade=get('Best Trade [%]') / 100,
                worst_trade=get('Worst Trade [%]') / 100,
                portfolio=pf
            )

            logger.info(f"Backtest: {trades_count} trades, {results.win_rate*100:.1f}% win rate")
            return results

        except Exception as e:
            logger.error(f"Metric extraction failed: {e}")
            return BacktestResults(portfolio=pf)

    def run_multi_symbol(
        self,
        strategy: BaseStrategy,
        data_dict: Dict[str, pd.DataFrame]
    ) -> Dict[str, BacktestResults]:
        """Run backtest on multiple symbols"""

        results = {}
        for symbol, data in data_dict.items():
            try:
                results[symbol] = self.run(strategy, data)
            except Exception as e:
                logger.warning(f"Failed {symbol}: {e}")

        return results
