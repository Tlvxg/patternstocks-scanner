"""
Adaptive Strategy Selector with Walk-Forward Optimization

Solves the overfitting problem by:
1. Walk-Forward Validation: Train on past, test on future (rolling windows)
2. Noise Robustness: Test if strategy survives noise injection
3. Adaptive Updates: Re-evaluate when performance degrades
4. Multi-Period Consistency: Must work across different market regimes
"""

import json
import numpy as np
import pandas as pd
from pathlib import Path
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple
from datetime import datetime, timedelta
import logging

from framework.backtester import Backtester, BacktestConfig
from framework.data_loader import DataLoader
import config

logger = logging.getLogger(__name__)

ADAPTIVE_MAPPINGS_FILE = Path(__file__).parent.parent / 'data' / 'adaptive_mappings.json'


@dataclass
class RobustScore:
    """Comprehensive score including robustness metrics"""
    strategy_name: str
    symbol: str

    # Basic metrics
    win_rate: float = 0.0
    total_trades: int = 0
    sharpe_ratio: float = 0.0

    # Walk-forward metrics
    oos_win_rate: float = 0.0  # Out-of-sample win rate
    oos_degradation: float = 0.0  # How much worse is OOS vs in-sample

    # Noise robustness
    noise_robust: bool = False
    noise_delta: float = 0.0  # Change in win rate with noise

    # Consistency
    period_consistency: float = 0.0  # % of periods profitable
    win_rate_std: float = 0.0  # Stability across periods

    # Final scores
    robustness_score: float = 0.0
    confidence: str = "not_recommended"

    def to_dict(self):
        return {
            'strategy_name': self.strategy_name,
            'symbol': self.symbol,
            'win_rate': self.win_rate,
            'total_trades': self.total_trades,
            'oos_win_rate': self.oos_win_rate,
            'noise_robust': self.noise_robust,
            'noise_delta': self.noise_delta,
            'period_consistency': self.period_consistency,
            'robustness_score': self.robustness_score,
            'confidence': self.confidence,
        }


class AdaptiveStrategySelector:
    """
    Advanced strategy selector with walk-forward optimization and noise robustness.

    Key differences from basic StrategySelector:
    1. Walk-Forward: Tests on rolling out-of-sample periods
    2. Noise Testing: Validates robustness to data perturbations
    3. Multi-Period: Requires consistency across market regimes
    4. Adaptive: Re-evaluates when market conditions change
    """

    def __init__(self, strategies: Dict = None):
        self.backtester = Backtester()
        self.loader = DataLoader()
        self.strategies = strategies or self._load_default_strategies()
        self.mappings = self._load_mappings()

        # Walk-forward settings
        self.wf_train_pct = 0.7  # 70% train
        self.wf_test_pct = 0.3   # 30% test
        self.wf_n_periods = 4    # Number of walk-forward periods

        # Noise test settings
        self.noise_levels = [0.005, 0.01, 0.015]  # 0.5%, 1%, 1.5%
        self.noise_trials = 10

        # Thresholds for "robust" classification
        self.min_oos_win_rate = 0.52  # Must beat 52% OOS
        self.max_noise_delta = 0.03   # Win rate can't increase >3% with noise
        self.min_consistency = 0.60   # Must be profitable 60% of periods

    def _load_default_strategies(self) -> Dict:
        """Load all available strategies"""
        from strategies.ported.head_and_shoulders import HeadAndShouldersStrategy, InverseHeadAndShouldersStrategy
        from strategies.ported.double_top_bottom import DoubleTopStrategy, DoubleBottomStrategy
        from strategies.ported.doji_hammer import DojiStrategy, HammerStrategy
        from strategies.ported.engulfing import BullishEngulfingStrategy, BearishEngulfingStrategy
        from strategies.ported.volume_patterns import VolumeSpikeStrategy, VolumeBreakoutStrategy

        return {
            'head_and_shoulders': HeadAndShouldersStrategy(),
            'inverse_head_and_shoulders': InverseHeadAndShouldersStrategy(),
            'double_top': DoubleTopStrategy(),
            'double_bottom': DoubleBottomStrategy(),
            'doji': DojiStrategy(),
            'hammer': HammerStrategy(),
            'bullish_engulfing': BullishEngulfingStrategy(),
            'bearish_engulfing': BearishEngulfingStrategy(),
            'volume_spike': VolumeSpikeStrategy(),
            'volume_breakout': VolumeBreakoutStrategy(),
        }

    def _load_mappings(self) -> Dict:
        if ADAPTIVE_MAPPINGS_FILE.exists():
            try:
                with open(ADAPTIVE_MAPPINGS_FILE) as f:
                    return json.load(f)
            except:
                pass
        return {}

    def _save_mappings(self):
        ADAPTIVE_MAPPINGS_FILE.parent.mkdir(exist_ok=True)
        # Convert numpy types to native Python types
        def convert(obj):
            if isinstance(obj, dict):
                return {k: convert(v) for k, v in obj.items()}
            elif isinstance(obj, list):
                return [convert(v) for v in obj]
            elif isinstance(obj, (np.bool_, np.integer)):
                return int(obj)
            elif isinstance(obj, np.floating):
                return float(obj)
            elif isinstance(obj, np.ndarray):
                return obj.tolist()
            return obj

        with open(ADAPTIVE_MAPPINGS_FILE, 'w') as f:
            json.dump(convert(self.mappings), f, indent=2)

    def _add_noise(self, data: pd.DataFrame, noise_pct: float) -> pd.DataFrame:
        """Add random noise to OHLCV data"""
        noisy = data.copy()
        for col in ['open', 'high', 'low', 'close']:
            noise = np.random.normal(1, noise_pct, len(data))
            noisy[col] = noisy[col] * noise
        # Ensure OHLC consistency
        noisy['high'] = noisy[['open', 'high', 'low', 'close']].max(axis=1)
        noisy['low'] = noisy[['open', 'high', 'low', 'close']].min(axis=1)
        return noisy

    def _walk_forward_test(self, strategy, data: pd.DataFrame) -> Dict:
        """
        Walk-Forward Optimization Test

        Split data into train/test windows and measure out-of-sample performance.
        """
        n_periods = self.wf_n_periods
        period_len = len(data) // n_periods

        in_sample_wrs = []
        out_sample_wrs = []

        for i in range(n_periods - 1):
            # Train window
            train_start = i * period_len
            train_end = train_start + int(period_len * self.wf_train_pct)

            # Test window (out-of-sample)
            test_start = train_end
            test_end = (i + 1) * period_len

            train_data = data.iloc[train_start:train_end].copy()
            test_data = data.iloc[test_start:test_end].copy()

            if len(train_data) < 50 or len(test_data) < 20:
                continue

            try:
                train_result = self.backtester.run(strategy, train_data)
                test_result = self.backtester.run(strategy, test_data)

                if train_result.total_trades >= 2:
                    in_sample_wrs.append(train_result.win_rate)
                if test_result.total_trades >= 1:
                    out_sample_wrs.append(test_result.win_rate)
            except:
                pass

        if not in_sample_wrs or not out_sample_wrs:
            return {'valid': False}

        avg_is_wr = np.mean(in_sample_wrs)
        avg_oos_wr = np.mean(out_sample_wrs)
        degradation = (avg_is_wr - avg_oos_wr) / avg_is_wr if avg_is_wr > 0 else 0

        return {
            'valid': True,
            'in_sample_wr': avg_is_wr,
            'out_sample_wr': avg_oos_wr,
            'degradation': degradation,
            'n_periods': len(out_sample_wrs)
        }

    def _noise_robustness_test(self, strategy, data: pd.DataFrame) -> Dict:
        """
        Noise Robustness Test

        Add noise to data and check if win rate stays stable or drops (good)
        vs increases (bad = overfitted).
        """
        # Original performance
        try:
            orig_result = self.backtester.run(strategy, data)
            orig_wr = orig_result.win_rate
            orig_trades = orig_result.total_trades
        except:
            return {'valid': False}

        if orig_trades < 3:
            return {'valid': False}

        # Test with noise
        noisy_wrs = []
        for noise_pct in self.noise_levels:
            for _ in range(self.noise_trials // len(self.noise_levels)):
                try:
                    noisy_data = self._add_noise(data, noise_pct)
                    noisy_result = self.backtester.run(strategy, noisy_data)
                    if noisy_result.total_trades >= 2:
                        noisy_wrs.append(noisy_result.win_rate)
                except:
                    pass

        if len(noisy_wrs) < 5:
            return {'valid': False}

        avg_noisy_wr = np.mean(noisy_wrs)
        delta = avg_noisy_wr - orig_wr

        # Robust = delta <= threshold (win rate drops or stays same)
        is_robust = delta <= self.max_noise_delta

        return {
            'valid': True,
            'original_wr': orig_wr,
            'noisy_wr': avg_noisy_wr,
            'delta': delta,
            'is_robust': is_robust,
            'trades': orig_trades
        }

    def _multi_period_consistency(self, strategy, data: pd.DataFrame, n_periods: int = 5) -> Dict:
        """
        Test consistency across multiple time periods.
        """
        period_len = len(data) // n_periods
        win_rates = []
        profitable_periods = 0

        for i in range(n_periods):
            start = i * period_len
            end = start + period_len if i < n_periods - 1 else len(data)
            period_data = data.iloc[start:end].copy()

            if len(period_data) < 30:
                continue

            try:
                result = self.backtester.run(strategy, period_data)
                if result.total_trades >= 2:
                    win_rates.append(result.win_rate)
                    if result.win_rate > 0.50:
                        profitable_periods += 1
            except:
                pass

        if not win_rates:
            return {'valid': False}

        return {
            'valid': True,
            'win_rates': win_rates,
            'avg_win_rate': np.mean(win_rates),
            'std_win_rate': np.std(win_rates),
            'profitable_periods': profitable_periods,
            'total_periods': len(win_rates),
            'consistency': profitable_periods / len(win_rates)
        }

    def analyze_symbol_robust(self, symbol: str, years: int = 3) -> List[RobustScore]:
        """
        Comprehensive analysis with all robustness tests.
        """
        print(f"\nAnalyzing {symbol} with robustness tests...")

        try:
            data = self.loader.load_daily(symbol, years=years)
        except Exception as e:
            print(f"Failed to load {symbol}: {e}")
            return []

        scores = []

        for name, strategy in self.strategies.items():
            score = RobustScore(strategy_name=name, symbol=symbol)

            # Basic backtest
            try:
                result = self.backtester.run(strategy, data)
                score.win_rate = result.win_rate
                score.total_trades = result.total_trades
                score.sharpe_ratio = result.sharpe_ratio
            except:
                continue

            if score.total_trades < 5:
                scores.append(score)
                continue

            # Walk-forward test
            wf_result = self._walk_forward_test(strategy, data)
            if wf_result.get('valid'):
                score.oos_win_rate = wf_result['out_sample_wr']
                score.oos_degradation = wf_result['degradation']

            # Noise robustness test
            noise_result = self._noise_robustness_test(strategy, data)
            if noise_result.get('valid'):
                score.noise_robust = noise_result['is_robust']
                score.noise_delta = noise_result['delta']

            # Multi-period consistency
            consistency_result = self._multi_period_consistency(strategy, data)
            if consistency_result.get('valid'):
                score.period_consistency = consistency_result['consistency']
                score.win_rate_std = consistency_result['std_win_rate']

            # Calculate overall robustness score
            score.robustness_score = self._calculate_robustness_score(score)
            score.confidence = self._calculate_confidence(score)

            scores.append(score)

        # Sort by robustness score
        scores.sort(key=lambda x: x.robustness_score, reverse=True)

        # Save results
        if scores:
            best = scores[0]
            self.mappings[symbol] = {
                'best_strategy': best.strategy_name,
                'robustness_score': best.robustness_score,
                'confidence': best.confidence,
                'oos_win_rate': best.oos_win_rate,
                'noise_robust': best.noise_robust,
                'updated': datetime.now().isoformat(),
                'all_scores': [s.to_dict() for s in scores[:5]]  # Top 5
            }
            self._save_mappings()

        return scores

    def _calculate_robustness_score(self, score: RobustScore) -> float:
        """
        Calculate composite robustness score (0-100).

        Weights:
        - Out-of-sample performance: 35%
        - Noise robustness: 30%
        - Period consistency: 25%
        - Basic win rate: 10%
        """
        # OOS score (0-35)
        if score.oos_win_rate > 0:
            oos_score = min(35, max(0, (score.oos_win_rate - 0.45) / 0.25 * 35))
        else:
            oos_score = 0

        # Noise score (0-30)
        if score.noise_robust:
            # Bonus if win rate actually drops with noise (true signal)
            if score.noise_delta < 0:
                noise_score = 30
            else:
                noise_score = 20  # Robust but win rate increased slightly
        elif score.noise_delta <= 0.05:
            noise_score = 10  # Marginally robust
        else:
            noise_score = 0  # Overfitted

        # Consistency score (0-25)
        consistency_score = min(25, score.period_consistency * 25)

        # Basic win rate score (0-10)
        wr_score = min(10, max(0, (score.win_rate - 0.50) / 0.20 * 10))

        total = oos_score + noise_score + consistency_score + wr_score
        return round(total, 1)

    def _calculate_confidence(self, score: RobustScore) -> str:
        """Determine confidence level based on robustness score"""
        rs = score.robustness_score

        if rs >= 70 and score.noise_robust and score.oos_win_rate >= 0.55:
            return "high"
        elif rs >= 50 and score.oos_win_rate >= 0.52:
            return "medium"
        elif rs >= 30 and score.win_rate >= 0.50:
            return "low"
        else:
            return "not_recommended"

    def get_robust_recommendation(self, symbol: str) -> Dict:
        """Get recommendation based on robust analysis"""
        if symbol not in self.mappings:
            self.analyze_symbol_robust(symbol)

        if symbol not in self.mappings:
            return {
                'symbol': symbol,
                'status': 'error',
                'message': 'Could not analyze'
            }

        m = self.mappings[symbol]

        return {
            'symbol': symbol,
            'recommended_strategy': m['best_strategy'],
            'robustness_score': m['robustness_score'],
            'oos_win_rate': f"{m['oos_win_rate']*100:.1f}%",
            'noise_robust': m['noise_robust'],
            'confidence': m['confidence'],
            'should_trade': m['confidence'] in ['high', 'medium'],
            'last_updated': m.get('updated', 'unknown')
        }

    def should_reanalyze(self, symbol: str, days_threshold: int = 30) -> bool:
        """Check if symbol needs re-analysis (adaptive feature)"""
        if symbol not in self.mappings:
            return True

        updated = self.mappings[symbol].get('updated')
        if not updated:
            return True

        try:
            last_update = datetime.fromisoformat(updated)
            age = (datetime.now() - last_update).days
            return age > days_threshold
        except:
            return True

    def print_robust_analysis(self, symbol: str):
        """Print detailed robust analysis"""
        scores = self.analyze_symbol_robust(symbol)

        if not scores:
            print(f"No analysis available for {symbol}")
            return

        print(f"\n{'='*80}")
        print(f"  ROBUST ANALYSIS: {symbol}")
        print(f"{'='*80}")
        print(f"\n  {'Strategy':<25} {'WR':<8} {'OOS WR':<10} {'Noise':<12} {'Consist':<10} {'Score':<8} {'Conf'}")
        print(f"  {'-'*80}")

        for s in scores[:8]:
            noise_str = "ROBUST" if s.noise_robust else f"+{s.noise_delta*100:.1f}%"
            consist_str = f"{s.period_consistency*100:.0f}%"

            print(f"  {s.strategy_name:<25} {s.win_rate*100:>5.1f}%  {s.oos_win_rate*100:>5.1f}%    {noise_str:<12} {consist_str:<10} {s.robustness_score:>5.1f}   {s.confidence}")

        print(f"  {'-'*80}")

        best = scores[0]
        print(f"\n  RECOMMENDATION:")
        if best.confidence in ['high', 'medium']:
            print(f"  ✓ Use {best.strategy_name.replace('_', ' ').title()}")
            print(f"    Robustness: {best.robustness_score}/100")
            print(f"    Out-of-Sample Win Rate: {best.oos_win_rate*100:.1f}%")
            print(f"    Noise Robust: {'Yes' if best.noise_robust else 'No'}")
        else:
            print(f"  ✗ No reliable strategy found for {symbol}")
            print(f"    Best available: {best.strategy_name} ({best.robustness_score}/100)")
            print(f"    Reason: {'Overfitted to noise' if not best.noise_robust else 'Low OOS performance'}")

        print(f"\n{'='*80}\n")


def demo():
    """Demo the adaptive selector"""
    selector = AdaptiveStrategySelector()

    print("\n" + "="*80)
    print("  ADAPTIVE STRATEGY SELECTOR - With Robustness Testing")
    print("="*80)

    for symbol in ['AAPL', 'NVDA', 'SPY']:
        selector.print_robust_analysis(symbol)


if __name__ == '__main__':
    demo()
