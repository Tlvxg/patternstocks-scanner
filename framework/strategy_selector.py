"""
Smart Strategy Selector

Solves the problem: Different strategies work better on different stocks.

Solution:
1. Test all strategies on a symbol
2. Rank by performance
3. Store best strategy per symbol
4. Only alert when using proven strategy for that symbol
"""

import json
from pathlib import Path
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple
import logging

from framework.backtester import Backtester
from framework.data_loader import DataLoader
import config

logger = logging.getLogger(__name__)

# Store strategy mappings
MAPPINGS_FILE = Path(__file__).parent.parent / 'data' / 'strategy_mappings.json'


@dataclass
class StrategyScore:
    """Score for a strategy on a specific symbol"""
    strategy_name: str
    symbol: str
    win_rate: float
    sharpe_ratio: float
    total_trades: int
    confidence: str  # "high", "medium", "low", "not_recommended"

    def to_dict(self):
        return {
            'strategy_name': self.strategy_name,
            'symbol': self.symbol,
            'win_rate': self.win_rate,
            'sharpe_ratio': self.sharpe_ratio,
            'total_trades': self.total_trades,
            'confidence': self.confidence,
        }


class StrategySelector:
    """
    Automatically select best strategy for each symbol.

    Usage:
        selector = StrategySelector()

        # Find best strategy for a symbol
        best = selector.find_best_strategy("AAPL")
        print(f"Use {best.strategy_name} for AAPL ({best.win_rate}% win rate)")

        # Check if we should alert
        if selector.should_alert("AAPL", "head_and_shoulders"):
            send_alert()
    """

    def __init__(self, strategies: Dict = None):
        """
        Initialize selector.

        Args:
            strategies: Dict of {name: strategy_instance}
        """
        self.backtester = Backtester()
        self.loader = DataLoader()
        self.strategies = strategies or self._load_default_strategies()
        self.mappings = self._load_mappings()

    def _load_default_strategies(self) -> Dict:
        """Load all available strategies"""
        from strategies.ported.head_and_shoulders import HeadAndShouldersStrategy, InverseHeadAndShouldersStrategy
        from strategies.ported.double_top_bottom import DoubleTopStrategy, DoubleBottomStrategy
        from strategies.ported.doji_hammer import DojiStrategy, HammerStrategy
        from strategies.ported.engulfing import BullishEngulfingStrategy, BearishEngulfingStrategy
        from strategies.ported.volume_patterns import VolumeSpikeStrategy, VolumeBreakoutStrategy
        from strategies.ported.triangle_flag import TriangleFlagStrategy, InverseTriangleFlagStrategy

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
            'triangle_flag': TriangleFlagStrategy(),
            'inverse_triangle_flag': InverseTriangleFlagStrategy(),
        }

    def _load_mappings(self) -> Dict:
        """Load saved strategy mappings"""
        if MAPPINGS_FILE.exists():
            try:
                with open(MAPPINGS_FILE) as f:
                    return json.load(f)
            except:
                pass
        return {}

    def _save_mappings(self):
        """Save strategy mappings"""
        MAPPINGS_FILE.parent.mkdir(exist_ok=True)
        with open(MAPPINGS_FILE, 'w') as f:
            json.dump(self.mappings, f, indent=2)

    def _calculate_confidence(self, win_rate: float, trades: int) -> str:
        """
        Calculate confidence level.

        High: >60% win rate AND >5 trades
        Medium: >55% win rate AND >3 trades
        Low: >50% win rate AND >1 trades
        Not Recommended: <=50% or no trades
        """
        if trades == 0:
            return "not_recommended"
        if win_rate >= 0.60 and trades >= 5:
            return "high"
        elif win_rate >= 0.55 and trades >= 3:
            return "medium"
        elif win_rate > 0.50 and trades >= 1:
            return "low"
        else:
            return "not_recommended"

    def analyze_symbol(self, symbol: str, years: int = 1) -> List[StrategyScore]:
        """
        Test all strategies on a symbol and rank them.

        Args:
            symbol: Stock symbol
            years: Years of data to test

        Returns:
            List of StrategyScore, sorted by win rate (best first)
        """
        print(f"\nAnalyzing {symbol}...")

        try:
            data = self.loader.load_daily(symbol, years=years)
        except Exception as e:
            print(f"Failed to load {symbol}: {e}")
            return []

        scores = []

        for name, strategy in self.strategies.items():
            try:
                result = self.backtester.run(strategy, data)

                confidence = self._calculate_confidence(
                    result.win_rate,
                    result.total_trades
                )

                score = StrategyScore(
                    strategy_name=name,
                    symbol=symbol,
                    win_rate=result.win_rate,
                    sharpe_ratio=result.sharpe_ratio,
                    total_trades=result.total_trades,
                    confidence=confidence
                )
                scores.append(score)

            except Exception as e:
                logger.warning(f"Failed {name} on {symbol}: {e}")

        # Sort by win rate (best first)
        scores.sort(key=lambda x: x.win_rate, reverse=True)

        # Save best strategy for this symbol
        if scores:
            best = scores[0]
            self.mappings[symbol] = {
                'best_strategy': best.strategy_name,
                'win_rate': best.win_rate,
                'confidence': best.confidence,
                'all_scores': [s.to_dict() for s in scores]
            }
            self._save_mappings()

        return scores

    def find_best_strategy(self, symbol: str) -> Optional[StrategyScore]:
        """
        Get the best strategy for a symbol.

        If not analyzed yet, runs analysis first.

        Args:
            symbol: Stock symbol

        Returns:
            Best StrategyScore or None
        """
        # Check if we have cached results
        if symbol in self.mappings:
            m = self.mappings[symbol]
            return StrategyScore(
                strategy_name=m['best_strategy'],
                symbol=symbol,
                win_rate=m['win_rate'],
                sharpe_ratio=0,  # Not stored in simple mapping
                total_trades=0,
                confidence=m['confidence']
            )

        # Run analysis
        scores = self.analyze_symbol(symbol)
        return scores[0] if scores else None

    def should_alert(self, symbol: str, strategy_name: str) -> Tuple[bool, str]:
        """
        Check if we should send an alert for this symbol/strategy combo.

        Returns:
            (should_alert: bool, reason: str)
        """
        if symbol not in self.mappings:
            # Unknown symbol - analyze first
            self.analyze_symbol(symbol)

        if symbol not in self.mappings:
            return False, "Could not analyze symbol"

        mapping = self.mappings[symbol]
        best = mapping['best_strategy']
        confidence = mapping['confidence']

        # Rule 1: Don't alert if best strategy has low confidence
        if confidence == "not_recommended":
            return False, f"No reliable strategy for {symbol}"

        # Rule 2: Only alert if using the best strategy for this symbol
        if strategy_name != best:
            return False, f"Use {best} for {symbol} instead (better performance)"

        # Rule 3: Only alert on high/medium confidence
        if confidence in ["high", "medium"]:
            return True, f"OK - {strategy_name} is optimal for {symbol} ({confidence} confidence)"

        return False, f"Low confidence for {strategy_name} on {symbol}"

    def get_recommendation(self, symbol: str) -> Dict:
        """
        Get full recommendation for a symbol.

        Returns:
            Dict with recommendation details
        """
        if symbol not in self.mappings:
            self.analyze_symbol(symbol)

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
            'win_rate': f"{m['win_rate']*100:.1f}%",
            'confidence': m['confidence'],
            'should_trade': m['confidence'] in ['high', 'medium'],
            'message': self._get_recommendation_message(m)
        }

    def _get_recommendation_message(self, mapping: Dict) -> str:
        """Generate human-readable recommendation"""
        strategy = mapping['best_strategy'].replace('_', ' ').title()
        wr = mapping['win_rate'] * 100
        conf = mapping['confidence']

        if conf == 'high':
            return f"STRONG: Use {strategy} ({wr:.0f}% win rate)"
        elif conf == 'medium':
            return f"GOOD: Use {strategy} ({wr:.0f}% win rate)"
        elif conf == 'low':
            return f"CAUTION: {strategy} is best but only {wr:.0f}%"
        else:
            return f"AVOID: No reliable strategy (best is {wr:.0f}%)"

    def analyze_multiple(self, symbols: List[str]) -> Dict[str, Dict]:
        """
        Analyze multiple symbols and get recommendations.

        Args:
            symbols: List of stock symbols

        Returns:
            Dict of {symbol: recommendation}
        """
        results = {}
        for symbol in symbols:
            print(f"\n{'='*40}")
            results[symbol] = self.get_recommendation(symbol)
        return results

    def print_recommendation(self, symbol: str):
        """Print formatted recommendation"""
        rec = self.get_recommendation(symbol)

        print(f"\n{'='*50}")
        print(f"  RECOMMENDATION: {symbol}")
        print(f"{'='*50}")
        print(f"  Strategy: {rec['recommended_strategy'].replace('_', ' ').title()}")
        print(f"  Win Rate: {rec['win_rate']}")
        print(f"  Confidence: {rec['confidence'].upper()}")
        print(f"  Trade?: {'YES' if rec['should_trade'] else 'NO'}")
        print(f"\n  {rec['message']}")
        print(f"{'='*50}\n")


def demo():
    """Demo the strategy selector"""
    selector = StrategySelector()

    # Analyze both symbols
    print("\n" + "="*60)
    print("  SMART STRATEGY SELECTOR DEMO")
    print("="*60)

    for symbol in ['AAPL', 'AMD']:
        scores = selector.analyze_symbol(symbol)

        print(f"\n{symbol} - Strategy Rankings:")
        print("-" * 40)
        for i, score in enumerate(scores[:5], 1):
            conf_icon = {"high": "★★★", "medium": "★★", "low": "★", "not_recommended": "✗"}
            print(f"  {i}. {score.strategy_name:25s} {score.win_rate*100:5.1f}%  {conf_icon[score.confidence]}")

        selector.print_recommendation(symbol)


if __name__ == '__main__':
    demo()

