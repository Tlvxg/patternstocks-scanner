"""
APScheduler Jobs for Pattern Scanning

Schedules and executes pattern scans during US market hours.
Includes market-awareness to skip weekends and holidays.
"""

import asyncio
import logging
from datetime import datetime
from typing import Optional, Callable, Any

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.events import EVENT_JOB_ERROR, EVENT_JOB_EXECUTED

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from framework.market_calendar import get_market_calendar, MarketCalendar
from database.client import (
    get_stock_symbols,
    get_watchlist_symbols_for_scanning,
    log_system_event,
    get_expiring_subscriptions,
    reset_all_monthly_alert_counters,
    get_subscription_stats,
    get_alert_stats,
)
from bot.services.subscription import get_subscription_service

# Bot instance will be set by run_bot.py
_bot_instance = None

def set_bot_instance(bot):
    """Set the bot instance for sending messages."""
    global _bot_instance
    _bot_instance = bot

logger = logging.getLogger(__name__)

# Default timezone for scheduling (US Eastern)
TIMEZONE = 'US/Eastern'


class ScanScheduler:
    """
    Scheduler for pattern scanning jobs.

    Manages 4 daily scans during market hours:
    - 9:35 AM ET: Post-market-open scan (5 mins after open)
    - 10:30 AM ET: Mid-morning scan
    - 1:00 PM ET: Midday scan
    - 3:30 PM ET: Pre-close scan (30 mins before close)
    """

    def __init__(self, scan_callback: Optional[Callable] = None):
        """
        Initialize scheduler.

        Args:
            scan_callback: Async function to call for scanning
                           Signature: async def scan(symbols: list) -> list[alerts]
        """
        self.scheduler = AsyncIOScheduler(timezone=TIMEZONE)
        self.market_calendar = get_market_calendar()
        self.scan_callback = scan_callback
        self._setup_jobs()
        self._setup_listeners()

    def _setup_listeners(self) -> None:
        """Set up event listeners for job monitoring."""
        def job_listener(event):
            if event.exception:
                logger.error(f"Job {event.job_id} failed: {event.exception}")
                log_system_event(
                    level='ERROR',
                    component='scheduler',
                    message=f"Job failed: {event.job_id}",
                    metadata={'error': str(event.exception)}
                )
            else:
                logger.info(f"Job {event.job_id} executed successfully")

        self.scheduler.add_listener(
            job_listener,
            EVENT_JOB_EXECUTED | EVENT_JOB_ERROR
        )

    def _setup_jobs(self) -> None:
        """Configure scheduled jobs."""
        # Pattern scan jobs (Mon-Fri only)
        scan_times = [
            ('09:35', 'post_open_scan'),
            ('10:30', 'mid_morning_scan'),
            ('13:00', 'midday_scan'),
            ('15:30', 'pre_close_scan'),
        ]

        for time_str, job_id in scan_times:
            hour, minute = map(int, time_str.split(':'))
            self.scheduler.add_job(
                self._run_scan,
                trigger=CronTrigger(
                    day_of_week='mon-fri',
                    hour=hour,
                    minute=minute,
                    timezone=TIMEZONE
                ),
                id=job_id,
                name=f'Pattern Scan ({time_str} ET)',
                replace_existing=True,
                kwargs={'scan_type': job_id}
            )
            logger.info(f"Scheduled {job_id} at {time_str} ET")

        # Subscription expiry check (daily at midnight ET)
        self.scheduler.add_job(
            self._check_expired_subscriptions,
            trigger=CronTrigger(
                hour=0,
                minute=5,
                timezone=TIMEZONE
            ),
            id='subscription_expiry_check',
            name='Subscription Expiry Check',
            replace_existing=True
        )

        # Daily summary report (end of day)
        self.scheduler.add_job(
            self._send_daily_summary,
            trigger=CronTrigger(
                day_of_week='mon-fri',
                hour=17,
                minute=0,
                timezone=TIMEZONE
            ),
            id='daily_summary',
            name='Daily Summary Report',
            replace_existing=True
        )

        # Renewal reminders (daily at 10 AM ET)
        self.scheduler.add_job(
            self._send_renewal_reminders,
            trigger=CronTrigger(
                hour=10,
                minute=0,
                timezone=TIMEZONE
            ),
            id='renewal_reminders',
            name='Subscription Renewal Reminders',
            replace_existing=True
        )

        # Monthly alert counter reset (1st of each month at midnight)
        self.scheduler.add_job(
            self._reset_monthly_counters,
            trigger=CronTrigger(
                day=1,
                hour=0,
                minute=1,
                timezone=TIMEZONE
            ),
            id='monthly_counter_reset',
            name='Monthly Alert Counter Reset',
            replace_existing=True
        )

    async def _run_scan(self, scan_type: str) -> None:
        """
        Execute a pattern scan.

        Args:
            scan_type: Type of scan (post_open, midday, etc.)
        """
        try:
            # Check if market is open (respect holidays)
            should_scan, reason = self.market_calendar.should_scan()

            if not should_scan:
                logger.info(f"Skipping {scan_type}: {reason}")
                return

            logger.info(f"Starting {scan_type}")

            # Get symbols to scan (SMART: only stocks users are watching)
            symbols = get_watchlist_symbols_for_scanning()

            if not symbols:
                logger.info("No stocks in any user's watchlist - skipping scan")
                return

            logger.info(f"Scanning {len(symbols)} symbols from user watchlists (deduplicated)")

            # Call the scan callback if provided
            if self.scan_callback:
                alerts = await self.scan_callback(symbols)
                logger.info(f"Scan complete: {len(alerts) if alerts else 0} alerts generated")

                log_system_event(
                    level='INFO',
                    component='scheduler',
                    message=f"Scan completed: {scan_type}",
                    metadata={
                        'scan_type': scan_type,
                        'symbols_scanned': len(symbols),
                        'alerts_generated': len(alerts) if alerts else 0
                    }
                )
            else:
                logger.warning("No scan callback configured")

        except Exception as e:
            logger.error(f"Scan failed: {e}")
            log_system_event(
                level='ERROR',
                component='scheduler',
                message=f"Scan failed: {scan_type}",
                metadata={'error': str(e)}
            )
            raise

    async def _check_expired_subscriptions(self) -> None:
        """Check and process expired subscriptions."""
        try:
            service = get_subscription_service()
            stats = service.process_expired_subscriptions()

            if stats['expired'] > 0:
                log_system_event(
                    level='INFO',
                    component='scheduler',
                    message=f"Processed {stats['expired']} expired subscriptions",
                    metadata=stats
                )

        except Exception as e:
            logger.error(f"Subscription check failed: {e}")

    async def _send_daily_summary(self) -> None:
        """Send daily summary to admins."""
        global _bot_instance
        try:
            admin_chat_id = os.getenv('ADMIN_CHAT_ID')
            if not admin_chat_id or not _bot_instance:
                logger.warning("Cannot send daily summary: missing bot or admin ID")
                return

            # Gather stats
            sub_stats = get_subscription_stats()
            alert_stats = get_alert_stats(days=1)

            today = datetime.now().strftime('%Y-%m-%d')
            summary = f"*Daily Summary - {today}*\n\n"
            summary += f"*Users:* {sub_stats.get('total_users', 0)}\n"
            summary += f"*Active Subs:* {sub_stats.get('active_subscriptions', 0)}\n"
            summary += f"*Alerts Today:* {alert_stats.get('total_alerts', 0)}\n"
            summary += f"*Revenue:* {sub_stats.get('total_revenue', 0):.0f} SAR\n"

            await _bot_instance.send_message(
                chat_id=admin_chat_id,
                text=summary,
                parse_mode='Markdown'
            )

            log_system_event(
                level='INFO',
                component='scheduler',
                message='Daily summary sent to admin'
            )
        except Exception as e:
            logger.error(f"Daily summary failed: {e}")

    async def _send_renewal_reminders(self) -> None:
        """Send renewal reminders to users with expiring subscriptions."""
        global _bot_instance
        try:
            if not _bot_instance:
                logger.warning("Cannot send reminders: bot not initialized")
                return

            # Get subscriptions expiring in 3 days
            expiring = get_expiring_subscriptions(days=3)

            if not expiring:
                logger.info("No subscriptions expiring soon")
                return

            sent_count = 0
            for sub in expiring:
                try:
                    user = sub.get('users', {})
                    telegram_id = user.get('telegram_id')

                    if not telegram_id:
                        continue

                    expires_at = sub.get('expires_at', '')[:10]
                    plan_type = sub.get('plan_type', 'premium')

                    message = (
                        f"*Subscription Expiring Soon*\n\n"
                        f"Your *{plan_type.title()}* subscription expires on {expires_at}.\n\n"
                        f"To continue receiving pattern alerts without interruption, "
                        f"please renew your subscription.\n\n"
                        f"Use /subscribe to renew now!"
                    )

                    await _bot_instance.send_message(
                        chat_id=telegram_id,
                        text=message,
                        parse_mode='Markdown'
                    )
                    sent_count += 1

                except Exception as e:
                    logger.warning(f"Failed to send reminder to user: {e}")

            log_system_event(
                level='INFO',
                component='scheduler',
                message=f'Sent {sent_count} renewal reminders',
                metadata={'count': sent_count, 'total_expiring': len(expiring)}
            )
            logger.info(f"Sent {sent_count} renewal reminders")

        except Exception as e:
            logger.error(f"Renewal reminders failed: {e}")

    async def _reset_monthly_counters(self) -> None:
        """Reset monthly alert counters for all users."""
        try:
            reset_all_monthly_alert_counters()
            log_system_event(
                level='INFO',
                component='scheduler',
                message='Monthly alert counters reset'
            )
            logger.info("Monthly alert counters reset")
        except Exception as e:
            logger.error(f"Monthly counter reset failed: {e}")

    def start(self) -> None:
        """Start the scheduler."""
        if not self.scheduler.running:
            self.scheduler.start()
            logger.info("Scheduler started")

            # Log next run times
            for job in self.scheduler.get_jobs():
                next_run = job.next_run_time
                if next_run:
                    logger.info(f"  {job.name}: next run at {next_run}")

    def stop(self) -> None:
        """Stop the scheduler."""
        if self.scheduler.running:
            self.scheduler.shutdown(wait=True)
            logger.info("Scheduler stopped")

    def get_jobs_status(self) -> list:
        """Get status of all scheduled jobs."""
        jobs = []
        for job in self.scheduler.get_jobs():
            jobs.append({
                'id': job.id,
                'name': job.name,
                'next_run': job.next_run_time.isoformat() if job.next_run_time else None,
                'pending': job.pending
            })
        return jobs

    def run_scan_now(self, scan_type: str = 'manual_scan') -> None:
        """Trigger a scan immediately."""
        self.scheduler.add_job(
            self._run_scan,
            trigger='date',  # Run once immediately
            id=f'manual_{datetime.now().timestamp()}',
            kwargs={'scan_type': scan_type}
        )
        logger.info(f"Manual scan triggered: {scan_type}")


# Module-level scheduler instance
_scheduler: Optional[ScanScheduler] = None


def create_scheduler(scan_callback: Optional[Callable] = None) -> ScanScheduler:
    """
    Create or get the scheduler instance.

    Args:
        scan_callback: Async function for pattern scanning

    Returns:
        ScanScheduler instance
    """
    global _scheduler
    if _scheduler is None:
        _scheduler = ScanScheduler(scan_callback)
    return _scheduler


def start_scheduler(scan_callback: Optional[Callable] = None) -> ScanScheduler:
    """
    Start the scheduler.

    Args:
        scan_callback: Async function for pattern scanning

    Returns:
        Running ScanScheduler instance
    """
    scheduler = create_scheduler(scan_callback)
    scheduler.start()
    return scheduler


def get_scheduler() -> Optional[ScanScheduler]:
    """Get the current scheduler instance."""
    return _scheduler


if __name__ == '__main__':
    # Test the scheduler
    logging.basicConfig(level=logging.INFO)

    async def test_scan(symbols):
        print(f"Scanning {len(symbols)} symbols...")
        return []

    scheduler = create_scheduler(test_scan)

    print("\nScheduled Jobs:")
    for job in scheduler.get_jobs_status():
        print(f"  {job['name']}: {job['next_run']}")

    print("\nMarket Status:")
    cal = get_market_calendar()
    status = cal.get_market_status()
    for k, v in status.items():
        print(f"  {k}: {v}")

    should_scan, reason = cal.should_scan()
    print(f"\nShould scan now: {should_scan} ({reason})")
