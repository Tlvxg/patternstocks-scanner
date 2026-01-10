"""
Stock Pattern Alert Bot - Main Application

Uses python-telegram-bot 20.7 with ApplicationBuilder pattern.
Handles all bot initialization, command registration, and lifecycle.
"""

import logging
import os
from typing import Optional

from telegram import Update, BotCommand
from telegram.ext import (
    Application,
    ApplicationBuilder,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    filters,
    ContextTypes,
)

from .handlers.commands import (
    help_command,
    status_command,
    history_command,
    patterns_command,
    stop_command,
    resume_command,
)
from .handlers.onboarding import (
    get_onboarding_conversation_handler,
    collect_phone_command,
    receive_contact,
)
from .handlers.watchlist import (
    watchlist_command,
    watch_command,
    unwatch_command,
    clear_watchlist_command,
)
from .handlers.payments import (
    subscribe_command,
    upgrade_command,
    billing_command,
    cancel_command,
    handle_upgrade_callback,
    handle_cancel_callback,
)
from .handlers.admin import (
    admin_stats_command,
    admin_activate_command,
    admin_broadcast_command,
    admin_broadcast_confirm,
    admin_users_command,
)

logger = logging.getLogger(__name__)


# Bot commands for menu
BOT_COMMANDS = [
    BotCommand("start", "Start the bot and register"),
    BotCommand("watchlist", "View your stock watchlist"),
    BotCommand("watch", "Add stocks to watchlist (e.g., /watch AAPL NVDA)"),
    BotCommand("unwatch", "Remove stocks from watchlist"),
    BotCommand("subscribe", "Upgrade to Premium ($11.99/month)"),
    BotCommand("upgrade", "Upgrade to Premium"),
    BotCommand("status", "Check subscription and recent alerts"),
    BotCommand("billing", "Manage billing and subscription"),
    BotCommand("history", "View your alert history"),
    BotCommand("patterns", "List available pattern strategies"),
    BotCommand("stop", "Pause notifications"),
    BotCommand("resume", "Resume notifications"),
    BotCommand("help", "Get help and support"),
]


async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Log errors and notify admin."""
    logger.error(f"Exception while handling an update: {context.error}")

    # Try to notify admin
    admin_chat_id = os.getenv('ADMIN_CHAT_ID')
    if admin_chat_id:
        try:
            error_msg = f"Bot Error:\n{context.error}"
            await context.bot.send_message(
                chat_id=admin_chat_id,
                text=error_msg[:4000]  # Telegram message limit
            )
        except Exception as e:
            logger.error(f"Failed to notify admin: {e}")


async def post_init(application: Application) -> None:
    """Post-initialization hook to set bot commands."""
    await application.bot.set_my_commands(BOT_COMMANDS)
    logger.info("Bot commands registered")


def create_bot_application(token: Optional[str] = None) -> Application:
    """
    Create and configure the bot application.

    Args:
        token: Telegram bot token (uses env var if not provided)

    Returns:
        Configured Application instance
    """
    if token is None:
        token = os.getenv('TELEGRAM_BOT_TOKEN')

    if not token:
        raise ValueError("TELEGRAM_BOT_TOKEN not set")

    # Build application with connection pool settings for production
    application = (
        ApplicationBuilder()
        .token(token)
        .post_init(post_init)
        .concurrent_updates(True)  # Handle updates concurrently
        .connect_timeout(30.0)
        .read_timeout(30.0)
        .write_timeout(30.0)
        .pool_timeout(30.0)
        .build()
    )

    # Register onboarding conversation handler (handles /start with email collection)
    application.add_handler(get_onboarding_conversation_handler())

    # Register command handlers
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(CommandHandler("phone", collect_phone_command))

    # Contact handler for phone number collection
    application.add_handler(MessageHandler(filters.CONTACT, receive_contact))
    application.add_handler(CommandHandler("status", status_command))
    application.add_handler(CommandHandler("history", history_command))
    application.add_handler(CommandHandler("patterns", patterns_command))
    application.add_handler(CommandHandler("stop", stop_command))
    application.add_handler(CommandHandler("resume", resume_command))
    application.add_handler(CommandHandler("subscribe", subscribe_command))
    application.add_handler(CommandHandler("upgrade", upgrade_command))
    application.add_handler(CommandHandler("billing", billing_command))
    application.add_handler(CommandHandler("cancel", cancel_command))

    # Watchlist commands
    application.add_handler(CommandHandler("watchlist", watchlist_command))
    application.add_handler(CommandHandler("watch", watch_command))
    application.add_handler(CommandHandler("unwatch", unwatch_command))
    application.add_handler(CommandHandler("clearwatchlist", clear_watchlist_command))

    # Admin commands (protected in handlers)
    application.add_handler(CommandHandler("admin_stats", admin_stats_command))
    application.add_handler(CommandHandler("admin_activate", admin_activate_command))
    application.add_handler(CommandHandler("admin_broadcast", admin_broadcast_command))
    application.add_handler(CommandHandler("admin_broadcast_confirm", admin_broadcast_confirm))
    application.add_handler(CommandHandler("admin_users", admin_users_command))

    # Callback query handlers (for inline buttons)
    application.add_handler(
        CallbackQueryHandler(handle_upgrade_callback, pattern=r'^upgrade_')
    )
    application.add_handler(
        CallbackQueryHandler(handle_cancel_callback, pattern=r'^cancel_')
    )

    # Error handler
    application.add_error_handler(error_handler)

    logger.info("Bot application created with all handlers")
    return application


def run_bot(token: Optional[str] = None) -> None:
    """
    Run the bot in polling mode.

    This is the main entry point for development/testing.
    For production, use webhook mode instead.

    Args:
        token: Telegram bot token (uses env var if not provided)
    """
    application = create_bot_application(token)

    logger.info("Starting bot in polling mode...")
    application.run_polling(
        allowed_updates=Update.ALL_TYPES,
        drop_pending_updates=True,
    )


async def start_bot_async(application: Application) -> None:
    """
    Start bot for integration with external event loop.

    Use this when running alongside APScheduler or other async services.

    Args:
        application: Pre-configured Application instance
    """
    await application.initialize()
    await application.start()
    await application.updater.start_polling(
        allowed_updates=Update.ALL_TYPES,
        drop_pending_updates=True,
    )
    logger.info("Bot started in async mode")


async def stop_bot_async(application: Application) -> None:
    """
    Stop the bot gracefully.

    Args:
        application: Running Application instance
    """
    logger.info("Stopping bot...")
    await application.updater.stop()
    await application.stop()
    await application.shutdown()
    logger.info("Bot stopped")


if __name__ == '__main__':
    # Quick test
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    run_bot()
