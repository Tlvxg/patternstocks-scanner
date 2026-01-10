"""
Alert Dispatcher Service

Sends pattern detection alerts to subscribed users via Telegram.
Notifies users when patterns are detected - NO trading recommendations.
Respects subscription tiers, notification preferences, and rate limits.
"""

import asyncio
import logging
from datetime import datetime
from typing import List, Dict, Any, Optional

from telegram import Bot
from telegram.error import TelegramError, Forbidden, BadRequest

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(__file__))))

from database.client import (
    get_users_with_notifications_enabled,
    get_active_subscription,
    get_user_plan,
    get_pattern_types,
    get_stock_by_symbol,
    get_pattern_type_by_name,
    get_stock_watchers,
    create_alert,
    mark_alert_sent,
    record_pattern_detection,
    log_system_event,
    can_user_receive_alert,
    increment_user_alert_count,
)
import config

logger = logging.getLogger(__name__)

# Rate limiting: Telegram allows 30 messages/second to different users
MESSAGES_PER_SECOND = 25
MESSAGE_DELAY = 1.0 / MESSAGES_PER_SECOND  # ~0.04 seconds


class AlertDispatcher:
    """
    Dispatches pattern detection alerts to users.

    Handles:
    - Subscription tier filtering (free/premium/pro)
    - User notification preferences
    - Rate limiting
    - Alert message formatting (NO trading recommendations)
    - Delivery tracking
    """

    def __init__(self, bot: Bot):
        """
        Initialize alert dispatcher.

        Args:
            bot: Telegram Bot instance
        """
        self.bot = bot
        self.pattern_types = {}  # Cache pattern type info
        self._load_pattern_types()

    def _load_pattern_types(self) -> None:
        """Load pattern types from database."""
        try:
            patterns = get_pattern_types(active_only=True)
            self.pattern_types = {p['name']: p for p in patterns}
            logger.info(f"Loaded {len(self.pattern_types)} pattern types")
        except Exception as e:
            logger.error(f"Failed to load pattern types: {e}")

    def format_alert_message(
        self,
        symbol: str,
        pattern_name: str,
        direction: str,  # 'bullish' or 'bearish'
        confidence: float,
        price: float,
        key_level: float = None,
        key_level_name: str = None,
        typical_move_min: float = None,
        typical_move_max: float = None,
        typical_days: int = None,
        case_id: str = None,
        metadata: Dict = None
    ) -> str:
        """
        Format pattern detection message for Telegram.

        NO trading recommendations - just pattern information.

        Args:
            symbol: Stock symbol
            pattern_name: Name of the pattern
            direction: Expected direction ('bullish' or 'bearish')
            confidence: Confidence score 0-1
            price: Current price
            key_level: Important price level (support/resistance/neckline)
            key_level_name: Name of the key level
            typical_move_min: Typical minimum move percent
            typical_move_max: Typical maximum move percent
            typical_days: Typical days to complete
            case_id: Pattern case ID for tracking
            metadata: Additional pattern details

        Returns:
            Formatted message string
        """
        # Direction emoji
        if direction == 'bullish':
            direction_emoji = "📈"
            direction_text = "↑ Bullish (typically rises)"
        elif direction == 'bearish':
            direction_emoji = "📉"
            direction_text = "↓ Bearish (typically falls)"
        else:
            direction_emoji = "📊"
            direction_text = "→ Neutral"

        # Confidence stars (1-5)
        stars = int(confidence * 5)
        confidence_display = "⭐" * stars + "☆" * (5 - stars)

        message = f"""
{direction_emoji} *Pattern Detected: {symbol}*

*Pattern:* {pattern_name}
*Confidence:* {confidence_display} ({confidence*100:.0f}%)
*Price:* ${price:.2f}

*Expected Behavior:*
  Direction: {direction_text}
"""

        # Add typical movement range if available
        if typical_move_min is not None and typical_move_max is not None:
            message += f"  Typical Move: {typical_move_min:.0f}% to {typical_move_max:.0f}%\n"

        if typical_days:
            message += f"  Timeframe: {typical_days} days\n"

        # Add key level if available
        if key_level is not None:
            level_name = key_level_name or "Key Level"
            message += f"\n*{level_name}:* ${key_level:.2f}\n"

        # Add pattern details from metadata
        if metadata:
            details = metadata.get('pattern_details', {})
            if details:
                message += "\n*Details:*\n"
                for key, value in list(details.items())[:3]:  # Limit to 3 details
                    if isinstance(value, float):
                        message += f"  {key}: {value:.2f}\n"
                    else:
                        message += f"  {key}: {value}\n"

        # Add tracking info
        message += "\n_We'll track if this pattern plays out._\n"

        if case_id:
            message += f"View case: /case\\_{case_id[:8]}\n"

        # Timestamp
        message += f"\n_Detected: {datetime.utcnow().strftime('%Y-%m-%d %H:%M')} UTC_"

        return message

    def can_user_receive_pattern(
        self,
        user_plan: str,
        pattern_min_plan: str
    ) -> bool:
        """
        Check if user's plan allows receiving this pattern.

        Args:
            user_plan: User's current plan (free/premium/pro)
            pattern_min_plan: Minimum plan required for pattern

        Returns:
            True if user can receive this pattern
        """
        plan_hierarchy = {'free': 0, 'premium': 1, 'pro': 2}
        user_level = plan_hierarchy.get(user_plan, 0)
        pattern_level = plan_hierarchy.get(pattern_min_plan, 0)
        return user_level >= pattern_level

    async def dispatch_alert(
        self,
        symbol: str,
        pattern_name: str,
        direction: str,  # 'bullish' or 'bearish'
        confidence: float,
        price: float,
        key_level: float = None,
        key_level_name: str = None,
        typical_move_min: float = None,
        typical_move_max: float = None,
        typical_days: int = None,
        metadata: Dict = None
    ) -> Dict[str, Any]:
        """
        Dispatch a pattern detection alert to all eligible users.

        Args:
            symbol: Stock symbol
            pattern_name: Name of the detected pattern
            direction: Expected direction ('bullish' or 'bearish')
            confidence: Confidence score
            price: Current price
            key_level: Key price level
            key_level_name: Name of key level
            typical_move_min: Min typical move %
            typical_move_max: Max typical move %
            typical_days: Typical completion days
            metadata: Additional details

        Returns:
            Dict with dispatch statistics
        """
        stats = {
            'total_users': 0,
            'sent': 0,
            'skipped_plan': 0,
            'skipped_quota': 0,
            'failed': 0,
            'errors': []
        }

        # Get free tier limit from config
        free_limit = getattr(config, 'FREE_ALERTS_PER_MONTH', 5)

        try:
            # Get pattern type info
            pattern_type = self.pattern_types.get(pattern_name)
            if not pattern_type:
                pattern_type = get_pattern_type_by_name(pattern_name)
                if pattern_type:
                    self.pattern_types[pattern_name] = pattern_type

            pattern_min_plan = pattern_type.get('min_plan_required', 'free') if pattern_type else 'free'
            pattern_type_id = pattern_type.get('id') if pattern_type else None

            # Get stock info
            stock = get_stock_by_symbol(symbol)
            stock_id = stock.get('id') if stock else None

            # Record pattern detection and create case
            case_id = None
            if stock_id and pattern_type_id:
                detection = record_pattern_detection(
                    stock_id=stock_id,
                    pattern_type_id=pattern_type_id,
                    expected_direction=direction,
                    confidence=confidence,
                    price_at_detection=price,
                    key_level_1=key_level,
                    key_level_1_name=key_level_name,
                    expected_movement_min=typical_move_min,
                    expected_movement_max=typical_move_max,
                    expected_timeframe_days=typical_days,
                    metadata=metadata
                )
                if detection:
                    case_id = detection.get('id')

            # Format message
            message = self.format_alert_message(
                symbol=symbol,
                pattern_name=pattern_name,
                direction=direction,
                confidence=confidence,
                price=price,
                key_level=key_level,
                key_level_name=key_level_name,
                typical_move_min=typical_move_min,
                typical_move_max=typical_move_max,
                typical_days=typical_days,
                case_id=case_id,
                metadata=metadata
            )

            # Get users to notify (only users watching this stock)
            if stock_id:
                watchers = get_stock_watchers(stock_id)
                stats['total_users'] = len(watchers)
                logger.info(f"Dispatching {pattern_name} detection for {symbol} to {len(watchers)} watchers")
            else:
                watchers = get_users_with_notifications_enabled()
                stats['total_users'] = len(watchers)
                logger.info(f"Dispatching {pattern_name} detection for {symbol} to {len(watchers)} users (fallback)")

            # Send to each watcher
            for user in watchers:
                try:
                    telegram_id = user.get('telegram_id')
                    if not telegram_id:
                        continue

                    user_id = user.get('user_id') or user.get('id')

                    # Check user's plan
                    user_plan = get_user_plan(user_id)

                    # Check if user can receive this pattern type
                    if not self.can_user_receive_pattern(user_plan, pattern_min_plan):
                        stats['skipped_plan'] += 1
                        continue

                    # Check free tier quota limit
                    if not can_user_receive_alert(user_id, free_limit):
                        stats['skipped_quota'] += 1
                        logger.debug(f"User {telegram_id} reached free tier limit")
                        continue

                    # Create alert record
                    alert = None
                    if stock_id and pattern_type_id:
                        alert = create_alert(
                            user_id=user_id,
                            stock_id=stock_id,
                            pattern_type_id=pattern_type_id,
                            pattern_detection_id=case_id,
                            message=message[:1000],
                            metadata={'direction': direction, 'confidence': confidence}
                        )

                    # Send message
                    sent_message = await self.bot.send_message(
                        chat_id=telegram_id,
                        text=message,
                        parse_mode='Markdown'
                    )

                    # Mark alert as sent
                    if alert:
                        mark_alert_sent(alert['id'], sent_message.message_id)

                    # Increment user's monthly alert count
                    increment_user_alert_count(user_id)

                    stats['sent'] += 1

                    # Rate limiting
                    await asyncio.sleep(MESSAGE_DELAY)

                except Forbidden:
                    logger.warning(f"User {telegram_id} blocked the bot")
                    stats['failed'] += 1
                except BadRequest as e:
                    logger.warning(f"Bad request for user {telegram_id}: {e}")
                    stats['failed'] += 1
                except TelegramError as e:
                    logger.error(f"Telegram error for user {telegram_id}: {e}")
                    stats['failed'] += 1
                    stats['errors'].append(str(e))
                except Exception as e:
                    logger.error(f"Unexpected error for user {telegram_id}: {e}")
                    stats['failed'] += 1

            # Log dispatch
            log_system_event(
                level='INFO',
                component='dispatcher',
                message=f"Pattern detected: {symbol} {pattern_name}",
                metadata={
                    'symbol': symbol,
                    'pattern': pattern_name,
                    'direction': direction,
                    **stats
                }
            )

            logger.info(f"Dispatch complete: {stats}")
            return stats

        except Exception as e:
            logger.error(f"Dispatch failed: {e}")
            log_system_event(
                level='ERROR',
                component='dispatcher',
                message=f"Alert dispatch failed: {e}",
                metadata={'symbol': symbol, 'pattern': pattern_name, 'error': str(e)}
            )
            raise

    async def dispatch_batch(
        self,
        alerts: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """
        Dispatch multiple alerts in batch.

        Args:
            alerts: List of alert dicts with keys:
                - symbol, pattern_name, direction, confidence, price
                - Optional: key_level, typical_move_min/max, typical_days

        Returns:
            Aggregated dispatch statistics
        """
        total_stats = {
            'alerts_processed': 0,
            'total_sent': 0,
            'total_failed': 0,
            'errors': []
        }

        for alert_data in alerts:
            try:
                stats = await self.dispatch_alert(**alert_data)
                total_stats['alerts_processed'] += 1
                total_stats['total_sent'] += stats.get('sent', 0)
                total_stats['total_failed'] += stats.get('failed', 0)
                total_stats['errors'].extend(stats.get('errors', []))
            except Exception as e:
                logger.error(f"Failed to dispatch alert: {e}")
                total_stats['errors'].append(str(e))

        return total_stats

    async def send_test_alert(self, telegram_id: int) -> bool:
        """
        Send a test alert to a specific user.

        Args:
            telegram_id: User's Telegram ID

        Returns:
            True if successful
        """
        try:
            message = self.format_alert_message(
                symbol="TEST",
                pattern_name="Double Bottom",
                direction="bullish",
                confidence=0.85,
                price=100.00,
                key_level=95.00,
                key_level_name="Neckline",
                typical_move_min=5,
                typical_move_max=15,
                typical_days=10,
                case_id="test12345678",
                metadata={'pattern_details': {'test': True}}
            )

            await self.bot.send_message(
                chat_id=telegram_id,
                text="*TEST ALERT*\n\nThis is a test to verify your notification setup.\n\n" + message,
                parse_mode='Markdown'
            )

            return True

        except Exception as e:
            logger.error(f"Failed to send test alert: {e}")
            return False
