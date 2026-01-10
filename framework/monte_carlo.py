"""
Monte Carlo Simulator - VectorBT-based Robustness Testing

Simplified Monte Carlo using VectorBT's efficient simulation.
Tests strategy robustness with noise and bootstrap resampling.
"""

import pandas as pd
import numpy as np
from dataclasses import dataclass
from typing import List, Dict, Optional
import logging
from tqdm import tqdm

from strategies.base import BaseStrategy
from framework.backtester import Backtester, BacktestResults
import config

logger = logging.getLogger(__name__)


@dataclass
class MonteCarloResults:
    """Monte Carlo simulation results"""
    mean_win_rate: float
    std_win_rate: float
    min_win_rate: float
    max_win_rate: float
    robustness_score: float
    consistency_score: float
    noise_resistance: float
    n_simulations: int = 0
    results_by_noise: Dict[float, List[float]] = None

    def to_dict(self) -> Dict:
        return {
            'mean_win_rate': self.mean_win_rate,
            'std_win_rate': self.std_win_rate,
            'min_win_rate': self.min_win_rate,
            'max_win_rate': self.max_win_rate,
            'robustness_score': self.robustness_score,
            'consistency_score': self.consistency_score,
            'noise_resistance': self.noise_resistance,
            'n_simulations': self.n_simulations,
        }


class MonteCarloSimulator:
    """Monte Carlo robustness testing"""

    def __init__(
        self,
        backtester: Backtester,
        n_runs: int = config.MONTE_CARLO_RUNS,
        noise_levels: List[float] = None
    ):
        self.backtester = backtester
        self.n_runs = n_runs
        self.noise_levels = noise_levels or config.NOISE_LEVELS
        logger.info(f"Monte Carlo: {n_runs} runs, noise={self.noise_levels}")

    def run(
        self,
        strategy: BaseStrategy,
        data: pd.DataFrame,
        verbose: bool = True
    ) -> MonteCarloResults:
        """
        Run Monte Carlo simulation.

        For each run:
        1. Bootstrap sample data (80%)
        2. Add random noise
        3. Run backtest
        4. Collect win rate
        """
        logger.info(f"Starting Monte Carlo ({self.n_runs} runs)...")

        win_rates = []
        results_by_noise = {n: [] for n in self.noise_levels}

        iterator = tqdm(range(self.n_runs), desc="Monte Carlo", disable=not verbose)

        for _ in iterator:
            try:
                # Bootstrap: sample 80% with replacement
                sample_size = int(len(data) * config.BOOTSTRAP_SAMPLE_PCT)
                indices = np.random.choice(len(data), size=sample_size, replace=True)
                sampled = data.iloc[sorted(indices)].copy()

                # Random noise level
                noise = np.random.choice(self.noise_levels)

                # Apply noise
                if noise > 0:
                    sampled = self._add_noise(sampled, noise)

                # Run backtest
                result = self.backtester.run(strategy, sampled)

                # Record
                win_rates.append(result.win_rate)
                results_by_noise[noise].append(result.win_rate)

            except Exception as e:
                logger.debug(f"Simulation failed: {e}")
                continue

        return self._analyze_results(win_rates, results_by_noise)

    def _add_noise(self, data: pd.DataFrame, noise_level: float) -> pd.DataFrame:
        """Add Gaussian noise to OHLCV data"""
        noisy = data.copy()

        for col in ['open', 'high', 'low', 'close']:
            if col in noisy.columns:
                noise = np.random.normal(0, noise_level, len(noisy))
                noisy[col] = noisy[col] * (1 + noise)

        if 'volume' in noisy.columns:
            vol_noise = np.random.normal(0, noise_level * 3, len(noisy))
            noisy['volume'] = noisy['volume'] * np.maximum(0.1, 1 + vol_noise)

        # Fix OHLC relationships
        noisy['high'] = np.maximum.reduce([noisy['open'], noisy['high'], noisy['close']])
        noisy['low'] = np.minimum.reduce([noisy['open'], noisy['low'], noisy['close']])

        return noisy

    def _analyze_results(
        self,
        win_rates: List[float],
        results_by_noise: Dict[float, List[float]]
    ) -> MonteCarloResults:
        """Analyze Monte Carlo results"""

        if not win_rates:
            return MonteCarloResults(
                mean_win_rate=0.0, std_win_rate=0.0,
                min_win_rate=0.0, max_win_rate=0.0,
                robustness_score=0.0, consistency_score=0.0,
                noise_resistance=0.0, n_simulations=0,
                results_by_noise={}
            )

        mean_wr = np.mean(win_rates)
        std_wr = np.std(win_rates)

        # Robustness: lower variance = more robust
        robustness = max(0, 1 - std_wr / (mean_wr + 1e-8)) if mean_wr > 0 else 0

        # Consistency across noise levels
        means_by_noise = [np.mean(r) for r in results_by_noise.values() if r]
        if len(means_by_noise) > 1:
            consistency = max(0, 1 - np.std(means_by_noise) / (np.mean(means_by_noise) + 1e-8))
        else:
            consistency = 1.0

        # Noise resistance: clean vs noisy performance
        clean = results_by_noise.get(0.0, [mean_wr])
        noisy = [r for n, rates in results_by_noise.items() if n > 0 for r in rates]
        if clean and noisy:
            noise_resistance = max(0, 1 - abs(np.mean(noisy) - np.mean(clean)) / (np.mean(clean) + 1e-8))
        else:
            noise_resistance = 0.5

        results = MonteCarloResults(
            mean_win_rate=mean_wr,
            std_win_rate=std_wr,
            min_win_rate=np.min(win_rates),
            max_win_rate=np.max(win_rates),
            robustness_score=float(np.clip(robustness, 0, 1)),
            consistency_score=float(np.clip(consistency, 0, 1)),
            noise_resistance=float(np.clip(noise_resistance, 0, 1)),
            n_simulations=len(win_rates),
            results_by_noise=results_by_noise
        )

        logger.info(f"Monte Carlo complete: {mean_wr*100:.1f}% +/- {std_wr*100:.1f}%")
        return results
