"""
Payment Handlers for Telegram Bot

Handles subscription payments via Polar.sh checkout.
"""

import logging
import os
from typing import Optional
from urllib.parse import urlencode

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes

import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(__file__))))

from database.client import (
    get_or_create_user,
    get_user_by_telegram_id,
    get_active_subscription,
    get_user_plan,
)

logger = logging.getLogger(__name__)

# Polar checkout URL
POLAR_CHECKOUT_URL = os.getenv('POLAR_CHECKOUT_LINK', 'https://polar.sh/checkout/polar_c_Z8C2qThSnHqtT1CXClLGrbSwigLkvwqi3AJ0h3QnSZc')

# USD Pricing
PRICING = {
    'monthly': {
        'price': 11.99,
        'display': '$11.99/month',
        'period': 'monthly',
    },
    'yearly': {
        'price': 99,
        'display': '$99/year',
        'savings': '$44.88',
        'period': 'yearly',
    }
}


def get_checkout_url(user_id: str, telegram_id: int, username: str = '') -> str:
    """Generate Polar checkout URL with user metadata."""
    params = {
        'metadata_user_id': user_id,
        'metadata_telegram_id': str(telegram_id),
        'metadata_telegram_username': username or '',
    }
    return f"{POLAR_CHECKOUT_URL}?{urlencode(params)}"


async def subscribe_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /subscribe command - Show subscription options with Polar checkout."""
    user = update.effective_user

    try:
        # Check if user exists
        db_user = get_user_by_telegram_id(user.id)
        if not db_user:
            await update.message.reply_text(
                "⚠️ *Not Registered*\n\n"
                "Please use /start first to create your account.",
                parse_mode='Markdown'
            )
            return

        # Check current subscription
        active_sub = get_active_subscription(db_user['id'])
        plan = get_user_plan(db_user['id'])

        if plan == 'premium' and active_sub:
            expires = active_sub.get('expires_at', '')[:10] if active_sub.get('expires_at') else 'N/A'

            await update.message.reply_text(
                f"⭐ *You're Already Premium!*\n\n"
                f"━━━━━━━━━━━━━━━━━━━━━━\n"
                f"📋 *Plan:* PREMIUM\n"
                f"✅ *Status:* Active\n"
                f"📅 *Renews:* {expires}\n"
                f"━━━━━━━━━━━━━━━━━━━━━━\n\n"
                f"*Your Features:*\n"
                f"✓ Unlimited alerts per day\n"
                f"✓ 25 stocks in watchlist\n"
                f"✓ All 14 pattern types\n"
                f"✓ Real-time notifications\n\n"
                f"━━━━━━━━━━━━━━━━━━━━━━\n"
                f"/status - View subscription details",
                parse_mode='Markdown'
            )
            return

        # Generate checkout URL
        checkout_url = get_checkout_url(
            user_id=db_user['id'],
            telegram_id=user.id,
            username=user.username or ''
        )

        message = """
⭐ *Upgrade to Premium*

━━━━━━━━━━━━━━━━━━━━━━

*Premium Features:*
✓ Unlimited alerts (vs 5/day)
✓ 25 stocks in watchlist (vs 3)
✓ All 14 pattern types
✓ Real-time Telegram alerts
✓ Multiple timeframes (1D, 4H, 1H)
✓ Volume pattern detection
✓ Priority support

━━━━━━━━━━━━━━━━━━━━━━

*Pricing:*
📅 *Monthly:* $11.99/month
📆 *Yearly:* $99/year (Save $44!)

━━━━━━━━━━━━━━━━━━━━━━

Click below to subscribe:
"""

        keyboard = [
            [InlineKeyboardButton("⭐ Subscribe - $11.99/mo", url=checkout_url)],
            [InlineKeyboardButton("💰 Yearly - $99/yr (Save $44!)", url=checkout_url)],
            [InlineKeyboardButton("❓ Learn More", callback_data="upgrade_info")],
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)

        await update.message.reply_text(
            message,
            parse_mode='Markdown',
            reply_markup=reply_markup
        )

    except Exception as e:
        logger.error(f"Error in subscribe_command: {e}", exc_info=True)
        await update.message.reply_text(
            "❌ *Error*\n\n"
            "Couldn't load subscription options.\n"
            "Please try again later.",
            parse_mode='Markdown'
        )


async def upgrade_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /upgrade command - Alias for /subscribe."""
    await subscribe_command(update, context)


async def handle_upgrade_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle upgrade-related callback queries."""
    query = update.callback_query
    await query.answer()

    user = update.effective_user
    action = query.data

    if action == "upgrade_info":
        await query.message.reply_text(
            """ℹ️ *Premium Plan Details*

━━━━━━━━━━━━━━━━━━━━━━

📊 *Pattern Detection*
• 14 technical patterns (Bull Flag, Cup & Handle, Head & Shoulders, etc.)
• All candlestick patterns (Doji, Hammer, Engulfing)
• Volume spike detection

🔔 *Alerts*
• Unlimited alerts per day (Free: 5/day)
• Real-time Telegram notifications
• Multiple timeframes (1D, 4H, 1H)

📈 *Watchlist*
• 25 stocks (Free: 3 stocks)
• Monitor NYSE & NASDAQ stocks

⚡ *Support*
• Priority customer support
• Early access to new features

━━━━━━━━━━━━━━━━━━━━━━

*Pricing:*
• Monthly: $11.99/month
• Yearly: $99/year (2 months FREE!)

/subscribe to upgrade""",
            parse_mode='Markdown'
        )
        return

    # For other upgrade callbacks, show checkout
    try:
        db_user = get_user_by_telegram_id(user.id)
        if db_user:
            checkout_url = get_checkout_url(
                user_id=db_user['id'],
                telegram_id=user.id,
                username=user.username or ''
            )

            await query.message.reply_text(
                f"✅ *Ready to Subscribe!*\n\n"
                f"Click below to complete payment:\n\n"
                f"🔗 {checkout_url}",
                parse_mode='Markdown'
            )
    except Exception as e:
        logger.error(f"Error in upgrade callback: {e}", exc_info=True)
        await query.message.reply_text(
            "❌ Error. Please try /subscribe again.",
            parse_mode='Markdown'
        )


async def billing_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /billing command - Show billing information."""
    user = update.effective_user

    try:
        db_user = get_user_by_telegram_id(user.id)
        if not db_user:
            await update.message.reply_text(
                "⚠️ *Not Registered*\n\n"
                "Please use /start first.",
                parse_mode='Markdown'
            )
            return

        plan = get_user_plan(db_user['id'])
        subscription = get_active_subscription(db_user['id'])

        if plan == 'free' or not subscription:
            await update.message.reply_text(
                "💳 *Billing Portal*\n\n"
                "You need a Premium subscription to access billing.\n\n"
                "/subscribe - Upgrade to Premium",
                parse_mode='Markdown'
            )
            return

        expires = subscription.get('expires_at', '')[:10] if subscription.get('expires_at') else 'N/A'

        await update.message.reply_text(
            f"💳 *Billing Information*\n\n"
            f"━━━━━━━━━━━━━━━━━━━━━━\n"
            f"📋 *Plan:* PREMIUM\n"
            f"✅ *Status:* Active\n"
            f"📅 *Renews:* {expires}\n"
            f"━━━━━━━━━━━━━━━━━━━━━━\n\n"
            f"*Manage Subscription:*\n"
            f"To update payment method or cancel,\n"
            f"contact @PatternStocksSupport\n\n"
            f"━━━━━━━━━━━━━━━━━━━━━━\n"
            f"/status - View subscription details",
            parse_mode='Markdown'
        )

    except Exception as e:
        logger.error(f"Error in billing_command: {e}", exc_info=True)
        await update.message.reply_text(
            "❌ *Error*\n\nCouldn't load billing information.",
            parse_mode='Markdown'
        )


async def cancel_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /cancel command - Cancel subscription confirmation."""
    user = update.effective_user

    try:
        db_user = get_user_by_telegram_id(user.id)
        if not db_user:
            await update.message.reply_text(
                "⚠️ Please use /start first to register.",
                parse_mode='Markdown'
            )
            return

        plan = get_user_plan(db_user['id'])
        subscription = get_active_subscription(db_user['id'])

        if plan == 'free' or not subscription:
            await update.message.reply_text(
                "You don't have a Premium subscription to cancel.\n\n"
                "Your current plan: *FREE*",
                parse_mode='Markdown'
            )
            return

        expires = subscription.get('expires_at', '')[:10] if subscription.get('expires_at') else 'your billing period ends'

        keyboard = [
            [
                InlineKeyboardButton("❌ Yes, Cancel", callback_data="cancel_confirm"),
                InlineKeyboardButton("✅ Keep Premium", callback_data="cancel_abort"),
            ]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)

        await update.message.reply_text(
            f"⚠️ *Cancel Subscription?*\n\n"
            f"Are you sure you want to cancel *PREMIUM*?\n\n"
            f"*You'll lose:*\n"
            f"• Unlimited alerts → 5/day\n"
            f"• 25 stock watchlist → 3\n"
            f"• All 14 patterns → Basic only\n"
            f"• Real-time alerts\n"
            f"• Multiple timeframes\n\n"
            f"Access continues until: *{expires}*",
            parse_mode='Markdown',
            reply_markup=reply_markup
        )

    except Exception as e:
        logger.error(f"Error in cancel_command: {e}", exc_info=True)
        await update.message.reply_text(
            "❌ *Error*\n\nCouldn't process your request.",
            parse_mode='Markdown'
        )


async def handle_cancel_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle cancel subscription callbacks."""
    query = update.callback_query
    await query.answer()

    action = query.data

    if action == "cancel_abort":
        await query.edit_message_text(
            "✅ *Great!*\n\nYour Premium subscription remains active.",
            parse_mode='Markdown'
        )
        return

    if action == "cancel_confirm":
        await query.edit_message_text(
            "📧 *Cancellation Request*\n\n"
            "To cancel your subscription, please contact:\n"
            "@PatternStocksSupport\n\n"
            "Your access continues until the end of your billing period.",
            parse_mode='Markdown'
        )
