"""
Watchlist Command Handlers

Allows users to manage their personal stock watchlist.
Only stocks in at least one user's watchlist get scanned (smart dedup).
"""

import logging
from telegram import Update
from telegram.ext import ContextTypes

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(__file__))))

from database.client import (
    get_user_by_telegram_id,
    get_user_watchlist,
    add_to_watchlist,
    add_multiple_to_watchlist,
    remove_from_watchlist,
    get_stock_symbols,
)

logger = logging.getLogger(__name__)

# Maximum stocks per user watchlist
MAX_WATCHLIST_SIZE = 50


async def watchlist_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Handle /watchlist command - Show user's current watchlist.

    Usage: /watchlist
    """
    user = update.effective_user

    try:
        # Get database user
        db_user = get_user_by_telegram_id(user.id)
        if not db_user:
            await update.message.reply_text(
                "⚠️ *Not Registered*\n\nPlease use /start first to register.",
                parse_mode='Markdown'
            )
            return

        user_uuid = db_user['id']

        # Get user's watchlist
        watchlist = get_user_watchlist(user_uuid)

        if not watchlist:
            await update.message.reply_text(
                "📋 *Your Watchlist*\n\n"
                "📭 _Your watchlist is empty._\n\n"
                "💡 *Add stocks using:*\n"
                "`/watch AAPL NVDA MSFT`\n\n"
                "✅ You'll only receive alerts for stocks in your watchlist.",
                parse_mode='Markdown'
            )
            return

        # Build watchlist message
        message = f"📋 *Your Watchlist* ({len(watchlist)}/{MAX_WATCHLIST_SIZE})\n\n"

        for i, stock in enumerate(watchlist, 1):
            symbol = stock.get('symbol', 'N/A')
            company = stock.get('company_name', '')
            sector = stock.get('sector', '')

            # Truncate company name if too long
            if company and len(company) > 25:
                company = company[:22] + "..."

            message += f"{i}. *{symbol}*"
            if company:
                message += f" - {company}"
            message += "\n"

        message += "\n📌 *Commands:*\n"
        message += "• `/watch AAPL` - Add stock\n"
        message += "• `/unwatch AAPL` - Remove stock\n"
        message += "• `/watch AAPL NVDA MSFT` - Add multiple\n"

        await update.message.reply_text(
            message,
            parse_mode='Markdown'
        )

    except Exception as e:
        logger.error(f"Error in watchlist_command: {e}", exc_info=True)
        await update.message.reply_text(
            "❌ *Error*\n\n"
            "Couldn't retrieve your watchlist.\n"
            "Please try again later.",
            parse_mode='Markdown'
        )


async def watch_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Handle /watch command - Add stock(s) to watchlist.

    Usage:
        /watch AAPL
        /watch AAPL NVDA MSFT
    """
    user = update.effective_user

    try:
        # Get database user
        db_user = get_user_by_telegram_id(user.id)
        if not db_user:
            await update.message.reply_text(
                "⚠️ *Not Registered*\n\nPlease use /start first to register.",
                parse_mode='Markdown'
            )
            return

        user_uuid = db_user['id']

        # Get symbols from command args
        if not context.args:
            await update.message.reply_text(
                "➕ *Add Stocks to Watchlist*\n\n"
                "📝 Usage: `/watch SYMBOL [SYMBOL2] [SYMBOL3]`\n\n"
                "💡 *Examples:*\n"
                "• `/watch AAPL` - Add Apple\n"
                "• `/watch AAPL NVDA MSFT` - Add multiple\n\n"
                "📊 Maximum: 50 stocks per watchlist",
                parse_mode='Markdown'
            )
            return

        symbols = [s.upper().strip() for s in context.args if s.strip()]

        if not symbols:
            await update.message.reply_text(
                "⚠️ Please provide at least one stock symbol.\n\n"
                "Example: `/watch AAPL`",
                parse_mode='Markdown'
            )
            return

        # Validate symbol format (1-5 letters only)
        import re
        invalid_symbols = [s for s in symbols if not re.match(r'^[A-Z]{1,5}$', s)]
        if invalid_symbols:
            await update.message.reply_text(
                f"❌ *Invalid Symbol Format*\n\n"
                f"Invalid: {', '.join(invalid_symbols)}\n\n"
                f"Stock symbols should be 1-5 letters (A-Z only)\n"
                f"Example: `/watch AAPL MSFT`",
                parse_mode='Markdown'
            )
            return

        # Check watchlist size limit
        current_watchlist = get_user_watchlist(user_uuid)
        if len(current_watchlist) + len(symbols) > MAX_WATCHLIST_SIZE:
            remaining = MAX_WATCHLIST_SIZE - len(current_watchlist)
            await update.message.reply_text(
                f"⚠️ *Watchlist Limit Reached!*\n\n"
                f"📊 Current: {len(current_watchlist)}/{MAX_WATCHLIST_SIZE}\n"
                f"➕ Can add: {remaining} more stocks\n\n"
                f"💡 Use `/unwatch SYMBOL` to remove stocks first.",
                parse_mode='Markdown'
            )
            return

        # Add symbols
        if len(symbols) == 1:
            result = add_to_watchlist(user_uuid, symbols[0])
            if result.get('success'):
                await update.message.reply_text(
                    f"✅ *Added {symbols[0]}*\n\n"
                    f"📈 You'll now receive alerts when patterns are detected on {symbols[0]}.",
                    parse_mode='Markdown'
                )
            else:
                error = result.get('error', result.get('message', 'Unknown error'))
                # Handle dict errors (extract message if it's a dict)
                if isinstance(error, dict):
                    error = error.get('message', str(error))
                # Convert to string and escape markdown special characters
                error_str = str(error).replace('_', '\\_').replace('*', '\\*').replace('[', '\\[').replace('`', '\\`')

                if 'not found' in error_str.lower():
                    await update.message.reply_text(
                        f"❌ *Stock Not Found*\n\n"
                        f"*{symbols[0]}* is not in our database.\n\n"
                        f"💡 We track major US stocks. Please check the symbol and try again.",
                        parse_mode='Markdown'
                    )
                else:
                    await update.message.reply_text(
                        f"❌ *Failed to Add Stock*\n\n"
                        f"Symbol: {symbols[0]}\n"
                        f"Error: {error_str}",
                        parse_mode='Markdown'
                    )
        else:
            # Multiple symbols
            result = add_multiple_to_watchlist(user_uuid, symbols)

            message = "📋 *Watchlist Updated*\n\n"

            if result['added']:
                message += f"✅ *Added ({len(result['added'])}):*\n"
                message += ", ".join(result['added']) + "\n\n"

            if result['failed']:
                message += f"❌ *Failed ({len(result['failed'])}):*\n"
                for fail in result['failed']:
                    error_msg = str(fail['error']).replace('_', '\\_').replace('*', '\\*').replace('[', '\\[').replace('`', '\\`')
                    message += f"• {fail['symbol']}: {error_msg}\n"

            await update.message.reply_text(message, parse_mode='Markdown')

        logger.info(f"User {user.id} added {len(symbols)} stocks to watchlist")

    except Exception as e:
        logger.error(f"Error in watch_command: {e}", exc_info=True)
        await update.message.reply_text(
            "❌ *Error*\n\n"
            "Couldn't update your watchlist.\n"
            "Please try again later.",
            parse_mode='Markdown'
        )


async def unwatch_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Handle /unwatch command - Remove stock(s) from watchlist.

    Usage:
        /unwatch AAPL
        /unwatch AAPL NVDA
    """
    user = update.effective_user

    try:
        # Get database user
        db_user = get_user_by_telegram_id(user.id)
        if not db_user:
            await update.message.reply_text(
                "⚠️ *Not Registered*\n\nPlease use /start first to register.",
                parse_mode='Markdown'
            )
            return

        user_uuid = db_user['id']

        # Get symbols from command args
        if not context.args:
            await update.message.reply_text(
                "➖ *Remove Stocks from Watchlist*\n\n"
                "📝 Usage: `/unwatch SYMBOL [SYMBOL2]`\n\n"
                "💡 *Example:* `/unwatch AAPL`\n\n"
                "📋 Use `/watchlist` to see your current stocks.",
                parse_mode='Markdown'
            )
            return

        symbols = [s.upper().strip() for s in context.args if s.strip()]

        if not symbols:
            await update.message.reply_text(
                "⚠️ Please provide at least one stock symbol.\n\n"
                "Example: `/unwatch AAPL`",
                parse_mode='Markdown'
            )
            return

        # Remove symbols
        removed = []
        failed = []

        for symbol in symbols:
            result = remove_from_watchlist(user_uuid, symbol)
            if result.get('success') and result.get('removed'):
                removed.append(symbol)
            else:
                failed.append(symbol)

        # Build response
        if removed and not failed:
            if len(removed) == 1:
                await update.message.reply_text(
                    f"✅ *Removed {removed[0]}*\n\n"
                    f"📭 You'll no longer receive alerts for {removed[0]}.",
                    parse_mode='Markdown'
                )
            else:
                await update.message.reply_text(
                    f"✅ *Removed {len(removed)} stocks*\n\n"
                    f"{', '.join(removed)}",
                    parse_mode='Markdown'
                )
        elif failed and not removed:
            await update.message.reply_text(
                f"❌ *Not in Watchlist*\n\n"
                f"Couldn't remove: {', '.join(failed)}\n\n"
                f"💡 Use `/watchlist` to see your current stocks.",
                parse_mode='Markdown'
            )
        else:
            message = "📋 *Watchlist Updated*\n\n"
            if removed:
                message += f"✅ Removed: {', '.join(removed)}\n"
            if failed:
                message += f"❌ Not found: {', '.join(failed)}\n"
            await update.message.reply_text(message, parse_mode='Markdown')

        logger.info(f"User {user.id} removed {len(removed)} stocks from watchlist")

    except Exception as e:
        logger.error(f"Error in unwatch_command: {e}", exc_info=True)
        await update.message.reply_text(
            "❌ *Error*\n\n"
            "Couldn't update your watchlist.\n"
            "Please try again later.",
            parse_mode='Markdown'
        )


async def clear_watchlist_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Handle /clearwatchlist command - Remove all stocks from watchlist.

    Usage: /clearwatchlist
    """
    user = update.effective_user

    try:
        # Get database user
        db_user = get_user_by_telegram_id(user.id)
        if not db_user:
            await update.message.reply_text(
                "⚠️ *Not Registered*\n\nPlease use /start first to register.",
                parse_mode='Markdown'
            )
            return

        user_uuid = db_user['id']

        # Get current watchlist
        watchlist = get_user_watchlist(user_uuid)

        if not watchlist:
            await update.message.reply_text(
                "📭 *Watchlist Already Empty*\n\n"
                "Your watchlist has no stocks.\n\n"
                "💡 Use `/watch SYMBOL` to add stocks.",
                parse_mode='Markdown'
            )
            return

        # Remove all stocks
        removed_count = 0
        for stock in watchlist:
            result = remove_from_watchlist(user_uuid, stock['symbol'])
            if result.get('success'):
                removed_count += 1

        await update.message.reply_text(
            f"🗑️ *Watchlist Cleared*\n\n"
            f"✅ Removed {removed_count} stocks.\n\n"
            f"💡 Use `/watch SYMBOL` to add stocks again.",
            parse_mode='Markdown'
        )

        logger.info(f"User {user.id} cleared watchlist ({removed_count} stocks)")

    except Exception as e:
        logger.error(f"Error in clear_watchlist_command: {e}", exc_info=True)
        await update.message.reply_text(
            "❌ *Error*\n\n"
            "Couldn't clear your watchlist.\n"
            "Please try again later.",
            parse_mode='Markdown'
        )
