"""
Pattern Validation Service

EDUCATIONAL PURPOSE ONLY - NOT TRADING ADVICE

This service tracks whether detected patterns behave according to
technical analysis theory. It validates if the expected price movement
occurred after pattern detection.

Key concept: We're tracking "Did the pattern work?" NOT "Should you trade this?"
"""

import logging
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional
import yfinance as yf
import json

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from database.client import supabase_client, log_system_event

logger = logging.getLogger(__name__)


# Legal disclaimer - MUST be shown with all pattern information
DISCLAIMER = """
EDUCATIONAL INFORMATION ONLY: This pattern analysis is for educational and
informational purposes only. It is NOT a recommendation to buy, sell, or hold
any security. Past pattern behavior does not guarantee future results.
"""


class PatternValidator:
    """
    Validates whether detected patterns behaved as technical analysis
    theory predicts.

    This is EDUCATIONAL - tracking pattern accuracy, not trading signals.
    """

    def __init__(self, validation_window_days: int = 30):
        """
        Initialize pattern validator.

        Args:
            validation_window_days: Days to monitor a pattern before expiring
        """
        self.validation_window_days = validation_window_days
        self.validation_rules = {}
        self._load_validation_rules()

    def _load_validation_rules(self) -> None:
        """Load validation rules for each pattern type."""
        try:
            response = supabase_client.table('pattern_validation_rules').select('*').execute()
            self.validation_rules = {
                rule['pattern_type_id']: rule
                for rule in (response.data or [])
            }
            logger.info(f"Loaded validation rules for {len(self.validation_rules)} patterns")
        except Exception as e:
            logger.error(f"Failed to load validation rules: {e}")

    def create_pattern_case(
        self,
        stock_id: str,
        pattern_type_id: str,
        price_at_detection: float,
        detection_confidence: float,
        pattern_data: Dict[str, Any] = None,
        pattern_detection_id: str = None
    ) -> Optional[Dict[str, Any]]:
        """
        Create a new pattern case for validation tracking.

        Args:
            stock_id: Stock UUID
            pattern_type_id: Pattern type UUID
            price_at_detection: Current price when pattern detected
            detection_confidence: Confidence score (0-1)
            pattern_data: Additional pattern details (key levels, coordinates)
            pattern_detection_id: Link to pattern_detections table

        Returns:
            Created case record
        """
        try:
            # Get validation rules for this pattern
            rules = self.validation_rules.get(pattern_type_id, {})

            # Determine expected direction
            expected_direction = rules.get('expected_direction', 'neutral')
            if expected_direction == 'either':
                expected_direction = 'neutral'

            # Calculate expected movement (from rules or default)
            expected_movement = rules.get('typical_movement_percent_min', 5)
            expected_timeframe = rules.get('typical_completion_days_max', 30)

            # Get pattern theory description
            theory_description = rules.get('what_it_indicates',
                'This pattern historically indicates potential price movement.')

            # Prepare key levels from pattern data
            key_level_1 = pattern_data.get('key_level_1') if pattern_data else None
            key_level_1_name = pattern_data.get('key_level_1_name', 'Key Level') if pattern_data else None
            key_level_2 = pattern_data.get('key_level_2') if pattern_data else None
            key_level_2_name = pattern_data.get('key_level_2_name') if pattern_data else None

            data = {
                'stock_id': stock_id,
                'pattern_type_id': pattern_type_id,
                'pattern_detection_id': pattern_detection_id,
                'detection_date': datetime.utcnow().isoformat(),
                'timeframe': pattern_data.get('timeframe', '1d') if pattern_data else '1d',
                'price_at_detection': price_at_detection,
                'pattern_start_price': pattern_data.get('start_price') if pattern_data else None,
                'pattern_end_price': pattern_data.get('end_price') if pattern_data else None,
                'key_level_1': key_level_1,
                'key_level_1_name': key_level_1_name,
                'key_level_2': key_level_2,
                'key_level_2_name': key_level_2_name,
                'expected_direction': expected_direction,
                'expected_movement_percent': expected_movement,
                'expected_timeframe_days': expected_timeframe,
                'pattern_theory_description': theory_description,
                'validation_status': 'monitoring',
                'detection_confidence': detection_confidence,
                'pattern_quality_score': pattern_data.get('quality_score') if pattern_data else None,
                'pattern_coordinates': pattern_data.get('coordinates') if pattern_data else None,
                'current_price': price_at_detection,
                'highest_price_after': price_at_detection,
                'lowest_price_after': price_at_detection,
                'last_price_update': datetime.utcnow().isoformat()
            }

            response = supabase_client.table('pattern_cases').insert(data).execute()

            if response.data:
                case = response.data[0]
                logger.info(f"Created pattern case {case['id'][:8]}... for validation")

                # Create initial analysis
                self._create_case_analysis(
                    case_id=case['id'],
                    analysis_type='detection',
                    title='Pattern Detected',
                    summary=f"A {expected_direction} pattern was detected with {detection_confidence*100:.0f}% confidence.",
                    detailed_explanation=theory_description,
                    key_learnings=['Pattern identified by algorithm', 'Monitoring for expected behavior']
                )

                return case

            return None

        except Exception as e:
            logger.error(f"Failed to create pattern case: {e}")
            return None

    def _create_case_analysis(
        self,
        case_id: str,
        analysis_type: str,
        title: str,
        summary: str,
        detailed_explanation: str = None,
        technical_factors: List[Dict] = None,
        key_learnings: List[str] = None,
        chart_annotations: List[Dict] = None
    ) -> bool:
        """Create an analysis entry for a case."""
        try:
            data = {
                'case_id': case_id,
                'analysis_type': analysis_type,
                'title': title,
                'summary': summary,
                'detailed_explanation': detailed_explanation,
                'technical_factors': technical_factors,
                'key_learnings': key_learnings,
                'chart_annotations': chart_annotations
            }
            supabase_client.table('pattern_case_analysis').insert(data).execute()
            return True
        except Exception as e:
            logger.error(f"Failed to create case analysis: {e}")
            return False

    def get_price_history(self, symbol: str, start_date: datetime, end_date: datetime = None) -> List[Dict]:
        """
        Get price history for a stock.

        Args:
            symbol: Stock symbol
            start_date: Start date
            end_date: End date (defaults to now)

        Returns:
            List of OHLCV data
        """
        try:
            if end_date is None:
                end_date = datetime.utcnow()

            ticker = yf.Ticker(symbol)
            data = ticker.history(start=start_date.strftime('%Y-%m-%d'),
                                  end=end_date.strftime('%Y-%m-%d'))

            if data.empty:
                return []

            history = []
            for date, row in data.iterrows():
                history.append({
                    'date': date.strftime('%Y-%m-%d'),
                    'open': float(row['Open']),
                    'high': float(row['High']),
                    'low': float(row['Low']),
                    'close': float(row['Close']),
                    'volume': int(row['Volume'])
                })

            return history

        except Exception as e:
            logger.error(f"Failed to get price history for {symbol}: {e}")
            return []

    def validate_case(self, case: Dict[str, Any]) -> Dict[str, Any]:
        """
        Check if a pattern case should be validated/invalidated.

        Args:
            case: Pattern case record

        Returns:
            Validation result dict
        """
        try:
            # Get stock symbol
            stock_response = supabase_client.table('stocks').select('symbol').eq('id', case['stock_id']).execute()
            if not stock_response.data:
                return {'status': 'error', 'message': 'Stock not found'}

            symbol = stock_response.data[0]['symbol']

            # Get current price data
            detection_date = datetime.fromisoformat(case['detection_date'].replace('Z', '+00:00'))
            price_history = self.get_price_history(symbol, detection_date)

            if not price_history:
                return {'status': 'monitoring', 'message': 'No price data available'}

            # Calculate price movement
            current_price = price_history[-1]['close']
            price_at_detection = float(case['price_at_detection'])
            movement_percent = ((current_price - price_at_detection) / price_at_detection) * 100

            # Track high/low
            high_prices = [p['high'] for p in price_history]
            low_prices = [p['low'] for p in price_history]
            highest_price = max(high_prices)
            lowest_price = min(low_prices)

            highest_date = price_history[high_prices.index(highest_price)]['date']
            lowest_date = price_history[low_prices.index(lowest_price)]['date']

            # Get validation rules
            rules = self.validation_rules.get(case['pattern_type_id'], {})
            min_movement = rules.get('min_movement_for_validation', 3)
            validation_window = rules.get('validation_window_days', 30)

            # Determine validation status
            expected_direction = case['expected_direction']
            days_since_detection = (datetime.utcnow().replace(tzinfo=detection_date.tzinfo) - detection_date).days

            # Check key level breaches
            key_level_1_breached = False
            key_level_1_breach_date = None
            if case.get('key_level_1'):
                key_level = float(case['key_level_1'])
                for p in price_history:
                    if expected_direction == 'bullish' and p['high'] >= key_level:
                        key_level_1_breached = True
                        key_level_1_breach_date = p['date']
                        break
                    elif expected_direction == 'bearish' and p['low'] <= key_level:
                        key_level_1_breached = True
                        key_level_1_breach_date = p['date']
                        break

            # Determine status
            status = 'monitoring'
            actual_direction = 'neutral'
            validation_notes = None

            if expected_direction == 'bullish':
                max_up_move = ((highest_price - price_at_detection) / price_at_detection) * 100
                max_down_move = ((lowest_price - price_at_detection) / price_at_detection) * 100

                if max_up_move >= min_movement:
                    status = 'validated'
                    actual_direction = 'bullish'
                    validation_notes = f"Pattern validated: Price moved up {max_up_move:.1f}% as expected. " \
                                       f"Theory predicted bullish movement, which occurred."
                elif max_down_move <= -min_movement:
                    status = 'invalidated'
                    actual_direction = 'bearish'
                    validation_notes = f"Pattern invalidated: Price moved down {abs(max_down_move):.1f}% instead of up. " \
                                       f"The expected bullish movement did not occur."
                elif days_since_detection >= validation_window:
                    status = 'expired'
                    validation_notes = f"Validation window expired after {validation_window} days. " \
                                       f"Price moved {movement_percent:.1f}% but did not reach validation threshold."

            elif expected_direction == 'bearish':
                max_up_move = ((highest_price - price_at_detection) / price_at_detection) * 100
                max_down_move = ((lowest_price - price_at_detection) / price_at_detection) * 100

                if max_down_move <= -min_movement:
                    status = 'validated'
                    actual_direction = 'bearish'
                    validation_notes = f"Pattern validated: Price moved down {abs(max_down_move):.1f}% as expected. " \
                                       f"Theory predicted bearish movement, which occurred."
                elif max_up_move >= min_movement:
                    status = 'invalidated'
                    actual_direction = 'bullish'
                    validation_notes = f"Pattern invalidated: Price moved up {max_up_move:.1f}% instead of down. " \
                                       f"The expected bearish movement did not occur."
                elif days_since_detection >= validation_window:
                    status = 'expired'
                    validation_notes = f"Validation window expired after {validation_window} days. " \
                                       f"Price moved {movement_percent:.1f}% but did not reach validation threshold."

            else:  # neutral
                if days_since_detection >= validation_window:
                    status = 'expired'
                    validation_notes = "Validation window expired."

            # Calculate actual movement for the direction it went
            if actual_direction == 'bullish':
                actual_movement = ((highest_price - price_at_detection) / price_at_detection) * 100
            elif actual_direction == 'bearish':
                actual_movement = ((lowest_price - price_at_detection) / price_at_detection) * 100
            else:
                actual_movement = movement_percent

            return {
                'status': status,
                'current_price': current_price,
                'highest_price': highest_price,
                'lowest_price': lowest_price,
                'highest_date': highest_date,
                'lowest_date': lowest_date,
                'movement_percent': movement_percent,
                'actual_direction': actual_direction,
                'actual_movement_percent': actual_movement,
                'days_since_detection': days_since_detection,
                'key_level_1_breached': key_level_1_breached,
                'key_level_1_breach_date': key_level_1_breach_date,
                'validation_notes': validation_notes,
                'price_history': price_history
            }

        except Exception as e:
            logger.error(f"Failed to validate case {case.get('id')}: {e}")
            return {'status': 'error', 'message': str(e)}

    def update_monitoring_cases(self) -> Dict[str, Any]:
        """
        Check all monitoring cases and update their status.

        Returns:
            Statistics about updates
        """
        stats = {
            'checked': 0,
            'validated': 0,
            'invalidated': 0,
            'expired': 0,
            'still_monitoring': 0,
            'errors': 0
        }

        try:
            # Get all monitoring cases
            response = supabase_client.table('pattern_cases').select(
                '*, stocks(symbol), pattern_types(name)'
            ).eq('validation_status', 'monitoring').execute()

            cases = response.data or []
            stats['checked'] = len(cases)

            logger.info(f"Checking {len(cases)} pattern cases for validation...")

            for case in cases:
                try:
                    result = self.validate_case(case)

                    if result['status'] == 'error':
                        stats['errors'] += 1
                        continue

                    # Update case
                    update_data = {
                        'current_price': result['current_price'],
                        'highest_price_after': result['highest_price'],
                        'lowest_price_after': result['lowest_price'],
                        'highest_price_date': result['highest_date'],
                        'lowest_price_date': result['lowest_date'],
                        'last_price_update': datetime.utcnow().isoformat(),
                        'key_level_1_breached': result['key_level_1_breached'],
                        'key_level_1_breach_date': result['key_level_1_breach_date'],
                        'updated_at': datetime.utcnow().isoformat()
                    }

                    if result['status'] != 'monitoring':
                        update_data['validation_status'] = result['status']
                        update_data['actual_direction'] = result['actual_direction']
                        update_data['actual_movement_percent'] = result['actual_movement_percent']
                        update_data['actual_days_to_move'] = result['days_since_detection']
                        update_data['validated_at'] = datetime.utcnow().isoformat()
                        update_data['validation_notes'] = result['validation_notes']

                        # Store chart data
                        update_data['chart_data_json'] = json.dumps(result['price_history'])

                        stats[result['status']] = stats.get(result['status'], 0) + 1

                        # Create conclusion analysis
                        symbol = case.get('stocks', {}).get('symbol', 'N/A')
                        pattern_name = case.get('pattern_types', {}).get('name', 'Pattern')

                        self._create_case_analysis(
                            case_id=case['id'],
                            analysis_type='conclusion',
                            title=f"Pattern {result['status'].title()}: {symbol}",
                            summary=result['validation_notes'],
                            detailed_explanation=self._generate_conclusion_explanation(case, result),
                            key_learnings=self._generate_key_learnings(result)
                        )

                        logger.info(f"Case {case['id'][:8]}... {result['status']}: {symbol} - {pattern_name}")

                    else:
                        stats['still_monitoring'] += 1

                    supabase_client.table('pattern_cases').update(update_data).eq('id', case['id']).execute()

                    # Store price history
                    self._store_price_history(case['id'], result.get('price_history', []), case['detection_date'])

                except Exception as e:
                    logger.error(f"Error processing case {case.get('id')}: {e}")
                    stats['errors'] += 1

            log_system_event(
                level='INFO',
                component='pattern_validator',
                message=f"Pattern validation check completed",
                metadata=stats
            )

            logger.info(f"Validation check complete: {stats}")
            return stats

        except Exception as e:
            logger.error(f"Failed to update monitoring cases: {e}")
            return stats

    def _store_price_history(self, case_id: str, price_history: List[Dict], detection_date: str) -> None:
        """Store price history for a case."""
        try:
            detection = datetime.fromisoformat(detection_date.replace('Z', '+00:00'))
            detection_price = None

            for price in price_history:
                price_date = datetime.strptime(price['date'], '%Y-%m-%d')
                days_since = (price_date.replace(tzinfo=detection.tzinfo) - detection).days

                if detection_price is None:
                    detection_price = price['close']

                percent_change = ((price['close'] - detection_price) / detection_price) * 100 if detection_price else 0

                data = {
                    'case_id': case_id,
                    'price_date': price['date'],
                    'open_price': price['open'],
                    'high_price': price['high'],
                    'low_price': price['low'],
                    'close_price': price['close'],
                    'volume': price['volume'],
                    'days_since_detection': days_since,
                    'percent_change_from_detection': percent_change
                }

                supabase_client.table('pattern_case_prices').upsert(
                    data, on_conflict='case_id,price_date'
                ).execute()

        except Exception as e:
            logger.error(f"Failed to store price history: {e}")

    def _generate_conclusion_explanation(self, case: Dict, result: Dict) -> str:
        """Generate detailed explanation for case conclusion."""
        expected = case.get('expected_direction', 'movement')
        actual = result.get('actual_direction', 'unknown')
        movement = result.get('actual_movement_percent', 0)
        days = result.get('days_since_detection', 0)

        if result['status'] == 'validated':
            return (
                f"The detected pattern was VALIDATED. Technical analysis theory predicted "
                f"a {expected} movement, and the price did move in that direction by {abs(movement):.1f}% "
                f"over {days} days. This demonstrates that the pattern's expected behavior occurred. "
                f"\n\nNote: This validation is for educational purposes - past pattern behavior "
                f"does not guarantee future results."
            )
        elif result['status'] == 'invalidated':
            return (
                f"The detected pattern was INVALIDATED. Technical analysis theory predicted "
                f"a {expected} movement, but the price moved {actual} by {abs(movement):.1f}% instead. "
                f"This demonstrates that the pattern did NOT behave as theory predicts. "
                f"\n\nPossible reasons: Market conditions, external events, or pattern false positive."
            )
        else:  # expired
            return (
                f"The validation window of {case.get('expected_timeframe_days', 30)} days expired "
                f"without a clear outcome. The price moved {abs(movement):.1f}% but did not reach "
                f"the validation threshold. This is recorded as an inconclusive case."
            )

    def _generate_key_learnings(self, result: Dict) -> List[str]:
        """Generate educational key learnings from the result."""
        learnings = []

        if result['status'] == 'validated':
            learnings.append("Pattern behavior matched technical analysis theory")
            learnings.append(f"Movement occurred within {result['days_since_detection']} days")
            if result.get('key_level_1_breached'):
                learnings.append("Key level was breached as expected")
        elif result['status'] == 'invalidated':
            learnings.append("Pattern did not behave as theory predicts")
            learnings.append("Market moved contrary to pattern expectation")
            learnings.append("Reminder: Patterns are probabilistic, not guaranteed")
        else:
            learnings.append("Insufficient movement within validation window")
            learnings.append("Pattern neither confirmed nor denied conclusively")

        return learnings

    def get_pattern_statistics(self, pattern_type_id: str = None, days: int = 90) -> Dict[str, Any]:
        """
        Get validation statistics for patterns.

        Args:
            pattern_type_id: Optional filter by pattern type
            days: Number of days to analyze

        Returns:
            Statistics dict
        """
        try:
            cutoff = (datetime.utcnow() - timedelta(days=days)).isoformat()

            query = supabase_client.table('pattern_cases').select('*').gte('detection_date', cutoff)

            if pattern_type_id:
                query = query.eq('pattern_type_id', pattern_type_id)

            response = query.execute()
            cases = response.data or []

            if not cases:
                return {'total_cases': 0, 'validation_rate': None}

            total = len(cases)
            validated = len([c for c in cases if c['validation_status'] == 'validated'])
            invalidated = len([c for c in cases if c['validation_status'] == 'invalidated'])
            monitoring = len([c for c in cases if c['validation_status'] == 'monitoring'])
            expired = len([c for c in cases if c['validation_status'] == 'expired'])

            concluded = validated + invalidated
            validation_rate = (validated / concluded * 100) if concluded > 0 else None

            movements = [c['actual_movement_percent'] for c in cases
                         if c.get('actual_movement_percent') is not None]
            avg_movement = sum(movements) / len(movements) if movements else None

            return {
                'period_days': days,
                'total_cases': total,
                'validated': validated,
                'invalidated': invalidated,
                'monitoring': monitoring,
                'expired': expired,
                'validation_rate': round(validation_rate, 1) if validation_rate else None,
                'avg_movement_percent': round(avg_movement, 2) if avg_movement else None,
                'disclaimer': DISCLAIMER
            }

        except Exception as e:
            logger.error(f"Failed to get pattern statistics: {e}")
            return {}

    def get_case_report(self, case_id: str) -> Dict[str, Any]:
        """
        Get detailed report for a specific case.

        Args:
            case_id: Pattern case UUID

        Returns:
            Complete case report with analysis
        """
        try:
            # Get case
            case_response = supabase_client.table('pattern_cases').select(
                '*, stocks(*), pattern_types(*)'
            ).eq('id', case_id).single().execute()

            if not case_response.data:
                return {'error': 'Case not found'}

            case = case_response.data

            # Get analysis
            analysis_response = supabase_client.table('pattern_case_analysis').select('*').eq(
                'case_id', case_id
            ).order('analysis_date').execute()

            # Get price history
            prices_response = supabase_client.table('pattern_case_prices').select('*').eq(
                'case_id', case_id
            ).order('price_date').execute()

            # Get validation rules
            rules = self.validation_rules.get(case['pattern_type_id'], {})

            return {
                'case': case,
                'stock': case.get('stocks', {}),
                'pattern': case.get('pattern_types', {}),
                'analysis': analysis_response.data or [],
                'price_history': prices_response.data or [],
                'validation_rules': rules,
                'disclaimer': DISCLAIMER,
                'generated_at': datetime.utcnow().isoformat()
            }

        except Exception as e:
            logger.error(f"Failed to get case report: {e}")
            return {'error': str(e)}


def run_validation_check():
    """Run validation check (for cron job)."""
    validator = PatternValidator()
    return validator.update_monitoring_cases()


if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO)

    validator = PatternValidator()

    print("\n=== Checking Pattern Cases ===")
    stats = validator.update_monitoring_cases()
    print(f"Results: {stats}")

    print("\n=== Pattern Statistics (90 days) ===")
    stats = validator.get_pattern_statistics(days=90)
    print(f"Stats: {stats}")
