"""
Bot Command Handlers

Handles user commands for the stock pattern alert bot.
"""

import logging
from datetime import datetime
from typing import Optional

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(__file__))))

from database.client import (
    get_or_create_user,
    get_user_by_telegram_id,
    get_active_subscription,
    get_user_plan,
    has_active_subscription,
    get_user_alerts,
    get_pattern_types,
    update_user_notifications,
)

logger = logging.getLogger(__name__)


# Polar checkout URL
POLAR_CHECKOUT_URL = os.getenv('POLAR_CHECKOUT_LINK', 'https://polar.sh/checkout/polar_c_Z8C2qThSnHqtT1CXClLGrbSwigLkvwqi3AJ0h3QnSZc')


def get_checkout_url(user_id: str, telegram_id: int, username: str = '') -> str:
    """Generate Polar checkout URL with user metadata."""
    from urllib.parse import urlencode
    params = {
        'metadata_user_id': user_id,
        'metadata_telegram_id': str(telegram_id),
        'metadata_telegram_username': username or '',
    }
    return f"{POLAR_CHECKOUT_URL}?{urlencode(params)}"


async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /start command - Register user and welcome."""
    user = update.effective_user

    try:
        # Register or get existing user
        db_user = get_or_create_user(
            telegram_id=user.id,
            username=user.username,
            first_name=user.first_name,
            last_name=user.last_name
        )

        if db_user:
            logger.info(f"User registered/retrieved: {user.id} (@{user.username})")

            # Check if returning user
            subscription = get_active_subscription(db_user['id'])

            if subscription:
                # Returning user
                plan = subscription.get('plan_type', 'free')
                plan_emoji = '⭐' if plan == 'premium' else '🆓'

                message = f"""
👋 *Welcome back, {user.first_name}!*

━━━━━━━━━━━━━━━━━━━━━━
{plan_emoji} *Plan:* {plan.upper()}
✅ *Status:* Active
━━━━━━━━━━━━━━━━━━━━━━

*Quick Actions:*
/watchlist - Your stocks
/alerts - Recent alerts
/status - Subscription details
/help - All commands
"""
                keyboard = InlineKeyboardMarkup([
                    [
                        InlineKeyboardButton("📊 Watchlist", callback_data="show_watchlist"),
                        InlineKeyboardButton("🔔 Alerts", callback_data="show_alerts"),
                    ],
                    [
                        InlineKeyboardButton("❓ Help", callback_data="show_help"),
                    ],
                ])
            else:
                # New user
                message = f"""
🎉 *Welcome to PattrenStocks!*

Hi {user.first_name}! I detect stock chart patterns and send you real-time alerts.

━━━━━━━━━━━━━━━━━━━━━━
✅ Account Created
✅ 7-Day Premium Trial Activated
━━━━━━━━━━━━━━━━━━━━━━

*Your Trial Includes:*
• Unlimited alerts (normally 5/day)
• 25 stocks in watchlist (normally 3)
• All 14 pattern types
• Real-time Telegram notifications

*Get Started:*
1️⃣ Add stocks: `/watch AAPL TSLA`
2️⃣ View watchlist: /watchlist
3️⃣ Wait for alerts!

*Popular Commands:*
/help - All commands
/patterns - See pattern types
/subscribe - Keep premium after trial

━━━━━━━━━━━━━━━━━━━━━━
💡 *Tip:* Add your favorite stocks now!
"""
                keyboard = InlineKeyboardMarkup([
                    [
                        InlineKeyboardButton("📊 View Patterns", callback_data="show_patterns"),
                        InlineKeyboardButton("❓ Help", callback_data="show_help"),
                    ],
                ])

            await update.message.reply_text(
                message,
                parse_mode='Markdown',
                reply_markup=keyboard
            )
        else:
            logger.error(f"Failed to register user: {user.id}")
            await update.message.reply_text(
                "❌ *Registration Failed*\n\n"
                "There was an error creating your account.\n"
                "Please try again in a few moments.",
                parse_mode='Markdown'
            )

    except Exception as e:
        logger.error(f"Error in start_command: {e}", exc_info=True)
        await update.message.reply_text(
            "❌ *Error*\n\n"
            "Something went wrong. Please try again later.",
            parse_mode='Markdown'
        )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /help command - Show help text."""
    message = """
📚 *PattrenStocks Bot - Commands*

━━━━━━ *GETTING STARTED* ━━━━━━
/start - Create account & setup
/help - This help menu
/status - Subscription & recent alerts

━━━━━━ *WATCHLIST* ━━━━━━
/watchlist - View your stocks
/watch <SYMBOL> - Add stock
/unwatch <SYMBOL> - Remove stock

*Examples:*
`/watch AAPL` - Add Apple
`/watch NVDA` - Add Nvidia

━━━━━━ *ALERTS & PATTERNS* ━━━━━━
/alerts - View recent alerts
/history - 30-day alert history
/patterns - See all pattern types

━━━━━━ *SETTINGS* ━━━━━━
/settings - View settings
/stop - Pause notifications
/resume - Resume notifications

━━━━━━ *SUBSCRIPTION* ━━━━━━
/status - Current plan & features
/subscribe - Upgrade to Premium

━━━━━━ *PRICING* ━━━━━━
🆓 *FREE:* 5 alerts/day, 3 stocks
⭐ *PREMIUM:* $11.99/mo or $99/yr
   Unlimited alerts, 25 stocks, all patterns

━━━━━━━━━━━━━━━━━━━━━━
💬 *Support:* @PatternStocksSupport
"""
    await update.message.reply_text(message, parse_mode='Markdown')


async def status_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /status command - Show subscription status and recent alerts."""
    user = update.effective_user

    try:
        db_user = get_user_by_telegram_id(user.id)
        if not db_user:
            await update.message.reply_text(
                "⚠️ *Not Registered*\n\nPlease use /start first.",
                parse_mode='Markdown'
            )
            return

        user_uuid = db_user['id']
        plan = get_user_plan(user_uuid)
        subscription = get_active_subscription(user_uuid)

        # Plan info
        plan_emoji = '⭐' if plan == 'premium' else '🆓'
        alert_limit = 'Unlimited' if plan == 'premium' else '5/day'
        watchlist_limit = 25 if plan == 'premium' else 3

        # Features
        if plan == 'premium':
            features = [
                'Unlimited alerts per day',
                '25 stocks in watchlist',
                'All 14 pattern types',
                'Real-time notifications',
                'Priority support',
            ]
        else:
            features = [
                '5 alerts per day',
                '3 stocks in watchlist',
                'Basic patterns only',
                'Daily summary alerts',
            ]

        # Expiry
        expiry_text = ''
        if subscription and subscription.get('expires_at'):
            expires_at = subscription['expires_at']
            if isinstance(expires_at, str):
                expires_at = datetime.fromisoformat(expires_at.replace('Z', '+00:00'))
            expiry_text = f"\n📅 *Renews:* {expires_at.strftime('%b %d, %Y')}"

        # Build message
        message = f"""
{plan_emoji} *Your Subscription*

━━━━━━━━━━━━━━━━━━━━━━
📋 *Plan:* {plan.upper()}
✅ *Status:* Active{expiry_text}
━━━━━━━━━━━━━━━━━━━━━━

*Your Limits:*
🔔 Alerts: {alert_limit}
📊 Watchlist: {watchlist_limit} stocks

*Your Features:*
{chr(10).join([f"✓ {f}" for f in features])}
"""

        # Get recent alerts
        recent_alerts = get_user_alerts(user_uuid, days=7, limit=5)

        if recent_alerts:
            message += "\n\n📊 *Recent Alerts (7 Days):*\n"
            for alert in recent_alerts:
                symbol = alert.get('stocks', {}).get('symbol', 'N/A') if alert.get('stocks') else 'N/A'
                pattern = alert.get('pattern_types', {}).get('name', 'N/A') if alert.get('pattern_types') else 'N/A'
                created = alert.get('created_at', '')[:10]
                message += f"• {symbol}: {pattern} ({created})\n"
        else:
            message += "\n\n📭 _No alerts in the last 7 days._"

        # CTA
        if plan == 'free':
            message += "\n\n━━━━━━━━━━━━━━━━━━━━━━\n💡 *Want more?* /subscribe to Premium!"

        await update.message.reply_text(message, parse_mode='Markdown')

    except Exception as e:
        logger.error(f"Error in status_command: {e}", exc_info=True)
        await update.message.reply_text(
            "❌ *Error*\n\nCouldn't retrieve your status. Please try again.",
            parse_mode='Markdown'
        )


async def history_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /history command - Show alert history."""
    user = update.effective_user

    try:
        db_user = get_user_by_telegram_id(user.id)
        if not db_user:
            await update.message.reply_text(
                "⚠️ *Not Registered*\n\nPlease use /start first.",
                parse_mode='Markdown'
            )
            return

        user_uuid = db_user['id']
        alerts = get_user_alerts(user_uuid, days=30, limit=50)

        if not alerts:
            await update.message.reply_text(
                "📊 *Alert History*\n\n"
                "📭 No alerts in the last 30 days.\n\n"
                "_Use /watch to add stocks to your watchlist!_",
                parse_mode='Markdown'
            )
            return

        message = f"📊 *Alert History (Last 30 Days)*\n\n📈 Total: {len(alerts)} alerts\n\n"

        for alert in alerts[:20]:
            symbol = alert.get('stocks', {}).get('symbol', 'N/A') if alert.get('stocks') else 'N/A'
            pattern = alert.get('pattern_types', {}).get('name', 'N/A') if alert.get('pattern_types') else 'N/A'
            created = alert.get('created_at', '')[:10]
            is_sent = '✅' if alert.get('is_sent') else '⏳'
            message += f"{is_sent} {created} | {symbol} | {pattern}\n"

        if len(alerts) > 20:
            message += f"\n_...and {len(alerts) - 20} more alerts_"

        message += "\n\n_✅ = Sent | ⏳ = Pending_"

        await update.message.reply_text(message, parse_mode='Markdown')

    except Exception as e:
        logger.error(f"Error in history_command: {e}", exc_info=True)
        await update.message.reply_text(
            "❌ *Error*\n\nCouldn't retrieve your alert history.",
            parse_mode='Markdown'
        )


async def patterns_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /patterns command - List available pattern strategies."""
    user = update.effective_user

    try:
        db_user = get_user_by_telegram_id(user.id)
        user_uuid = db_user['id'] if db_user else None
        plan = get_user_plan(user_uuid) if user_uuid else 'free'

        message = """
📊 *Available Patterns*

━━━━━━ *TECHNICAL PATTERNS* ━━━━━━
*All plans:*
🟢 Bull Flag
🔴 Bear Flag
☕ Cup & Handle

*Premium only:*
⭐ Head & Shoulders
⭐ Inverse Head & Shoulders
⭐ Double Top
⭐ Double Bottom
⭐ Ascending Triangle
⭐ Descending Triangle
⭐ Symmetrical Triangle

━━━━━━ *CANDLESTICK PATTERNS* ━━━━━━
*All plans:*
🟢 Doji
🟢 Hammer
🟢 Inverted Hammer

*Premium only:*
⭐ Engulfing (Bullish/Bearish)
⭐ Morning Star
⭐ Evening Star

━━━━━━ *VOLUME PATTERNS* ━━━━━━
*Premium only:*
⭐ Volume Spike
⭐ Volume Breakout

━━━━━━━━━━━━━━━━━━━━━━

*Legend:*
🟢 Free | ⭐ Premium

"""
        if plan == 'free':
            message += "/subscribe for all patterns"

        await update.message.reply_text(message, parse_mode='Markdown')

    except Exception as e:
        logger.error(f"Error in patterns_command: {e}", exc_info=True)
        await update.message.reply_text(
            "❌ *Error*\n\nCouldn't retrieve patterns.",
            parse_mode='Markdown'
        )


async def stop_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /stop command - Pause notifications."""
    user = update.effective_user

    try:
        success = update_user_notifications(user.id, enabled=False)

        if success:
            await update.message.reply_text(
                "⏸️ *Notifications Paused*\n\n"
                "You won't receive pattern alerts until you use /resume.\n\n"
                "✅ Your subscription remains active.",
                parse_mode='Markdown'
            )
        else:
            await update.message.reply_text(
                "⚠️ Please use /start first to register.",
                parse_mode='Markdown'
            )

    except Exception as e:
        logger.error(f"Error in stop_command: {e}", exc_info=True)
        await update.message.reply_text(
            "❌ *Error*\n\nCouldn't pause notifications.",
            parse_mode='Markdown'
        )


async def resume_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /resume command - Resume notifications."""
    user = update.effective_user

    try:
        success = update_user_notifications(user.id, enabled=True)

        if success:
            await update.message.reply_text(
                "▶️ *Notifications Resumed!*\n\n"
                "✅ You will now receive pattern alerts during market hours.",
                parse_mode='Markdown'
            )
        else:
            await update.message.reply_text(
                "⚠️ Please use /start first to register.",
                parse_mode='Markdown'
            )

    except Exception as e:
        logger.error(f"Error in resume_command: {e}", exc_info=True)
        await update.message.reply_text(
            "❌ *Error*\n\nCouldn't resume notifications.",
            parse_mode='Markdown'
        )


async def handle_callback_query(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle inline button callbacks."""
    query = update.callback_query
    await query.answer()

    action = query.data

    if action == "show_watchlist":
        from bot.handlers.watchlist import watchlist_command
        # Create a fake update object to call watchlist
        await query.message.reply_text("Use /watchlist to see your stocks.")

    elif action == "show_alerts":
        await query.message.reply_text("Use /alerts to see recent alerts.")

    elif action == "show_help":
        await help_command(update, context)

    elif action == "show_patterns":
        await patterns_command(update, context)
