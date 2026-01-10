"""
Value at Risk (VaR) Calculator

Provides risk metrics for trading alerts:
- Historical VaR (95%, 99%)
- Conditional VaR (CVaR/Expected Shortfall)
- Parametric VaR
- Monte Carlo VaR

Used to quantify potential losses for pattern-based trades.
"""

import numpy as np
import pandas as pd
from typing import Dict, Optional, Tuple
from scipy import stats
import logging

logger = logging.getLogger(__name__)


class VaRCalculator:
    """
    Value at Risk calculator for risk assessment.

    VaR answers: "What is the maximum loss at X% confidence
    over a given time period?"

    Example: 95% VaR of -3% means there's a 5% chance of
    losing more than 3% on this trade.
    """

    def __init__(self, returns: pd.Series = None):
        """
        Initialize VaR calculator.

        Args:
            returns: Series of historical returns (daily)
        """
        self.returns = returns
        if returns is not None:
            self._validate_returns(returns)

    def _validate_returns(self, returns: pd.Series) -> None:
        """Validate returns data."""
        if len(returns) < 20:
            logger.warning(f"Returns series has only {len(returns)} points. Need 20+ for reliable VaR.")

        # Check for NaN/Inf
        if returns.isna().any():
            logger.warning("Returns contain NaN values. Dropping them.")
            self.returns = returns.dropna()

        if np.isinf(returns).any():
            logger.warning("Returns contain Inf values. Clipping them.")
            self.returns = returns.clip(-1, 1)

    @staticmethod
    def calculate_returns(prices: pd.Series, method: str = 'log') -> pd.Series:
        """
        Calculate returns from price series.

        Args:
            prices: Series of prices
            method: 'log' for log returns, 'simple' for simple returns

        Returns:
            Series of returns
        """
        if method == 'log':
            return np.log(prices / prices.shift(1)).dropna()
        else:
            return prices.pct_change().dropna()

    def historical_var(
        self,
        confidence: float = 0.95,
        returns: pd.Series = None
    ) -> float:
        """
        Calculate Historical (Non-parametric) VaR.

        Uses actual historical returns distribution.
        Simple and requires no distributional assumptions.

        Args:
            confidence: Confidence level (0.95 = 95%)
            returns: Returns series (uses self.returns if None)

        Returns:
            VaR as negative decimal (e.g., -0.03 = -3% potential loss)
        """
        if returns is None:
            returns = self.returns

        if returns is None or len(returns) == 0:
            logger.error("No returns data available")
            return 0.0

        # VaR is the (1-confidence) percentile of returns
        var = np.percentile(returns, (1 - confidence) * 100)
        return float(var)

    def parametric_var(
        self,
        confidence: float = 0.95,
        returns: pd.Series = None
    ) -> float:
        """
        Calculate Parametric (Variance-Covariance) VaR.

        Assumes returns are normally distributed.
        Faster but may underestimate tail risk.

        Args:
            confidence: Confidence level (0.95 = 95%)
            returns: Returns series (uses self.returns if None)

        Returns:
            VaR as negative decimal
        """
        if returns is None:
            returns = self.returns

        if returns is None or len(returns) == 0:
            logger.error("No returns data available")
            return 0.0

        mean = returns.mean()
        std = returns.std()

        # Z-score for confidence level
        z_score = stats.norm.ppf(1 - confidence)

        var = mean + z_score * std
        return float(var)

    def cvar(
        self,
        confidence: float = 0.95,
        returns: pd.Series = None
    ) -> float:
        """
        Calculate Conditional VaR (CVaR / Expected Shortfall).

        CVaR is the expected loss given that loss exceeds VaR.
        More conservative than VaR, captures tail risk better.

        Args:
            confidence: Confidence level (0.95 = 95%)
            returns: Returns series (uses self.returns if None)

        Returns:
            CVaR as negative decimal
        """
        if returns is None:
            returns = self.returns

        if returns is None or len(returns) == 0:
            logger.error("No returns data available")
            return 0.0

        var = self.historical_var(confidence, returns)

        # Expected value of returns below VaR
        tail_returns = returns[returns <= var]

        if len(tail_returns) == 0:
            return var

        cvar = tail_returns.mean()
        return float(cvar)

    def monte_carlo_var(
        self,
        confidence: float = 0.95,
        n_simulations: int = 10000,
        time_horizon: int = 10,
        returns: pd.Series = None
    ) -> float:
        """
        Calculate Monte Carlo VaR.

        Simulates future returns based on historical distribution
        and calculates VaR from simulated outcomes.

        Args:
            confidence: Confidence level (0.95 = 95%)
            n_simulations: Number of Monte Carlo simulations
            time_horizon: Time horizon in days
            returns: Returns series (uses self.returns if None)

        Returns:
            VaR as negative decimal (cumulative over time_horizon)
        """
        if returns is None:
            returns = self.returns

        if returns is None or len(returns) == 0:
            logger.error("No returns data available")
            return 0.0

        mean = returns.mean()
        std = returns.std()

        # Simulate returns
        simulated_returns = np.random.normal(
            mean * time_horizon,
            std * np.sqrt(time_horizon),
            n_simulations
        )

        # VaR from simulated distribution
        var = np.percentile(simulated_returns, (1 - confidence) * 100)
        return float(var)

    def get_risk_metrics(
        self,
        returns: pd.Series = None,
        holding_period: int = 10
    ) -> Dict[str, float]:
        """
        Calculate comprehensive risk metrics.

        Args:
            returns: Returns series (uses self.returns if None)
            holding_period: Expected holding period in days

        Returns:
            Dict with all risk metrics
        """
        if returns is None:
            returns = self.returns

        if returns is None or len(returns) < 10:
            return {
                'var_95': None,
                'var_99': None,
                'cvar_95': None,
                'parametric_var_95': None,
                'mc_var_95': None,
                'volatility_daily': None,
                'volatility_annual': None,
                'max_drawdown': None,
                'sharpe_estimate': None,
                'skewness': None,
                'kurtosis': None,
                'holding_period': holding_period
            }

        try:
            # Scale for holding period
            hp_factor = np.sqrt(holding_period)

            # Basic stats
            daily_vol = returns.std()
            annual_vol = daily_vol * np.sqrt(252)

            # Calculate cumulative returns for drawdown
            cum_returns = (1 + returns).cumprod()
            rolling_max = cum_returns.cummax()
            drawdown = (cum_returns - rolling_max) / rolling_max
            max_dd = drawdown.min()

            # Sharpe ratio estimate (assuming 0 risk-free rate)
            sharpe = (returns.mean() * 252) / annual_vol if annual_vol > 0 else 0

            return {
                'var_95': self.historical_var(0.95, returns) * hp_factor,
                'var_99': self.historical_var(0.99, returns) * hp_factor,
                'cvar_95': self.cvar(0.95, returns) * hp_factor,
                'parametric_var_95': self.parametric_var(0.95, returns) * hp_factor,
                'mc_var_95': self.monte_carlo_var(0.95, 5000, holding_period, returns),
                'volatility_daily': float(daily_vol),
                'volatility_annual': float(annual_vol),
                'max_drawdown': float(max_dd),
                'sharpe_estimate': float(sharpe),
                'skewness': float(stats.skew(returns)),
                'kurtosis': float(stats.kurtosis(returns)),
                'holding_period': holding_period
            }

        except Exception as e:
            logger.error(f"Error calculating risk metrics: {e}")
            return {
                'var_95': None,
                'var_99': None,
                'cvar_95': None,
                'parametric_var_95': None,
                'mc_var_95': None,
                'volatility_daily': None,
                'volatility_annual': None,
                'max_drawdown': None,
                'sharpe_estimate': None,
                'skewness': None,
                'kurtosis': None,
                'holding_period': holding_period
            }


def calculate_var_for_symbol(
    prices: pd.Series,
    confidence: float = 0.95,
    holding_period: int = 10,
    method: str = 'historical'
) -> float:
    """
    Convenience function to calculate VaR for a stock.

    Args:
        prices: Series of closing prices
        confidence: Confidence level (default 0.95)
        holding_period: Expected holding period in days
        method: 'historical', 'parametric', or 'monte_carlo'

    Returns:
        VaR as negative decimal (scaled for holding period)
    """
    returns = VaRCalculator.calculate_returns(prices)
    calc = VaRCalculator(returns)

    hp_factor = np.sqrt(holding_period)

    if method == 'historical':
        return calc.historical_var(confidence) * hp_factor
    elif method == 'parametric':
        return calc.parametric_var(confidence) * hp_factor
    elif method == 'monte_carlo':
        return calc.monte_carlo_var(confidence, time_horizon=holding_period)
    else:
        raise ValueError(f"Unknown method: {method}")


def calculate_risk_metrics_for_symbol(
    prices: pd.Series,
    holding_period: int = 10
) -> Dict[str, float]:
    """
    Calculate all risk metrics for a stock.

    Args:
        prices: Series of closing prices
        holding_period: Expected holding period in days

    Returns:
        Dict with all risk metrics
    """
    returns = VaRCalculator.calculate_returns(prices)
    calc = VaRCalculator(returns)
    return calc.get_risk_metrics(holding_period=holding_period)


def format_var_for_display(var: float) -> str:
    """
    Format VaR value for display.

    Args:
        var: VaR value as decimal (e.g., -0.032)

    Returns:
        Formatted string (e.g., "-3.2%")
    """
    if var is None:
        return "N/A"
    return f"{var * 100:.1f}%"


def interpret_var(var_95: float) -> str:
    """
    Provide human-readable interpretation of VaR.

    Args:
        var_95: 95% VaR value

    Returns:
        Interpretation string
    """
    if var_95 is None:
        return "Risk data unavailable"

    pct = abs(var_95 * 100)

    if pct < 2:
        return f"Low risk: 5% chance of losing more than {pct:.1f}%"
    elif pct < 5:
        return f"Moderate risk: 5% chance of losing more than {pct:.1f}%"
    elif pct < 10:
        return f"Elevated risk: 5% chance of losing more than {pct:.1f}%"
    else:
        return f"High risk: 5% chance of losing more than {pct:.1f}%"


if __name__ == '__main__':
    # Example usage
    import yfinance as yf

    print("\n=== VaR Calculator Demo ===\n")

    # Fetch sample data
    ticker = yf.Ticker("AAPL")
    hist = ticker.history(period="1y")

    if not hist.empty:
        prices = hist['Close']
        returns = VaRCalculator.calculate_returns(prices)

        calc = VaRCalculator(returns)

        print(f"Symbol: AAPL")
        print(f"Data points: {len(returns)}")
        print()

        # Individual VaR calculations
        print("Individual VaR Calculations (Daily):")
        print(f"  Historical VaR (95%): {format_var_for_display(calc.historical_var(0.95))}")
        print(f"  Historical VaR (99%): {format_var_for_display(calc.historical_var(0.99))}")
        print(f"  Parametric VaR (95%): {format_var_for_display(calc.parametric_var(0.95))}")
        print(f"  CVaR (95%): {format_var_for_display(calc.cvar(0.95))}")
        print()

        # Full risk metrics (10-day holding)
        print("Full Risk Metrics (10-day holding period):")
        metrics = calc.get_risk_metrics(holding_period=10)
        for key, value in metrics.items():
            if value is not None:
                if 'var' in key or 'cvar' in key or 'volatility' in key or 'drawdown' in key:
                    print(f"  {key}: {value * 100:.2f}%")
                else:
                    print(f"  {key}: {value:.2f}")
            else:
                print(f"  {key}: N/A")
        print()

        # Interpretation
        print("Risk Interpretation:")
        print(f"  {interpret_var(metrics['var_95'])}")
    else:
        print("Failed to fetch data")
