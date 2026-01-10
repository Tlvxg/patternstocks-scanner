"""
Market Intelligence System

Provides market hours, holiday detection, and data staleness checking
for US stock markets (NYSE/NASDAQ).

Key Features:
- Market hours detection (9:30 AM - 4:00 PM ET)
- Holiday calendar (NYSE official holidays)
- Early close detection (1:00 PM ET)
- Data staleness checking
- Timezone handling (ET <-> UTC)
"""

import logging
from datetime import datetime, time, timedelta
from typing import Optional, Tuple
import pytz

try:
    import pandas_market_calendars as mcal
    HAS_MARKET_CALENDARS = True
except ImportError:
    HAS_MARKET_CALENDARS = False
    logging.warning("pandas-market-calendars not installed. Using fallback calendar.")

logger = logging.getLogger(__name__)

# US Eastern timezone
ET = pytz.timezone('US/Eastern')
UTC = pytz.UTC

# Standard market hours (Eastern Time)
MARKET_OPEN = time(9, 30)
MARKET_CLOSE = time(16, 0)
EARLY_CLOSE = time(13, 0)

# Pre-market and after-hours
PRE_MARKET_OPEN = time(4, 0)
AFTER_HOURS_CLOSE = time(20, 0)


class MarketCalendar:
    """
    Market Intelligence for US stock markets.

    Provides comprehensive market timing information to prevent
    alerts during market closed periods.
    """

    def __init__(self):
        """Initialize market calendar."""
        if HAS_MARKET_CALENDARS:
            self.calendar = mcal.get_calendar('NYSE')
            logger.info("Market calendar initialized with pandas-market-calendars")
        else:
            self.calendar = None
            logger.warning("Using fallback market calendar (no holiday data)")

    def now_et(self) -> datetime:
        """Get current time in Eastern timezone."""
        return datetime.now(ET)

    def now_utc(self) -> datetime:
        """Get current time in UTC."""
        return datetime.now(UTC)

    def to_et(self, dt: datetime) -> datetime:
        """Convert datetime to Eastern timezone."""
        if dt.tzinfo is None:
            dt = UTC.localize(dt)
        return dt.astimezone(ET)

    def is_weekday(self, date: datetime = None) -> bool:
        """Check if given date is a weekday (Mon-Fri)."""
        if date is None:
            date = self.now_et()
        return date.weekday() < 5  # Mon=0, Fri=4

    def is_market_day(self, date: datetime = None) -> bool:
        """
        Check if given date is a trading day.

        Considers:
        - Weekdays only (Mon-Fri)
        - US market holidays

        Args:
            date: Date to check (default: today in ET)

        Returns:
            True if market is open on this day
        """
        if date is None:
            date = self.now_et()

        # Must be weekday
        if not self.is_weekday(date):
            return False

        # Check holidays with pandas-market-calendars
        if self.calendar:
            try:
                date_str = date.strftime('%Y-%m-%d')
                schedule = self.calendar.schedule(start_date=date_str, end_date=date_str)
                return len(schedule) > 0
            except Exception as e:
                logger.warning(f"Calendar check failed: {e}")
                return self.is_weekday(date)  # Fallback

        # Fallback: Only check weekday
        return self.is_weekday(date)

    def is_holiday(self, date: datetime = None) -> bool:
        """Check if date is a market holiday."""
        if date is None:
            date = self.now_et()

        # Holiday = weekday but not a market day
        return self.is_weekday(date) and not self.is_market_day(date)

    def get_market_hours(self, date: datetime = None) -> Optional[Tuple[datetime, datetime]]:
        """
        Get market open and close times for a date.

        Args:
            date: Date to check (default: today in ET)

        Returns:
            Tuple of (open_time, close_time) in ET, or None if market closed
        """
        if date is None:
            date = self.now_et()

        if not self.is_market_day(date):
            return None

        if self.calendar:
            try:
                date_str = date.strftime('%Y-%m-%d')
                schedule = self.calendar.schedule(start_date=date_str, end_date=date_str)
                if len(schedule) > 0:
                    market_open = schedule.iloc[0]['market_open'].to_pydatetime()
                    market_close = schedule.iloc[0]['market_close'].to_pydatetime()
                    return (self.to_et(market_open), self.to_et(market_close))
            except Exception as e:
                logger.warning(f"Schedule check failed: {e}")

        # Fallback: Standard hours
        open_dt = ET.localize(datetime.combine(date.date(), MARKET_OPEN))
        close_dt = ET.localize(datetime.combine(date.date(), MARKET_CLOSE))
        return (open_dt, close_dt)

    def is_early_close(self, date: datetime = None) -> bool:
        """
        Check if date is an early close day (1:00 PM ET).

        Early close days include:
        - Day before Independence Day
        - Black Friday (day after Thanksgiving)
        - Christmas Eve
        - New Year's Eve (sometimes)
        """
        if date is None:
            date = self.now_et()

        hours = self.get_market_hours(date)
        if hours is None:
            return False

        _, close_time = hours
        return close_time.time() < MARKET_CLOSE

    def is_market_open(self, dt: datetime = None) -> bool:
        """
        Check if market is currently open.

        Args:
            dt: Datetime to check (default: now in ET)

        Returns:
            True if market is open right now
        """
        if dt is None:
            dt = self.now_et()
        else:
            dt = self.to_et(dt)

        hours = self.get_market_hours(dt)
        if hours is None:
            return False

        open_time, close_time = hours
        return open_time <= dt <= close_time

    def is_pre_market(self, dt: datetime = None) -> bool:
        """Check if currently in pre-market hours (4:00 AM - 9:30 AM ET)."""
        if dt is None:
            dt = self.now_et()
        else:
            dt = self.to_et(dt)

        if not self.is_market_day(dt):
            return False

        current_time = dt.time()
        return PRE_MARKET_OPEN <= current_time < MARKET_OPEN

    def is_after_hours(self, dt: datetime = None) -> bool:
        """Check if currently in after-hours (4:00 PM - 8:00 PM ET)."""
        if dt is None:
            dt = self.now_et()
        else:
            dt = self.to_et(dt)

        if not self.is_market_day(dt):
            return False

        hours = self.get_market_hours(dt)
        if hours is None:
            return False

        _, close_time = hours
        current_time = dt.time()
        return close_time.time() < current_time <= AFTER_HOURS_CLOSE

    def get_next_market_open(self, from_dt: datetime = None) -> datetime:
        """
        Get the next market open time.

        Args:
            from_dt: Starting datetime (default: now)

        Returns:
            Datetime of next market open in ET
        """
        if from_dt is None:
            from_dt = self.now_et()
        else:
            from_dt = self.to_et(from_dt)

        # Check if market is currently open
        if self.is_market_open(from_dt):
            return from_dt

        # Check today
        hours = self.get_market_hours(from_dt)
        if hours and from_dt.time() < hours[0].time():
            return hours[0]

        # Search future days (up to 10 days for holidays)
        check_date = from_dt + timedelta(days=1)
        for _ in range(10):
            hours = self.get_market_hours(check_date)
            if hours:
                return hours[0]
            check_date += timedelta(days=1)

        # Fallback
        return ET.localize(datetime.combine(
            check_date.date(), MARKET_OPEN
        ))

    def get_next_market_close(self, from_dt: datetime = None) -> datetime:
        """Get the next market close time."""
        if from_dt is None:
            from_dt = self.now_et()

        hours = self.get_market_hours(from_dt)
        if hours and from_dt < hours[1]:
            return hours[1]

        # Get next day's close
        next_open = self.get_next_market_open(from_dt)
        hours = self.get_market_hours(next_open)
        return hours[1] if hours else None

    def time_to_market_open(self, from_dt: datetime = None) -> timedelta:
        """Get time until next market open."""
        if from_dt is None:
            from_dt = self.now_et()

        if self.is_market_open(from_dt):
            return timedelta(0)

        next_open = self.get_next_market_open(from_dt)
        return next_open - from_dt

    def time_to_market_close(self, from_dt: datetime = None) -> Optional[timedelta]:
        """Get time until market close (None if market closed)."""
        if from_dt is None:
            from_dt = self.now_et()

        if not self.is_market_open(from_dt):
            return None

        hours = self.get_market_hours(from_dt)
        if hours:
            return hours[1] - from_dt
        return None

    def is_data_stale(self, last_update: datetime, max_minutes: int = 30) -> bool:
        """
        Check if data is stale (too old).

        During market hours, data older than max_minutes is considered stale.
        Outside market hours, data from previous close is acceptable.

        Args:
            last_update: Timestamp of last data update
            max_minutes: Maximum age in minutes during market hours

        Returns:
            True if data is stale and should be refreshed
        """
        now = self.now_et()

        if last_update.tzinfo is None:
            last_update = UTC.localize(last_update)
        last_update = self.to_et(last_update)

        age = now - last_update

        # During market hours: strict staleness check
        if self.is_market_open(now):
            return age > timedelta(minutes=max_minutes)

        # Outside market hours: data from last close is fine
        # Allow up to 1 day of staleness for overnight/weekend
        return age > timedelta(days=1)

    def get_market_status(self) -> dict:
        """
        Get comprehensive market status.

        Returns:
            Dict with current market information
        """
        now = self.now_et()

        status = {
            'current_time_et': now.strftime('%Y-%m-%d %H:%M:%S %Z'),
            'current_time_utc': self.now_utc().strftime('%Y-%m-%d %H:%M:%S %Z'),
            'is_weekday': self.is_weekday(now),
            'is_market_day': self.is_market_day(now),
            'is_holiday': self.is_holiday(now),
            'is_market_open': self.is_market_open(now),
            'is_pre_market': self.is_pre_market(now),
            'is_after_hours': self.is_after_hours(now),
            'is_early_close': self.is_early_close(now),
        }

        hours = self.get_market_hours(now)
        if hours:
            status['market_open'] = hours[0].strftime('%H:%M %Z')
            status['market_close'] = hours[1].strftime('%H:%M %Z')

        next_open = self.get_next_market_open(now)
        status['next_market_open'] = next_open.strftime('%Y-%m-%d %H:%M %Z')
        status['time_to_open'] = str(self.time_to_market_open(now))

        if self.is_market_open(now):
            ttc = self.time_to_market_close(now)
            status['time_to_close'] = str(ttc) if ttc else None

        return status

    def should_scan(self) -> Tuple[bool, str]:
        """
        Determine if scanner should run now.

        Returns:
            Tuple of (should_scan, reason)
        """
        now = self.now_et()

        # Not a market day
        if not self.is_market_day(now):
            if not self.is_weekday(now):
                return False, "Weekend - market closed"
            return False, "Holiday - market closed"

        # Market is open
        if self.is_market_open(now):
            return True, "Market is open"

        # Pre-market (30 mins before open is OK)
        if self.is_pre_market(now):
            ttopen = self.time_to_market_open(now)
            if ttopen <= timedelta(minutes=30):
                return True, f"Pre-market scan ({int(ttopen.seconds/60)} mins to open)"
            return False, f"Too early for pre-market scan ({int(ttopen.seconds/60)} mins to open)"

        # After hours (within 30 mins of close is OK)
        if self.is_after_hours(now):
            hours = self.get_market_hours(now)
            if hours:
                since_close = now - hours[1]
                if since_close <= timedelta(minutes=30):
                    return True, f"Post-close scan ({int(since_close.seconds/60)} mins after close)"
            return False, "After hours - too late for scan"

        return False, "Outside trading hours"


# Singleton instance
_market_calendar = None


def get_market_calendar() -> MarketCalendar:
    """Get singleton MarketCalendar instance."""
    global _market_calendar
    if _market_calendar is None:
        _market_calendar = MarketCalendar()
    return _market_calendar


# Convenience functions
def is_market_open() -> bool:
    """Check if US market is currently open."""
    return get_market_calendar().is_market_open()


def is_market_day() -> bool:
    """Check if today is a trading day."""
    return get_market_calendar().is_market_day()


def should_scan() -> Tuple[bool, str]:
    """Check if scanner should run now."""
    return get_market_calendar().should_scan()


def get_market_status() -> dict:
    """Get current market status."""
    return get_market_calendar().get_market_status()


if __name__ == '__main__':
    # Test the market calendar
    cal = MarketCalendar()
    status = cal.get_market_status()

    print("\n=== Market Status ===")
    for key, value in status.items():
        print(f"  {key}: {value}")

    should, reason = cal.should_scan()
    print(f"\n  Should scan: {should}")
    print(f"  Reason: {reason}")
