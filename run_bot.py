#!/usr/bin/env python3
"""
Stock Pattern Alert Bot - Main Entry Point

Runs the Telegram bot with integrated pattern scanning and scheduling.

Usage:
    python run_bot.py [--test] [--no-scheduler]

Options:
    --test          Run in test mode (no actual scanning)
    --no-scheduler  Run bot without scheduled scans
"""

import asyncio
import logging
import os
import sys
import signal
from datetime import datetime
from typing import List, Dict, Any

from dotenv import load_dotenv

# Load environment variables (searches parent directories automatically)
load_dotenv()

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler('bot.log')
    ]
)
logger = logging.getLogger(__name__)

# Import bot and scanner components
from bot.app import create_bot_application, start_bot_async, stop_bot_async
from bot.services.alert_dispatcher import AlertDispatcher
from bot.handlers.admin import send_daily_summary
from scheduler.jobs import create_scheduler, start_scheduler, set_bot_instance
from alerts.scanner import AlertScanner
from framework.market_calendar import get_market_calendar
from database.client import (
    health_check,
    get_stock_symbols,
    get_watchlist_symbols_for_scanning,
    log_system_event,
)

# Global state
bot_application = None
scheduler = None
alert_dispatcher = None
alert_scanner = None


async def run_pattern_scan(symbols: List[str]) -> List[Dict[str, Any]]:
    """
    Run pattern scan and dispatch alerts.

    This is called by the scheduler at each scan time.

    Args:
        symbols: List of stock symbols to scan

    Returns:
        List of generated alerts
    """
    global alert_scanner, alert_dispatcher

    if not alert_scanner or not alert_dispatcher:
        logger.error("Scanner or dispatcher not initialized")
        return []

    try:
        logger.info(f"Starting pattern scan for {len(symbols)} symbols...")

        # Run the scanner
        alerts_data = alert_scanner.scan_symbols(symbols)

        if not alerts_data:
            logger.info("No patterns detected in this scan")
            return []

        logger.info(f"Detected {len(alerts_data)} patterns, dispatching alerts...")

        # Dispatch each alert
        all_alerts = []
        for alert in alerts_data:
            try:
                # Convert scanner output to dispatcher format
                dispatch_data = {
                    'symbol': alert.get('symbol'),
                    'pattern_name': alert.get('strategy'),
                    'signal': alert.get('signal', 'BUY'),
                    'confidence': alert.get('confidence', 0.8),
                    'price': alert.get('price'),
                    'entry_price': alert.get('entry_price'),
                    'stop_loss': alert.get('stop_loss'),
                    'target_price': alert.get('target_price'),
                    'var_95': alert.get('var_95'),
                    'robustness': alert.get('robustness'),
                    'metadata': alert.get('metadata', {})
                }

                stats = await alert_dispatcher.dispatch_alert(**dispatch_data)
                alert['dispatch_stats'] = stats
                all_alerts.append(alert)

            except Exception as e:
                logger.error(f"Failed to dispatch alert for {alert.get('symbol')}: {e}")

        log_system_event(
            level='INFO',
            component='scanner',
            message=f"Scan complete: {len(all_alerts)} alerts dispatched",
            metadata={
                'symbols_scanned': len(symbols),
                'patterns_found': len(alerts_data),
                'alerts_dispatched': len(all_alerts)
            }
        )

        return all_alerts

    except Exception as e:
        logger.error(f"Pattern scan failed: {e}")
        log_system_event(
            level='ERROR',
            component='scanner',
            message=f"Scan failed: {e}"
        )
        return []


async def startup_checks() -> bool:
    """Run startup checks."""
    logger.info("Running startup checks...")

    # Check database connection
    if not health_check():
        logger.error("Database health check failed")
        return False
    logger.info("Database: OK")

    # Check for required env vars
    required_vars = ['TELEGRAM_BOT_TOKEN', 'SUPABASE_URL', 'SUPABASE_SERVICE_ROLE_KEY']
    missing = [v for v in required_vars if not os.getenv(v)]
    if missing:
        logger.error(f"Missing required environment variables: {missing}")
        return False
    logger.info("Environment: OK")

    # Check market calendar
    cal = get_market_calendar()
    status = cal.get_market_status()
    logger.info(f"Market Status: {'OPEN' if status['is_market_open'] else 'CLOSED'}")

    return True


async def main(test_mode: bool = False, enable_scheduler: bool = True):
    """
    Main entry point.

    Args:
        test_mode: If True, run in test mode without actual scanning
        enable_scheduler: If False, disable scheduled scans
    """
    global bot_application, scheduler, alert_dispatcher, alert_scanner

    logger.info("=" * 50)
    logger.info("Stock Pattern Alert Bot Starting")
    logger.info(f"Time: {datetime.utcnow().isoformat()} UTC")
    logger.info(f"Test Mode: {test_mode}")
    logger.info(f"Scheduler: {'Enabled' if enable_scheduler else 'Disabled'}")
    logger.info("=" * 50)

    # Run startup checks
    if not await startup_checks():
        logger.error("Startup checks failed, exiting")
        sys.exit(1)

    try:
        # Create bot application
        logger.info("Creating bot application...")
        bot_application = create_bot_application()

        # Create alert scanner
        logger.info("Creating alert scanner...")
        alert_scanner = AlertScanner()

        # Create alert dispatcher (needs bot instance)
        logger.info("Creating alert dispatcher...")
        # We need to initialize the bot first to get the bot instance
        await bot_application.initialize()
        alert_dispatcher = AlertDispatcher(bot_application.bot)

        # Set bot instance for scheduler (enables renewal reminders, daily summaries)
        set_bot_instance(bot_application.bot)
        logger.info("Bot instance set for scheduler messaging")

        # Create scheduler
        if enable_scheduler:
            logger.info("Creating scheduler...")

            # Wrapper to make scan_callback async-compatible
            async def scan_callback(symbols):
                return await run_pattern_scan(symbols)

            scheduler = create_scheduler(scan_callback)

        # Start the bot
        logger.info("Starting bot...")
        await bot_application.start()
        await bot_application.updater.start_polling(drop_pending_updates=True)

        # Start scheduler
        if enable_scheduler and scheduler:
            scheduler.start()
            logger.info("Scheduler started")

            # Log next scan times
            for job in scheduler.get_jobs_status():
                if job['next_run']:
                    logger.info(f"  Next {job['name']}: {job['next_run']}")

        # Log startup
        log_system_event(
            level='INFO',
            component='bot',
            message='Bot started successfully',
            metadata={
                'test_mode': test_mode,
                'scheduler_enabled': enable_scheduler
            }
        )

        # Send startup notification to admin
        admin_chat_id = os.getenv('ADMIN_CHAT_ID')
        if admin_chat_id:
            try:
                cal = get_market_calendar()
                should_scan, reason = cal.should_scan()
                await bot_application.bot.send_message(
                    chat_id=admin_chat_id,
                    text=f"Bot Started\n\n"
                         f"Time: {datetime.utcnow().strftime('%Y-%m-%d %H:%M')} UTC\n"
                         f"Scheduler: {'ON' if enable_scheduler else 'OFF'}\n"
                         f"Market: {reason}"
                )
            except Exception as e:
                logger.warning(f"Failed to send startup notification: {e}")

        logger.info("Bot is running. Press Ctrl+C to stop.")

        # Keep running until interrupted
        while True:
            await asyncio.sleep(60)

    except asyncio.CancelledError:
        logger.info("Bot shutting down...")
    except Exception as e:
        logger.error(f"Fatal error: {e}")
        log_system_event(
            level='CRITICAL',
            component='bot',
            message=f"Bot crashed: {e}"
        )
        raise
    finally:
        # Cleanup
        logger.info("Cleaning up...")

        if scheduler:
            scheduler.stop()

        if bot_application:
            await stop_bot_async(bot_application)

        log_system_event(
            level='INFO',
            component='bot',
            message='Bot stopped'
        )

        logger.info("Bot stopped")


def signal_handler(signum, frame):
    """Handle shutdown signals."""
    logger.info(f"Received signal {signum}, initiating shutdown...")
    raise KeyboardInterrupt


if __name__ == '__main__':
    # Parse command line args
    test_mode = '--test' in sys.argv
    no_scheduler = '--no-scheduler' in sys.argv

    # Setup signal handlers
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    try:
        asyncio.run(main(test_mode=test_mode, enable_scheduler=not no_scheduler))
    except KeyboardInterrupt:
        logger.info("Shutdown complete")
    except Exception as e:
        logger.error(f"Unexpected error: {e}")
        sys.exit(1)
