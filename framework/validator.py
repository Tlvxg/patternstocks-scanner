"""
Strategy Validator - Production Gating

Comprehensive validation:
1. Historical backtest
2. Monte Carlo robustness
3. Multi-symbol testing
4. Threshold validation
"""

from dataclasses import dataclass, field
from typing import List, Dict, Optional
import pandas as pd
import numpy as np
import logging

from strategies.base import BaseStrategy
from framework.data_loader import DataLoader
from framework.backtester import Backtester, BacktestResults
from framework.monte_carlo import MonteCarloSimulator, MonteCarloResults
from framework.chart import plot_signals, plot_summary
import database.client as db
import config

logger = logging.getLogger(__name__)


@dataclass
class ValidationReport:
    """Validation report"""
    strategy_name: str
    version: str
    passed: bool
    score: float  # 0-100

    backtest: BacktestResults = None
    monte_carlo: MonteCarloResults = None
    multi_symbol: Dict[str, BacktestResults] = None

    checks: Dict[str, bool] = field(default_factory=dict)
    warnings: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict:
        return {
            'strategy_name': self.strategy_name,
            'version': self.version,
            'passed': self.passed,
            'score': self.score,
            'backtest': self.backtest.to_dict() if self.backtest else {},
            'monte_carlo': self.monte_carlo.to_dict() if self.monte_carlo else {},
            'checks': self.checks,
            'warnings': self.warnings,
        }


class StrategyValidator:
    """Strategy validation system"""

    def __init__(self, data_loader: Optional[DataLoader] = None):
        self.data_loader = data_loader or DataLoader()
        self.backtester = Backtester()
        self.monte_carlo = MonteCarloSimulator(self.backtester)
        logger.info("Validator initialized")

    def validate(
        self,
        strategy: BaseStrategy,
        symbol: str = 'AAPL',
        run_multi_symbol: bool = False,
        symbols_to_test: Optional[List[str]] = None,
        save_to_db: bool = True,
        verbose: bool = True
    ) -> ValidationReport:
        """
        Run full validation pipeline.

        1. Load data
        2. Backtest
        3. Monte Carlo
        4. Optional multi-symbol
        5. Check thresholds
        6. Score and report
        """
        metadata = strategy.get_metadata()

        print(f"\n{'='*60}")
        print(f"VALIDATION: {metadata.name} v{metadata.version}")
        print(f"{'='*60}\n")

        # Load data
        print(f"Loading {symbol} data...")
        data = self.data_loader.load_daily(symbol, years=config.DAILY_YEARS)
        print(f"Loaded {len(data)} candles")

        # Backtest
        print(f"\nRunning backtest...")
        backtest = self.backtester.run(strategy, data)
        print(f"Win Rate: {backtest.win_rate*100:.1f}%, Trades: {backtest.total_trades}")

        # Monte Carlo
        print(f"\nRunning Monte Carlo ({config.MONTE_CARLO_RUNS} runs)...")
        mc = self.monte_carlo.run(strategy, data, verbose=verbose)

        # Multi-symbol
        multi_results = None
        if run_multi_symbol:
            print(f"\nMulti-symbol testing...")
            symbols = symbols_to_test or db.get_stock_symbols()[:10]
            multi_results = self._test_multi_symbol(strategy, symbols)

        # Checks
        checks = self._run_checks(backtest, mc, multi_results)
        score = self._calculate_score(backtest, mc, checks)
        passed = all(checks.values()) and score >= config.MIN_PRODUCTION_SCORE

        # Warnings
        warnings = self._generate_warnings(backtest, mc, checks)

        report = ValidationReport(
            strategy_name=metadata.name,
            version=metadata.version,
            passed=passed,
            score=score,
            backtest=backtest,
            monte_carlo=mc,
            multi_symbol=multi_results,
            checks=checks,
            warnings=warnings,
        )

        # Print summary
        self._print_summary(report)

        # Generate chart
        signals = strategy.generate_signals(data)
        confidences = strategy.get_confidence_scores(data)
        filtered = signals * (confidences >= config.MIN_CONFIDENCE)
        plot_summary(backtest, data, filtered, symbol, metadata.name)

        # Save to DB
        if save_to_db:
            self._save_to_db(report, backtest, mc)

        return report

    def _test_multi_symbol(
        self,
        strategy: BaseStrategy,
        symbols: List[str]
    ) -> Dict[str, BacktestResults]:
        """Test on multiple symbols"""
        results = {}
        for sym in symbols:
            try:
                data = self.data_loader.load_daily(sym, years=config.DAILY_YEARS)
                results[sym] = self.backtester.run(strategy, data)
                print(f"  {sym}: {results[sym].win_rate*100:.1f}%")
            except Exception as e:
                logger.warning(f"  {sym}: failed - {e}")
        return results

    def _run_checks(
        self,
        backtest: BacktestResults,
        mc: MonteCarloResults,
        multi: Optional[Dict] = None
    ) -> Dict[str, bool]:
        """Run threshold checks"""
        checks = {
            'win_rate': backtest.win_rate >= config.MIN_WIN_RATE,
            'sharpe': backtest.sharpe_ratio >= config.MIN_SHARPE,
            'trades': backtest.total_trades >= config.MIN_TRADES,
            'robustness': mc.robustness_score >= config.MIN_ROBUSTNESS,
            'consistency': mc.consistency_score >= 0.5,
        }

        if multi:
            rates = [r.win_rate for r in multi.values()]
            checks['multi_symbol'] = np.std(rates) < np.mean(rates) * 0.5

        return checks

    def _calculate_score(
        self,
        backtest: BacktestResults,
        mc: MonteCarloResults,
        checks: Dict[str, bool]
    ) -> float:
        """Calculate production readiness score (0-100)"""
        score = 0.0

        # Win rate (30 pts)
        if backtest.win_rate >= config.MIN_WIN_RATE:
            score += min(30, (backtest.win_rate / config.MIN_WIN_RATE) * 30)

        # Sharpe (25 pts)
        if backtest.sharpe_ratio >= config.MIN_SHARPE:
            score += min(25, (backtest.sharpe_ratio / config.MIN_SHARPE) * 25)

        # Robustness (25 pts)
        score += mc.robustness_score * 25

        # Trades (10 pts)
        if backtest.total_trades >= config.MIN_TRADES:
            score += min(10, (backtest.total_trades / 100) * 10)

        # All checks bonus (10 pts)
        if all(checks.values()):
            score += 10

        return min(100, score)

    def _generate_warnings(
        self,
        backtest: BacktestResults,
        mc: MonteCarloResults,
        checks: Dict[str, bool]
    ) -> List[str]:
        """Generate warnings"""
        warnings = []

        if backtest.win_rate < config.MIN_WIN_RATE:
            warnings.append(f"Win rate {backtest.win_rate*100:.1f}% < {config.MIN_WIN_RATE*100}%")

        if backtest.sharpe_ratio < config.MIN_SHARPE:
            warnings.append(f"Sharpe {backtest.sharpe_ratio:.2f} < {config.MIN_SHARPE}")

        if mc.robustness_score < 0.6:
            warnings.append(f"Low robustness: {mc.robustness_score:.2f}")

        if backtest.total_trades < 50:
            warnings.append(f"Only {backtest.total_trades} trades")

        return warnings

    def _print_summary(self, report: ValidationReport) -> None:
        """Print validation summary"""
        status = "PASSED" if report.passed else "FAILED"

        print(f"\n{'='*60}")
        print(f"RESULT: {status} (Score: {report.score:.0f}/100)")
        print(f"{'='*60}")

        print(f"\nBacktest:")
        print(f"  Win Rate: {report.backtest.win_rate*100:.1f}%")
        print(f"  Sharpe: {report.backtest.sharpe_ratio:.2f}")
        print(f"  Max DD: {report.backtest.max_drawdown*100:.1f}%")
        print(f"  Trades: {report.backtest.total_trades}")

        print(f"\nMonte Carlo:")
        print(f"  Mean WR: {report.monte_carlo.mean_win_rate*100:.1f}% +/- {report.monte_carlo.std_win_rate*100:.1f}%")
        print(f"  Robustness: {report.monte_carlo.robustness_score:.2f}")

        print(f"\nChecks:")
        for name, passed in report.checks.items():
            print(f"  {'[x]' if passed else '[ ]'} {name}")

        if report.warnings:
            print(f"\nWarnings:")
            for w in report.warnings:
                print(f"  - {w}")

        print()

    def _save_to_db(
        self,
        report: ValidationReport,
        backtest: BacktestResults,
        mc: MonteCarloResults
    ) -> None:
        """Save results to database"""
        try:
            db.save_strategy_test_result(
                strategy_name=report.strategy_name,
                test_type='validation',
                win_rate=backtest.win_rate,
                sharpe_ratio=backtest.sharpe_ratio,
                total_trades=backtest.total_trades,
                robustness_score=mc.robustness_score,
                production_readiness_score=report.score,
                passed=report.passed,
                warnings=report.warnings,
                recommendations=[],
                full_results=report.to_dict()
            )

            if report.passed:
                db.update_strategy_production_status(
                    strategy_name=report.strategy_name,
                    is_production_ready=True,
                    best_win_rate=backtest.win_rate,
                    best_sharpe_ratio=backtest.sharpe_ratio
                )

            logger.info("Results saved to database")
        except Exception as e:
            logger.warning(f"DB save failed: {e}")
