"""
Chart Visualization - VectorBT + Lightweight Matplotlib

Uses VectorBT portfolio for data, matplotlib for lightweight static charts.
"""

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import pandas as pd
import numpy as np
from pathlib import Path
import logging

logger = logging.getLogger(__name__)

# Fast style
plt.style.use('fast')

RESULTS_DIR = Path(__file__).parent.parent / 'results'
RESULTS_DIR.mkdir(exist_ok=True)


def plot_signals(
    data: pd.DataFrame,
    signals: pd.Series,
    strategy_name: str = "Strategy",
    symbol: str = "SYMBOL",
    save_path: str = None
) -> str:
    """
    Plot price chart with buy/sell signals.

    Args:
        data: OHLCV DataFrame
        signals: Series with -1 (SELL), 0 (HOLD), 1 (BUY)
        strategy_name: Strategy name
        symbol: Stock symbol
        save_path: Output path (default: results/chart_{symbol}.png)

    Returns:
        Path to saved chart
    """
    save_path = save_path or str(RESULTS_DIR / f'chart_{symbol}.png')

    # Get signal points
    buy_mask = signals == 1
    sell_mask = signals == -1

    fig, ax = plt.subplots(figsize=(12, 5))

    # Price line
    ax.plot(data.index, data['close'], color='#333', linewidth=1, label='Price')

    # Buy signals
    if buy_mask.sum() > 0:
        ax.scatter(
            data.index[buy_mask], data.loc[buy_mask, 'close'],
            marker='^', color='#00C853', s=80, label=f'BUY ({buy_mask.sum()})',
            zorder=5, edgecolors='black', linewidths=0.5
        )

    # Sell signals
    if sell_mask.sum() > 0:
        ax.scatter(
            data.index[sell_mask], data.loc[sell_mask, 'close'],
            marker='v', color='#FF1744', s=80, label=f'SELL ({sell_mask.sum()})',
            zorder=5, edgecolors='black', linewidths=0.5
        )

    ax.set_title(f'{symbol} - {strategy_name} Signals', fontsize=12, fontweight='bold')
    ax.set_ylabel('Price ($)')
    ax.legend(loc='upper left', fontsize=9)
    ax.grid(True, alpha=0.3, linestyle='--')
    ax.xaxis.set_major_formatter(mdates.DateFormatter('%Y-%m'))
    ax.xaxis.set_major_locator(mdates.MonthLocator(interval=2))

    plt.xticks(rotation=45)
    plt.tight_layout()
    plt.savefig(save_path, dpi=100, bbox_inches='tight', facecolor='white')
    plt.close(fig)

    logger.info(f"Chart saved: {save_path}")
    return save_path


def plot_backtest(
    result,  # BacktestResults with portfolio
    symbol: str = "SYMBOL",
    save_path: str = None
) -> str:
    """
    Plot backtest results using VectorBT portfolio.

    Args:
        result: BacktestResults with portfolio reference
        symbol: Stock symbol
        save_path: Output path

    Returns:
        Path to saved chart
    """
    save_path = save_path or str(RESULTS_DIR / f'backtest_{symbol}.png')

    pf = result.portfolio
    if pf is None:
        logger.warning("No portfolio in results")
        return None

    fig, axes = plt.subplots(2, 1, figsize=(12, 7), gridspec_kw={'height_ratios': [2, 1]})

    # Portfolio value
    ax1 = axes[0]
    value = pf.value()
    ax1.plot(value.index, value.values, color='#2196F3', linewidth=1.5)
    ax1.axhline(y=pf.init_cash, color='gray', linestyle='--', alpha=0.5, label='Initial')
    ax1.fill_between(
        value.index, pf.init_cash, value.values,
        where=value.values >= pf.init_cash, color='#00C853', alpha=0.3
    )
    ax1.fill_between(
        value.index, pf.init_cash, value.values,
        where=value.values < pf.init_cash, color='#FF1744', alpha=0.3
    )
    ax1.set_title(f'{symbol} - Backtest Results', fontsize=12, fontweight='bold')
    ax1.set_ylabel('Portfolio Value ($)')
    ax1.grid(True, alpha=0.3)
    ax1.legend()

    # Drawdown
    ax2 = axes[1]
    drawdown = pf.drawdown() * 100
    ax2.fill_between(drawdown.index, 0, drawdown.values, color='#FF1744', alpha=0.5)
    ax2.plot(drawdown.index, drawdown.values, color='#FF1744', linewidth=1)
    ax2.set_ylabel('Drawdown (%)')
    ax2.set_xlabel('Date')
    ax2.grid(True, alpha=0.3)

    plt.tight_layout()
    plt.savefig(save_path, dpi=100, bbox_inches='tight', facecolor='white')
    plt.close(fig)

    logger.info(f"Backtest chart saved: {save_path}")
    return save_path


def plot_trades(
    result,  # BacktestResults with portfolio
    data: pd.DataFrame,
    symbol: str = "SYMBOL",
    save_path: str = None
) -> str:
    """
    Plot trades on price chart.

    Args:
        result: BacktestResults with portfolio
        data: OHLCV data
        symbol: Stock symbol
        save_path: Output path

    Returns:
        Path to saved chart
    """
    save_path = save_path or str(RESULTS_DIR / f'trades_{symbol}.png')

    pf = result.portfolio
    if pf is None or pf.trades.count() == 0:
        logger.warning("No trades to plot")
        return None

    fig, ax = plt.subplots(figsize=(12, 6))

    # Price
    ax.plot(data.index, data['close'], color='#333', linewidth=1, alpha=0.7)

    # Trades from VectorBT
    try:
        trades = pf.trades.records_readable

        for _, trade in trades.iterrows():
            entry_idx = int(trade['Entry Index'])
            exit_idx = int(trade['Exit Index'])
            pnl = trade['PnL']

            color = '#00C85355' if pnl > 0 else '#FF174455'

            if entry_idx < len(data) and exit_idx < len(data):
                ax.axvspan(data.index[entry_idx], data.index[exit_idx], color=color, alpha=0.3)

                # Entry marker
                ax.scatter(data.index[entry_idx], data['close'].iloc[entry_idx],
                          marker='^', color='#00C853', s=60, zorder=5)
                # Exit marker
                ax.scatter(data.index[exit_idx], data['close'].iloc[exit_idx],
                          marker='v', color='#FF1744', s=60, zorder=5)

    except Exception as e:
        logger.warning(f"Could not plot trades: {e}")

    ax.set_title(f'{symbol} - Trades ({result.total_trades} total)', fontsize=12, fontweight='bold')
    ax.set_ylabel('Price ($)')
    ax.grid(True, alpha=0.3)

    plt.xticks(rotation=45)
    plt.tight_layout()
    plt.savefig(save_path, dpi=100, bbox_inches='tight', facecolor='white')
    plt.close(fig)

    logger.info(f"Trades chart saved: {save_path}")
    return save_path


def plot_summary(
    result,  # BacktestResults
    data: pd.DataFrame,
    signals: pd.Series,
    symbol: str = "SYMBOL",
    strategy_name: str = "Strategy",
    save_path: str = None
) -> str:
    """
    Complete summary chart: signals + equity + metrics.

    Args:
        result: BacktestResults
        data: OHLCV data
        signals: Signal series
        symbol: Stock symbol
        strategy_name: Strategy name
        save_path: Output path

    Returns:
        Path to saved chart
    """
    save_path = save_path or str(RESULTS_DIR / f'summary_{symbol}.png')

    fig = plt.figure(figsize=(14, 8))
    gs = fig.add_gridspec(3, 2, height_ratios=[2, 1, 1], hspace=0.3, wspace=0.2)

    # Price + Signals (top, full width)
    ax1 = fig.add_subplot(gs[0, :])
    ax1.plot(data.index, data['close'], color='#333', linewidth=1)

    buy_mask = signals == 1
    sell_mask = signals == -1
    if buy_mask.sum() > 0:
        ax1.scatter(data.index[buy_mask], data.loc[buy_mask, 'close'],
                   marker='^', color='#00C853', s=60, zorder=5)
    if sell_mask.sum() > 0:
        ax1.scatter(data.index[sell_mask], data.loc[sell_mask, 'close'],
                   marker='v', color='#FF1744', s=60, zorder=5)

    ax1.set_title(f'{symbol} - {strategy_name}', fontsize=12, fontweight='bold')
    ax1.set_ylabel('Price ($)')
    ax1.grid(True, alpha=0.3)

    # Portfolio value (bottom left)
    ax2 = fig.add_subplot(gs[1, 0])
    if result.portfolio:
        value = result.portfolio.value()
        ax2.plot(value.index, value.values, color='#2196F3', linewidth=1.5)
        ax2.axhline(y=result.portfolio.init_cash, color='gray', linestyle='--', alpha=0.5)
    ax2.set_ylabel('Portfolio ($)')
    ax2.grid(True, alpha=0.3)

    # Drawdown (bottom middle)
    ax3 = fig.add_subplot(gs[1, 1])
    if result.portfolio:
        dd = result.portfolio.drawdown() * 100
        ax3.fill_between(dd.index, 0, dd.values, color='#FF1744', alpha=0.5)
    ax3.set_ylabel('Drawdown (%)')
    ax3.grid(True, alpha=0.3)

    # Metrics text (bottom full width)
    ax4 = fig.add_subplot(gs[2, :])
    ax4.axis('off')

    metrics_text = (
        f"Win Rate: {result.win_rate*100:.1f}%  |  "
        f"Sharpe: {result.sharpe_ratio:.2f}  |  "
        f"Max DD: {result.max_drawdown*100:.1f}%  |  "
        f"Trades: {result.total_trades}  |  "
        f"Return: {result.total_return*100:.1f}%"
    )
    ax4.text(0.5, 0.5, metrics_text, ha='center', va='center', fontsize=11,
             bbox=dict(boxstyle='round', facecolor='#f0f0f0', alpha=0.8))

    plt.savefig(save_path, dpi=100, bbox_inches='tight', facecolor='white')
    plt.close(fig)

    logger.info(f"Summary chart saved: {save_path}")
    return save_path
