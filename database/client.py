"""
Supabase Database Client for Strategy Testing Framework

Provides functions for:
- Stock management
- User management (Telegram bot users)
- Subscription management (Stripe integration)
- Payment tracking
- Alert management
- Pattern detection logging
- System logging
"""

from supabase import create_client
import config
from typing import List, Dict, Any, Optional
from datetime import datetime, timedelta
import logging

logger = logging.getLogger(__name__)

# Initialize Supabase client
try:
    supabase_client = create_client(
        config.SUPABASE_URL,
        config.SUPABASE_SERVICE_ROLE_KEY
    )
    logger.info("✅ Supabase client initialized")
except Exception as e:
    logger.error(f"❌ Failed to initialize Supabase: {e}")
    raise


def get_stock_symbols() -> List[str]:
    """
    Fetch all active stock symbols from the database.

    Returns:
        List of stock symbols (e.g., ['AAPL', 'MSFT', 'TSLA', ...])
    """
    try:
        response = supabase_client.table('stocks').select('symbol').eq('is_active', True).execute()
        symbols = [row['symbol'] for row in response.data]
        logger.info(f"✅ Loaded {len(symbols)} stock symbols from database")
        return symbols
    except Exception as e:
        logger.error(f"❌ Failed to fetch stock symbols: {e}")
        raise


def get_stocks_by_sector(sector: str) -> List[Dict[str, Any]]:
    """
    Fetch stocks by sector.

    Args:
        sector: Sector name (e.g., 'Technology', 'Finance')

    Returns:
        List of stock dicts with symbol, name, sector, etc.
    """
    try:
        response = supabase_client.table('stocks').select('*').eq('sector', sector).eq('is_active', True).execute()
        logger.info(f"✅ Loaded {len(response.data)} stocks from sector '{sector}'")
        return response.data
    except Exception as e:
        logger.error(f"❌ Failed to fetch stocks by sector: {e}")
        raise


def save_strategy_test_result(
    strategy_name: str,
    test_type: str,  # 'backtest', 'monte_carlo', 'validation'
    win_rate: float,
    sharpe_ratio: float,
    total_trades: int,
    robustness_score: float,
    production_readiness_score: float,
    passed: bool,
    warnings: List[str] = None,
    recommendations: List[str] = None,
    full_results: Dict[str, Any] = None
) -> str:
    """
    Save strategy test results to database.

    Args:
        strategy_name: Name of the strategy tested
        test_type: Type of test ('backtest', 'monte_carlo', 'validation')
        win_rate: Win rate percentage (0.0-1.0)
        sharpe_ratio: Sharpe ratio value
        total_trades: Number of trades executed
        robustness_score: Robustness score (0.0-1.0)
        production_readiness_score: Overall readiness (0-100)
        passed: Whether test passed threshold
        warnings: List of warning messages
        recommendations: List of recommendations
        full_results: Dict of all test results (stored as JSONB)

    Returns:
        ID of the inserted record
    """
    try:
        data = {
            'strategy_name': strategy_name,
            'test_type': test_type,
            'win_rate': float(win_rate),
            'sharpe_ratio': float(sharpe_ratio),
            'total_trades': int(total_trades),
            'robustness_score': float(robustness_score),
            'production_readiness_score': float(production_readiness_score),
            'passed': bool(passed),
            'warnings': warnings or [],
            'recommendations': recommendations or [],
            'full_results': full_results or {}
        }

        response = supabase_client.table('strategy_test_results').insert(data).execute()

        if response.data:
            result_id = response.data[0]['id']
            logger.info(f"✅ Saved test result: {strategy_name} (ID: {result_id})")
            return result_id
        else:
            logger.error("❌ Failed to save test result - no response data")
            raise Exception("No response data from database")

    except Exception as e:
        logger.error(f"❌ Failed to save test result: {e}")
        raise


def update_strategy_production_status(
    strategy_name: str,
    is_production_ready: bool,
    best_win_rate: float = None,
    best_sharpe_ratio: float = None
) -> bool:
    """
    Update strategy production status.

    Args:
        strategy_name: Name of the strategy
        is_production_ready: Whether strategy is production-ready
        best_win_rate: Best win rate achieved (optional)
        best_sharpe_ratio: Best Sharpe ratio achieved (optional)

    Returns:
        True if successful
    """
    try:
        # Check if record exists
        response = supabase_client.table('strategy_production_status').select('id').eq('strategy_name', strategy_name).execute()

        data = {
            'is_production_ready': is_production_ready,
            'last_validated_at': 'now()',
        }

        if best_win_rate is not None:
            data['best_win_rate'] = float(best_win_rate)
        if best_sharpe_ratio is not None:
            data['best_sharpe_ratio'] = float(best_sharpe_ratio)

        if response.data:
            # Update existing record
            supabase_client.table('strategy_production_status').update(data).eq('strategy_name', strategy_name).execute()
            logger.info(f"✅ Updated production status for {strategy_name}")
        else:
            # Insert new record
            data['strategy_name'] = strategy_name
            data['times_tested'] = 1
            data['times_passed'] = 1 if is_production_ready else 0
            supabase_client.table('strategy_production_status').insert(data).execute()
            logger.info(f"✅ Created production status record for {strategy_name}")

        return True

    except Exception as e:
        logger.error(f"❌ Failed to update production status: {e}")
        raise


def get_strategy_test_history(strategy_name: str, limit: int = 10) -> List[Dict[str, Any]]:
    """
    Get test history for a strategy.

    Args:
        strategy_name: Name of the strategy
        limit: Maximum number of records to return

    Returns:
        List of test results sorted by date (newest first)
    """
    try:
        response = (
            supabase_client.table('strategy_test_results')
            .select('*')
            .eq('strategy_name', strategy_name)
            .order('created_at', desc=True)
            .limit(limit)
            .execute()
        )
        logger.info(f"✅ Loaded {len(response.data)} test records for {strategy_name}")
        return response.data
    except Exception as e:
        logger.error(f"❌ Failed to fetch test history: {e}")
        raise


def get_all_production_strategies() -> List[Dict[str, Any]]:
    """
    Get all strategies marked as production-ready.

    Returns:
        List of production-ready strategies
    """
    try:
        response = supabase_client.table('strategy_production_status').select('*').eq('is_production_ready', True).execute()
        logger.info(f"✅ Loaded {len(response.data)} production-ready strategies")
        return response.data
    except Exception as e:
        logger.error(f"❌ Failed to fetch production strategies: {e}")
        raise


def health_check() -> bool:
    """
    Check if database connection is working.

    Returns:
        True if healthy
    """
    try:
        response = supabase_client.table('stocks').select('symbol').limit(1).execute()
        if response.data:
            logger.info("✅ Database health check passed")
            return True
        else:
            logger.warning("⚠️  Database returned empty response")
            return False
    except Exception as e:
        logger.error(f"❌ Database health check failed: {e}")
        return False


# =====================================================
# USER MANAGEMENT
# =====================================================

def get_or_create_user(
    telegram_id: int,
    username: str = None,
    first_name: str = None,
    last_name: str = None
) -> Dict[str, Any]:
    """
    Get existing user or create new one by Telegram ID.

    Args:
        telegram_id: Telegram user ID
        username: Telegram username (optional)
        first_name: User's first name (optional)
        last_name: User's last name (optional)

    Returns:
        User record dict
    """
    try:
        # Check if user exists
        response = supabase_client.table('users').select('*').eq('telegram_id', telegram_id).execute()

        if response.data:
            user = response.data[0]
            # Update last_active_at
            supabase_client.table('users').update({
                'last_active_at': datetime.utcnow().isoformat(),
                'telegram_username': username,
                'first_name': first_name,
                'last_name': last_name
            }).eq('id', user['id']).execute()
            logger.info(f"✅ Found existing user: {telegram_id}")
            return user

        # Create new user
        data = {
            'telegram_id': telegram_id,
            'telegram_username': username,
            'first_name': first_name,
            'last_name': last_name,
            'is_active': True,
            'last_active_at': datetime.utcnow().isoformat()
        }
        response = supabase_client.table('users').insert(data).execute()

        if response.data:
            user = response.data[0]
            # Create default user settings
            supabase_client.table('user_settings').insert({
                'user_id': user['id'],
                'timezone': 'UTC',
                'alert_frequency': 'instant',
                'max_alerts_per_day': 100,
                'enable_sound': True,
                'language': 'en'
            }).execute()
            logger.info(f"✅ Created new user: {telegram_id}")
            return user

        raise Exception("Failed to create user")

    except Exception as e:
        logger.error(f"❌ get_or_create_user failed: {e}")
        raise


def get_user_by_telegram_id(telegram_id: int) -> Optional[Dict[str, Any]]:
    """Get user by Telegram ID."""
    try:
        response = supabase_client.table('users').select('*').eq('telegram_id', telegram_id).execute()
        return response.data[0] if response.data else None
    except Exception as e:
        logger.error(f"❌ get_user_by_telegram_id failed: {e}")
        return None


def get_user_by_id(user_id: str) -> Optional[Dict[str, Any]]:
    """Get user by UUID."""
    try:
        response = supabase_client.table('users').select('*').eq('id', user_id).execute()
        return response.data[0] if response.data else None
    except Exception as e:
        logger.error(f"❌ get_user_by_id failed: {e}")
        return None


def update_user(user_id: str, **kwargs) -> bool:
    """Update user fields."""
    try:
        kwargs['updated_at'] = datetime.utcnow().isoformat()
        supabase_client.table('users').update(kwargs).eq('id', user_id).execute()
        return True
    except Exception as e:
        logger.error(f"❌ update_user failed: {e}")
        return False


def update_user_notifications(telegram_id: int, enabled: bool) -> bool:
    """
    Enable or disable notifications for a user.

    Args:
        telegram_id: Telegram user ID
        enabled: True to enable, False to disable

    Returns:
        True if successful
    """
    try:
        supabase_client.table('users').update({
            'notifications_enabled': enabled,
            'updated_at': datetime.utcnow().isoformat()
        }).eq('telegram_id', telegram_id).execute()
        logger.info(f"✅ Updated notifications for {telegram_id}: {enabled}")
        return True
    except Exception as e:
        logger.error(f"❌ update_user_notifications failed: {e}")
        return False


def get_users_with_notifications_enabled(plan_type: str = None) -> List[Dict[str, Any]]:
    """
    Get all active users with notifications enabled.

    Args:
        plan_type: Optional filter by plan type ('free', 'premium', 'pro')

    Returns:
        List of users with their subscription info
    """
    try:
        query = (
            supabase_client.table('users')
            .select('*, subscriptions(*)')
            .eq('is_active', True)
            .eq('notifications_enabled', True)
        )
        response = query.execute()
        users = response.data or []

        # Filter by plan if specified
        if plan_type:
            filtered = []
            for user in users:
                subs = user.get('subscriptions', [])
                active_sub = next((s for s in subs if s.get('status') == 'active'), None)
                if active_sub and active_sub.get('plan_type') == plan_type:
                    filtered.append(user)
                elif not active_sub and plan_type == 'free':
                    filtered.append(user)
            return filtered

        return users
    except Exception as e:
        logger.error(f"❌ get_users_with_notifications_enabled failed: {e}")
        return []


# =====================================================
# SUBSCRIPTION MANAGEMENT
# =====================================================

def create_subscription(
    user_id: str,
    plan_type: str = 'premium',
    duration_days: int = 30,
    stripe_customer_id: str = None,
    stripe_subscription_id: str = None,
    amount_cents: int = 9900  # 99 SAR in cents
) -> Dict[str, Any]:
    """
    Create a new subscription for user.

    Args:
        user_id: User UUID
        plan_type: 'free', 'premium', or 'pro'
        duration_days: Subscription duration
        stripe_customer_id: Stripe customer ID
        stripe_subscription_id: Stripe subscription ID
        amount_cents: Amount in cents (default 99 SAR)

    Returns:
        Subscription record
    """
    try:
        now = datetime.utcnow()
        expires_at = now + timedelta(days=duration_days)

        data = {
            'user_id': user_id,
            'plan_type': plan_type,
            'status': 'active',
            'started_at': now.isoformat(),
            'expires_at': expires_at.isoformat(),
            'auto_renew': True,
            'stripe_customer_id': stripe_customer_id,
            'stripe_subscription_id': stripe_subscription_id,
            'current_period_start': now.isoformat(),
            'current_period_end': expires_at.isoformat()
        }

        response = supabase_client.table('subscriptions').insert(data).execute()

        if response.data:
            # Update user state
            update_user(user_id, is_active=True)
            logger.info(f"✅ Created subscription for user {user_id}")
            return response.data[0]

        raise Exception("Failed to create subscription")

    except Exception as e:
        logger.error(f"❌ create_subscription failed: {e}")
        raise


def get_active_subscription(user_id: str) -> Optional[Dict[str, Any]]:
    """Get user's active subscription if any."""
    try:
        response = (
            supabase_client.table('subscriptions')
            .select('*')
            .eq('user_id', user_id)
            .eq('status', 'active')
            .execute()
        )

        if response.data:
            sub = response.data[0]
            # Check if expired
            if sub.get('expires_at'):
                expires = datetime.fromisoformat(sub['expires_at'].replace('Z', '+00:00'))
                if expires < datetime.utcnow().replace(tzinfo=expires.tzinfo):
                    # Mark as expired
                    expire_subscription(sub['id'])
                    return None
            return sub
        return None

    except Exception as e:
        logger.error(f"❌ get_active_subscription failed: {e}")
        return None


def has_active_subscription(user_id: str) -> bool:
    """Check if user has active subscription."""
    return get_active_subscription(user_id) is not None


def get_user_plan(user_id: str) -> str:
    """Get user's current plan type."""
    sub = get_active_subscription(user_id)
    return sub['plan_type'] if sub else 'free'


def expire_subscription(subscription_id: str) -> bool:
    """Mark subscription as expired."""
    try:
        supabase_client.table('subscriptions').update({
            'status': 'expired',
            'updated_at': datetime.utcnow().isoformat()
        }).eq('id', subscription_id).execute()
        logger.info(f"✅ Expired subscription {subscription_id}")
        return True
    except Exception as e:
        logger.error(f"❌ expire_subscription failed: {e}")
        return False


def cancel_subscription(subscription_id: str, at_period_end: bool = True) -> bool:
    """Cancel subscription."""
    try:
        data = {'updated_at': datetime.utcnow().isoformat()}
        if at_period_end:
            data['cancel_at_period_end'] = True
        else:
            data['status'] = 'cancelled'

        supabase_client.table('subscriptions').update(data).eq('id', subscription_id).execute()
        logger.info(f"✅ Cancelled subscription {subscription_id}")
        return True
    except Exception as e:
        logger.error(f"❌ cancel_subscription failed: {e}")
        return False


def get_active_subscribers() -> List[Dict[str, Any]]:
    """Get all users with active subscriptions."""
    try:
        response = (
            supabase_client.table('subscriptions')
            .select('*, users(*)')
            .eq('status', 'active')
            .execute()
        )
        return response.data or []
    except Exception as e:
        logger.error(f"❌ get_active_subscribers failed: {e}")
        return []


def get_expiring_subscriptions(days: int = 3) -> List[Dict[str, Any]]:
    """Get subscriptions expiring within N days."""
    try:
        cutoff = (datetime.utcnow() + timedelta(days=days)).isoformat()
        response = (
            supabase_client.table('subscriptions')
            .select('*, users(*)')
            .eq('status', 'active')
            .lt('expires_at', cutoff)
            .execute()
        )
        return response.data or []
    except Exception as e:
        logger.error(f"❌ get_expiring_subscriptions failed: {e}")
        return []


# =====================================================
# PAYMENT MANAGEMENT
# =====================================================

def record_payment(
    user_id: str,
    subscription_id: str,
    amount: float,
    currency: str = 'SAR',
    stripe_payment_intent_id: str = None,
    stripe_charge_id: str = None,
    status: str = 'succeeded'
) -> Dict[str, Any]:
    """Record a payment transaction."""
    try:
        data = {
            'user_id': user_id,
            'subscription_id': subscription_id,
            'amount': amount,
            'currency': currency.lower(),
            'status': status,
            'stripe_payment_intent_id': stripe_payment_intent_id,
            'stripe_charge_id': stripe_charge_id,
            'paid_at': datetime.utcnow().isoformat() if status == 'succeeded' else None
        }

        response = supabase_client.table('payments').insert(data).execute()

        if response.data:
            logger.info(f"✅ Recorded payment: {amount} {currency} for user {user_id}")
            return response.data[0]

        raise Exception("Failed to record payment")

    except Exception as e:
        logger.error(f"❌ record_payment failed: {e}")
        raise


def get_user_payments(user_id: str, limit: int = 10) -> List[Dict[str, Any]]:
    """Get user's payment history."""
    try:
        response = (
            supabase_client.table('payments')
            .select('*')
            .eq('user_id', user_id)
            .order('created_at', desc=True)
            .limit(limit)
            .execute()
        )
        return response.data or []
    except Exception as e:
        logger.error(f"❌ get_user_payments failed: {e}")
        return []


# =====================================================
# PATTERN & ALERT MANAGEMENT
# =====================================================

def get_pattern_types(active_only: bool = True) -> List[Dict[str, Any]]:
    """Get all pattern types."""
    try:
        query = supabase_client.table('pattern_types').select('*')
        if active_only:
            query = query.eq('is_active', True)
        response = query.execute()
        return response.data or []
    except Exception as e:
        logger.error(f"❌ get_pattern_types failed: {e}")
        return []


def get_pattern_type_by_name(name: str) -> Optional[Dict[str, Any]]:
    """Get pattern type by name."""
    try:
        response = supabase_client.table('pattern_types').select('*').eq('name', name).execute()
        return response.data[0] if response.data else None
    except Exception as e:
        logger.error(f"❌ get_pattern_type_by_name failed: {e}")
        return None


def get_stock_by_symbol(symbol: str) -> Optional[Dict[str, Any]]:
    """Get stock by symbol."""
    try:
        response = supabase_client.table('stocks').select('*').eq('symbol', symbol.upper()).execute()
        return response.data[0] if response.data else None
    except Exception as e:
        logger.error(f"❌ get_stock_by_symbol failed: {e}")
        return None


def record_pattern_detection(
    stock_id: str,
    pattern_type_id: str,
    expected_direction: str,
    confidence: float,
    price_at_detection: float,
    timeframe: str = '1d',
    key_level_1: float = None,
    key_level_1_name: str = None,
    expected_movement_min: float = None,
    expected_movement_max: float = None,
    expected_timeframe_days: int = None,
    var_95: float = None,
    robustness_score: float = None,
    metadata: Dict = None
) -> Dict[str, Any]:
    """
    Record a pattern detection (NO trading signals - just pattern info).

    Args:
        stock_id: Stock UUID
        pattern_type_id: Pattern type UUID
        expected_direction: 'bullish', 'bearish', or 'neutral'
        confidence: Confidence score 0-1
        price_at_detection: Current price
        timeframe: Timeframe (default '1d')
        key_level_1: Key price level (support/resistance/neckline)
        key_level_1_name: Name of key level
        expected_movement_min: Typical min movement percent
        expected_movement_max: Typical max movement percent
        expected_timeframe_days: Typical days to complete
        var_95: 95% Value at Risk
        robustness_score: Monte Carlo robustness 0-1
        metadata: Additional data (JSONB)

    Returns:
        Pattern detection record
    """
    try:
        data = {
            'stock_id': stock_id,
            'pattern_type_id': pattern_type_id,
            'expected_direction': expected_direction,
            'confidence': confidence,
            'price_at_detection': price_at_detection,
            'timeframe': timeframe,
            'detected_at': datetime.utcnow().isoformat(),
            'key_level_1': key_level_1,
            'key_level_1_name': key_level_1_name,
            'typical_move_min': expected_movement_min,
            'typical_move_max': expected_movement_max,
            'expected_timeframe_days': expected_timeframe_days,
            'var_95': var_95,
            'robustness_score': robustness_score,
            'metadata': metadata or {},
            'status': 'active'
        }

        response = supabase_client.table('pattern_detections').insert(data).execute()

        if response.data:
            logger.info(f"✅ Recorded pattern detection: {expected_direction}")
            return response.data[0]

        raise Exception("Failed to record pattern detection")

    except Exception as e:
        logger.error(f"❌ record_pattern_detection failed: {e}")
        raise


def create_alert(
    user_id: str,
    stock_id: str,
    pattern_type_id: str,
    pattern_detection_id: str,
    message: str,
    metadata: Dict = None
) -> Dict[str, Any]:
    """Create an alert for a user."""
    try:
        data = {
            'user_id': user_id,
            'stock_id': stock_id,
            'pattern_type_id': pattern_type_id,
            'pattern_detection_id': pattern_detection_id,
            'message': message,
            'status': 'pending',
            'metadata': metadata or {}
        }

        response = supabase_client.table('alerts').insert(data).execute()

        if response.data:
            return response.data[0]

        raise Exception("Failed to create alert")

    except Exception as e:
        logger.error(f"❌ create_alert failed: {e}")
        raise


def mark_alert_sent(alert_id: str, telegram_message_id: int = None) -> bool:
    """Mark alert as sent."""
    try:
        data = {
            'status': 'sent',
            'sent_at': datetime.utcnow().isoformat()
        }
        if telegram_message_id:
            data['telegram_message_id'] = telegram_message_id

        supabase_client.table('alerts').update(data).eq('id', alert_id).execute()
        return True
    except Exception as e:
        logger.error(f"❌ mark_alert_sent failed: {e}")
        return False


def get_user_alerts(user_id: str, days: int = 30, limit: int = 50) -> List[Dict[str, Any]]:
    """Get user's alerts from last N days."""
    try:
        cutoff = (datetime.utcnow() - timedelta(days=days)).isoformat()
        response = (
            supabase_client.table('alerts')
            .select('*, stocks(*), pattern_types(*)')
            .eq('user_id', user_id)
            .gte('created_at', cutoff)
            .order('created_at', desc=True)
            .limit(limit)
            .execute()
        )
        return response.data or []
    except Exception as e:
        logger.error(f"❌ get_user_alerts failed: {e}")
        return []


def get_pending_alerts() -> List[Dict[str, Any]]:
    """Get all pending alerts to send."""
    try:
        response = (
            supabase_client.table('alerts')
            .select('*, users(*), stocks(*), pattern_types(*)')
            .eq('status', 'pending')
            .execute()
        )
        return response.data or []
    except Exception as e:
        logger.error(f"❌ get_pending_alerts failed: {e}")
        return []


# =====================================================
# SYSTEM LOGGING
# =====================================================

def log_system_event(
    level: str,
    component: str,
    message: str,
    metadata: Dict = None
) -> bool:
    """
    Log a system event.

    Args:
        level: 'DEBUG', 'INFO', 'WARN', 'ERROR', 'CRITICAL'
        component: 'scanner', 'bot', 'payment', 'scheduler'
        message: Log message
        metadata: Additional data (JSONB)

    Returns:
        True if logged successfully
    """
    try:
        data = {
            'level': level.upper(),
            'component': component,
            'message': message,
            'metadata': metadata or {}
        }

        supabase_client.table('system_logs').insert(data).execute()
        return True
    except Exception as e:
        logger.error(f"❌ log_system_event failed: {e}")
        return False


def get_system_logs(
    level: str = None,
    component: str = None,
    hours: int = 24,
    limit: int = 100
) -> List[Dict[str, Any]]:
    """Get recent system logs."""
    try:
        cutoff = (datetime.utcnow() - timedelta(hours=hours)).isoformat()
        query = (
            supabase_client.table('system_logs')
            .select('*')
            .gte('created_at', cutoff)
        )

        if level:
            query = query.eq('level', level.upper())
        if component:
            query = query.eq('component', component)

        response = query.order('created_at', desc=True).limit(limit).execute()
        return response.data or []
    except Exception as e:
        logger.error(f"❌ get_system_logs failed: {e}")
        return []


# =====================================================
# STATISTICS & REPORTING
# =====================================================

def get_subscription_stats() -> Dict[str, Any]:
    """Get subscription statistics."""
    try:
        # Active subscriptions
        active = supabase_client.table('subscriptions').select('id', count='exact').eq('status', 'active').execute()

        # Total users
        users = supabase_client.table('users').select('id', count='exact').execute()

        # Revenue (sum of succeeded payments)
        payments = supabase_client.table('payments').select('amount').eq('status', 'succeeded').execute()
        total_revenue = sum(p['amount'] for p in (payments.data or []))

        return {
            'active_subscriptions': active.count or 0,
            'total_users': users.count or 0,
            'total_revenue': total_revenue,
            'conversion_rate': (active.count / users.count * 100) if users.count else 0
        }
    except Exception as e:
        logger.error(f"❌ get_subscription_stats failed: {e}")
        return {}


def get_alert_stats(days: int = 30) -> Dict[str, Any]:
    """Get alert statistics for last N days."""
    try:
        cutoff = (datetime.utcnow() - timedelta(days=days)).isoformat()

        response = (
            supabase_client.table('alerts')
            .select('status', count='exact')
            .gte('created_at', cutoff)
            .execute()
        )

        # Count by status
        sent = supabase_client.table('alerts').select('id', count='exact').eq('status', 'sent').gte('created_at', cutoff).execute()
        pending = supabase_client.table('alerts').select('id', count='exact').eq('status', 'pending').gte('created_at', cutoff).execute()

        return {
            'total_alerts': response.count or 0,
            'sent': sent.count or 0,
            'pending': pending.count or 0,
            'period_days': days
        }
    except Exception as e:
        logger.error(f"❌ get_alert_stats failed: {e}")
        return {}


# =====================================================
# ALERT QUOTA MANAGEMENT (Free Tier Limits)
# =====================================================

def can_user_receive_alert(user_id: str, free_limit: int = 5) -> bool:
    """
    Check if user can receive an alert based on their plan and quota.

    Args:
        user_id: User UUID
        free_limit: Maximum alerts for free tier (default 5)

    Returns:
        True if user can receive alert
    """
    try:
        # Call the database function
        response = supabase_client.rpc(
            'can_user_receive_alert',
            {'p_user_id': user_id, 'p_free_limit': free_limit}
        ).execute()

        return response.data if response.data is not None else True
    except Exception as e:
        logger.error(f"❌ can_user_receive_alert failed: {e}")
        # Default to allowing on error (fail open for better UX)
        return True


def increment_user_alert_count(user_id: str) -> int:
    """
    Increment user's monthly alert count.

    Args:
        user_id: User UUID

    Returns:
        New alert count
    """
    try:
        response = supabase_client.rpc(
            'increment_user_alert_count',
            {'p_user_id': user_id}
        ).execute()

        return response.data if response.data is not None else 0
    except Exception as e:
        logger.error(f"❌ increment_user_alert_count failed: {e}")
        return 0


def get_user_alert_quota_status(user_id: str, free_limit: int = 5) -> Dict[str, Any]:
    """
    Get user's current alert quota status.

    Args:
        user_id: User UUID
        free_limit: Maximum alerts for free tier

    Returns:
        Dict with quota information
    """
    try:
        # Get user data
        response = supabase_client.table('users').select(
            'alerts_this_month, alert_month_reset'
        ).eq('id', user_id).execute()

        if not response.data:
            return {'alerts_used': 0, 'alerts_remaining': free_limit, 'is_limited': True}

        user = response.data[0]
        alerts_used = user.get('alerts_this_month', 0) or 0

        # Check if user has active subscription
        plan = get_user_plan(user_id)
        is_limited = plan == 'free'

        if is_limited:
            alerts_remaining = max(0, free_limit - alerts_used)
        else:
            alerts_remaining = -1  # Unlimited

        return {
            'plan': plan,
            'alerts_used': alerts_used,
            'alerts_remaining': alerts_remaining,
            'is_limited': is_limited,
            'limit': free_limit if is_limited else None,
            'month_reset': user.get('alert_month_reset')
        }
    except Exception as e:
        logger.error(f"❌ get_user_alert_quota_status failed: {e}")
        return {'alerts_used': 0, 'alerts_remaining': free_limit, 'is_limited': True}


def reset_all_monthly_alert_counters() -> int:
    """
    Reset monthly alert counters for all users (call on 1st of month).

    Returns:
        Number of users reset
    """
    try:
        response = supabase_client.rpc('reset_monthly_alert_counters').execute()
        logger.info("✅ Monthly alert counters reset")
        return 1
    except Exception as e:
        logger.error(f"❌ reset_monthly_alert_counters failed: {e}")
        return 0


# =============================================================================
# WATCHLIST MANAGEMENT (Smart Deduplication)
# =============================================================================

def get_user_watchlist(user_id: str) -> List[Dict[str, Any]]:
    """
    Get a user's watchlist with stock details.

    Args:
        user_id: User's internal UUID

    Returns:
        List of stocks in user's watchlist
    """
    try:
        response = supabase_client.rpc(
            'get_user_watchlist',
            {'p_user_id': user_id}
        ).execute()
        return response.data or []
    except Exception as e:
        logger.error(f"❌ get_user_watchlist failed: {e}")
        return []


def get_aggregated_watchlist() -> List[Dict[str, Any]]:
    """
    Get all unique stocks being watched by ANY user.

    This is the SMART function - returns each stock only ONCE,
    regardless of how many users are watching it.

    Returns:
        List of stocks with watcher counts, ordered by popularity
    """
    try:
        response = supabase_client.rpc('get_aggregated_watchlist').execute()
        stocks = response.data or []
        logger.info(f"✅ Aggregated watchlist: {len(stocks)} unique stocks to scan")
        return stocks
    except Exception as e:
        logger.error(f"❌ get_aggregated_watchlist failed: {e}")
        return []


def get_stock_watchers(stock_id: str) -> List[Dict[str, Any]]:
    """
    Get all users watching a specific stock.

    Used after detecting a pattern to know who to notify.

    Args:
        stock_id: Stock's internal UUID

    Returns:
        List of users watching this stock (with notifications enabled)
    """
    try:
        response = supabase_client.rpc(
            'get_stock_watchers',
            {'p_stock_id': stock_id}
        ).execute()
        return response.data or []
    except Exception as e:
        logger.error(f"❌ get_stock_watchers failed: {e}")
        return []


def _extract_error_message(error: Exception) -> str:
    """Extract a clean error message from Supabase exceptions."""
    error_str = str(error)
    # Try to parse as dict if it looks like one
    if error_str.startswith("{'") or error_str.startswith('{"'):
        try:
            import ast
            error_dict = ast.literal_eval(error_str)
            if isinstance(error_dict, dict) and 'message' in error_dict:
                return error_dict['message']
        except:
            pass
    return error_str


def add_to_watchlist(user_id: str, symbol: str) -> Dict[str, Any]:
    """
    Add a stock to user's watchlist.

    Args:
        user_id: User's internal UUID
        symbol: Stock symbol (e.g., 'AAPL')

    Returns:
        Result dict with success status
    """
    try:
        logger.info(f"🔍 add_to_watchlist called for user={user_id[:8]}..., symbol={symbol}")

        response = supabase_client.rpc(
            'add_to_watchlist',
            {'p_user_id': user_id, 'p_symbol': symbol.upper()}
        ).execute()

        result = response.data

        logger.debug(f"📦 Raw response type: {type(result)}, value: {result}")

        # Handle various response formats from Supabase RPC
        # Format 1: List of dicts (most common) -> extract first dict
        # Format 2: Single dict -> use directly
        # Format 3: List of lists -> extract inner first item
        # Format 4: None/empty -> error

        if result is None:
            logger.error(f"❌ Null response for {symbol}")
            return {'success': False, 'error': 'No response from database'}

        # Unwrap nested lists (handle edge cases)
        max_depth = 3
        for _ in range(max_depth):
            if isinstance(result, list):
                if len(result) == 0:
                    logger.error(f"❌ Empty list returned for {symbol}")
                    return {'success': False, 'error': 'No data returned from database'}
                result = result[0]
                logger.debug(f"📦 Unwrapped list, now: type={type(result)}")
            else:
                break

        # At this point, result should be a dict
        if not isinstance(result, dict):
            logger.error(f"❌ Unexpected result type after unwrapping: {type(result)}, value: {result}")
            return {'success': False, 'error': f'Invalid response format: {type(result).__name__}'}

        logger.debug(f"✅ Result dict keys: {list(result.keys())}")

        # Log outcome
        if result.get('success'):
            logger.info(f"✅ Added {symbol} to watchlist for user {user_id[:8]}...")
        else:
            msg = result.get('message', 'Unknown error')
            logger.warning(f"⚠️ Function returned success=False for {symbol}: {msg}")

        # Normalize column names for backwards compatibility
        if 'out_stock_id' in result:
            result['stock_id'] = result.pop('out_stock_id')
        if 'out_stock_name' in result:
            result['stock_name'] = result.pop('out_stock_name')

        return result

    except Exception as e:
        error_msg = _extract_error_message(e)
        logger.error(f"❌ add_to_watchlist failed for {symbol}: {error_msg}", exc_info=True)
        return {'success': False, 'error': error_msg}


def remove_from_watchlist(user_id: str, symbol: str) -> Dict[str, Any]:
    """
    Remove a stock from user's watchlist.

    Args:
        user_id: User's internal UUID
        symbol: Stock symbol (e.g., 'AAPL')

    Returns:
        Result dict with success status
    """
    try:
        logger.info(f"🔍 remove_from_watchlist called for user={user_id[:8]}..., symbol={symbol}")

        response = supabase_client.rpc(
            'remove_from_watchlist',
            {'p_user_id': user_id, 'p_symbol': symbol.upper()}
        ).execute()

        result = response.data

        logger.debug(f"📦 Raw response type: {type(result)}, value: {result}")

        # Handle various response formats (same as add_to_watchlist)
        if result is None:
            logger.error(f"❌ Null response for {symbol}")
            return {'success': False, 'error': 'No response from database'}

        # Unwrap nested lists
        max_depth = 3
        for _ in range(max_depth):
            if isinstance(result, list):
                if len(result) == 0:
                    logger.error(f"❌ Empty list returned for {symbol}")
                    return {'success': False, 'error': 'No data returned from database'}
                result = result[0]
            else:
                break

        # Ensure result is a dict
        if not isinstance(result, dict):
            logger.error(f"❌ Unexpected result type: {type(result)}, value: {result}")
            return {'success': False, 'error': f'Invalid response format: {type(result).__name__}'}

        # Log outcome
        if result.get('success'):
            logger.info(f"✅ Removed {symbol} from watchlist for user {user_id[:8]}...")
        else:
            msg = result.get('message', 'Unknown error')
            logger.warning(f"⚠️ remove_from_watchlist returned success=False for {symbol}: {msg}")

        return result

    except Exception as e:
        error_msg = _extract_error_message(e)
        logger.error(f"❌ remove_from_watchlist failed for {symbol}: {error_msg}", exc_info=True)
        return {'success': False, 'error': error_msg}


def add_multiple_to_watchlist(user_id: str, symbols: List[str]) -> Dict[str, Any]:
    """
    Add multiple stocks to user's watchlist.

    Args:
        user_id: User's internal UUID
        symbols: List of stock symbols

    Returns:
        Result dict with added/failed counts
    """
    added = []
    failed = []

    for symbol in symbols:
        result = add_to_watchlist(user_id, symbol)
        if result.get('success'):
            added.append(symbol.upper())
        else:
            failed.append({'symbol': symbol.upper(), 'error': result.get('error')})

    return {
        'added': added,
        'failed': failed,
        'total_added': len(added),
        'total_failed': len(failed)
    }


def get_watchlist_symbols_for_scanning() -> List[str]:
    """
    Get list of unique stock symbols to scan.

    Only returns symbols that at least one user is watching.
    This is the main function used by the scanner.

    Returns:
        List of unique stock symbols to scan
    """
    try:
        watchlist = get_aggregated_watchlist()
        symbols = [stock['symbol'] for stock in watchlist]

        if not symbols:
            logger.warning("⚠️ No stocks in any user's watchlist - nothing to scan")

        return symbols
    except Exception as e:
        logger.error(f"❌ get_watchlist_symbols_for_scanning failed: {e}")
        return []


def get_watchlist_stats() -> Dict[str, Any]:
    """
    Get watchlist statistics.

    Returns:
        Dict with total stocks watched, total watchers, etc.
    """
    try:
        watchlist = get_aggregated_watchlist()

        if not watchlist:
            return {
                'total_stocks': 0,
                'total_watchers': 0,
                'most_watched': None
            }

        total_watchers = sum(stock['watcher_count'] for stock in watchlist)
        most_watched = watchlist[0] if watchlist else None  # Already sorted by popularity

        return {
            'total_stocks': len(watchlist),
            'total_watchers': total_watchers,
            'most_watched': most_watched['symbol'] if most_watched else None,
            'most_watched_count': most_watched['watcher_count'] if most_watched else 0
        }
    except Exception as e:
        logger.error(f"❌ get_watchlist_stats failed: {e}")
        return {'total_stocks': 0, 'total_watchers': 0}


# =============================================================================
# MARKETING & EMAIL COLLECTION
# =============================================================================

def update_user_email(user_id: str, email: str, verified: bool = False) -> bool:
    """
    Update user's email address.

    Args:
        user_id: User UUID
        email: Email address
        verified: Whether email is verified

    Returns:
        True if successful
    """
    try:
        supabase_client.table('users').update({
            'email': email.lower().strip(),
            'email_verified': verified,
            'email_collection_status': 'provided',
            'updated_at': datetime.utcnow().isoformat()
        }).eq('id', user_id).execute()
        logger.info(f"✅ Updated email for user {user_id[:8]}...")
        return True
    except Exception as e:
        logger.error(f"❌ update_user_email failed: {e}")
        return False


def update_user_marketing_consent(user_id: str, consent: bool) -> bool:
    """
    Update user's marketing consent.

    Args:
        user_id: User UUID
        consent: True if user consents to marketing

    Returns:
        True if successful
    """
    try:
        data = {
            'marketing_consent': consent,
            'updated_at': datetime.utcnow().isoformat()
        }
        if consent:
            data['marketing_consent_at'] = datetime.utcnow().isoformat()

        supabase_client.table('users').update(data).eq('id', user_id).execute()
        logger.info(f"✅ Updated marketing consent for user {user_id[:8]}...: {consent}")
        return True
    except Exception as e:
        logger.error(f"❌ update_user_marketing_consent failed: {e}")
        return False


def get_users_with_email(marketing_consent_only: bool = False) -> List[Dict[str, Any]]:
    """
    Get all users who have provided email.

    Args:
        marketing_consent_only: Only return users who consented to marketing

    Returns:
        List of users with email
    """
    try:
        query = (
            supabase_client.table('users')
            .select('*, subscriptions(*)')
            .not_.is_('email', 'null')
        )

        if marketing_consent_only:
            query = query.eq('marketing_consent', True)

        response = query.execute()
        return response.data or []
    except Exception as e:
        logger.error(f"❌ get_users_with_email failed: {e}")
        return []


def get_users_by_segment(segment_criteria: Dict[str, Any]) -> List[Dict[str, Any]]:
    """
    Get users matching segment criteria.

    Args:
        segment_criteria: Dict with filter conditions

    Returns:
        List of matching users
    """
    try:
        query = supabase_client.table('users').select('*, subscriptions(*)')

        # Apply criteria
        if 'plan_type' in segment_criteria:
            # Need to filter by subscription
            pass  # Complex query, handle in application

        if 'has_email' in segment_criteria and segment_criteria['has_email']:
            query = query.not_.is_('email', 'null')

        if 'marketing_consent' in segment_criteria:
            query = query.eq('marketing_consent', segment_criteria['marketing_consent'])

        if 'is_active' in segment_criteria:
            query = query.eq('is_active', segment_criteria['is_active'])

        response = query.execute()
        users = response.data or []

        # Additional filtering in application
        if 'days_since_active' in segment_criteria:
            cutoff = datetime.utcnow() - timedelta(days=segment_criteria['days_since_active'].get('$gte', 0))
            users = [u for u in users if u.get('last_active_at') and
                     datetime.fromisoformat(u['last_active_at'].replace('Z', '+00:00')) < cutoff.replace(tzinfo=None)]

        if 'days_since_signup' in segment_criteria:
            if '$lte' in segment_criteria['days_since_signup']:
                cutoff = datetime.utcnow() - timedelta(days=segment_criteria['days_since_signup']['$lte'])
                users = [u for u in users if u.get('created_at') and
                         datetime.fromisoformat(u['created_at'].replace('Z', '+00:00')) > cutoff.replace(tzinfo=None)]

        return users
    except Exception as e:
        logger.error(f"❌ get_users_by_segment failed: {e}")
        return []


# =============================================================================
# USER EVENTS & ANALYTICS
# =============================================================================

def log_user_event(
    user_id: str = None,
    telegram_id: int = None,
    event_type: str = None,
    event_category: str = 'engagement',
    event_data: Dict = None,
    source: str = None,
    medium: str = None,
    campaign: str = None
) -> bool:
    """
    Log a user event for analytics.

    Args:
        user_id: User UUID (optional)
        telegram_id: Telegram ID (optional, backup identifier)
        event_type: Type of event
        event_category: Category (acquisition, activation, engagement, retention, revenue, referral)
        event_data: Additional event data
        source: Traffic source
        medium: Marketing medium
        campaign: Campaign name

    Returns:
        True if logged successfully
    """
    try:
        data = {
            'user_id': user_id,
            'telegram_id': telegram_id,
            'event_type': event_type,
            'event_category': event_category,
            'event_data': event_data or {},
            'source': source,
            'medium': medium,
            'campaign': campaign
        }

        supabase_client.table('user_events').insert(data).execute()
        return True
    except Exception as e:
        logger.error(f"❌ log_user_event failed: {e}")
        return False


def get_user_events(
    user_id: str = None,
    event_type: str = None,
    event_category: str = None,
    days: int = 30,
    limit: int = 100
) -> List[Dict[str, Any]]:
    """Get user events for analytics."""
    try:
        cutoff = (datetime.utcnow() - timedelta(days=days)).isoformat()
        query = (
            supabase_client.table('user_events')
            .select('*')
            .gte('created_at', cutoff)
        )

        if user_id:
            query = query.eq('user_id', user_id)
        if event_type:
            query = query.eq('event_type', event_type)
        if event_category:
            query = query.eq('event_category', event_category)

        response = query.order('created_at', desc=True).limit(limit).execute()
        return response.data or []
    except Exception as e:
        logger.error(f"❌ get_user_events failed: {e}")
        return []


# =============================================================================
# STRATEGY PERFORMANCE TRACKING
# =============================================================================

def create_strategy_alert(
    stock_id: str,
    pattern_type_id: str,
    signal_type: str,
    confidence: float,
    entry_price: float,
    price_at_detection: float,
    stop_loss_price: float = None,
    target_price: float = None,
    var_95: float = None,
    robustness_score: float = None,
    pattern_detection_id: str = None
) -> Dict[str, Any]:
    """
    Create a strategy alert for performance tracking.

    Args:
        stock_id: Stock UUID
        pattern_type_id: Pattern type UUID
        signal_type: 'BUY', 'SELL', or 'HOLD'
        confidence: Confidence score 0-1
        entry_price: Suggested entry price
        price_at_detection: Price when pattern detected
        stop_loss_price: Stop loss level
        target_price: Target price
        var_95: 95% Value at Risk
        robustness_score: Monte Carlo robustness 0-1
        pattern_detection_id: Link to pattern_detections table

    Returns:
        Strategy alert record
    """
    try:
        data = {
            'stock_id': stock_id,
            'pattern_type_id': pattern_type_id,
            'pattern_detection_id': pattern_detection_id,
            'signal_type': signal_type,
            'confidence': confidence,
            'entry_price': entry_price,
            'price_at_detection': price_at_detection,
            'stop_loss_price': stop_loss_price,
            'target_price': target_price,
            'var_95': var_95,
            'robustness_score': robustness_score,
            'outcome': 'pending',
            'detected_at': datetime.utcnow().isoformat()
        }

        response = supabase_client.table('strategy_alerts').insert(data).execute()

        if response.data:
            logger.info(f"✅ Created strategy alert: {signal_type}")
            return response.data[0]

        raise Exception("Failed to create strategy alert")
    except Exception as e:
        logger.error(f"❌ create_strategy_alert failed: {e}")
        raise


def update_strategy_alert_outcome(
    alert_id: str,
    outcome: str,
    exit_price: float,
    pnl_percent: float = None,
    max_favorable_move: float = None,
    max_adverse_move: float = None
) -> bool:
    """
    Update strategy alert with outcome.

    Args:
        alert_id: Strategy alert UUID
        outcome: 'target_hit', 'stop_hit', 'expired', 'cancelled'
        exit_price: Price at exit
        pnl_percent: Profit/loss percentage
        max_favorable_move: Maximum favorable price movement
        max_adverse_move: Maximum adverse price movement

    Returns:
        True if successful
    """
    try:
        # Get alert to calculate days held
        response = supabase_client.table('strategy_alerts').select('detected_at').eq('id', alert_id).execute()
        days_held = None
        if response.data:
            detected = datetime.fromisoformat(response.data[0]['detected_at'].replace('Z', '+00:00'))
            days_held = (datetime.utcnow().replace(tzinfo=detected.tzinfo) - detected).days

        data = {
            'outcome': outcome,
            'exit_price': exit_price,
            'exit_date': datetime.utcnow().isoformat(),
            'pnl_percent': pnl_percent,
            'days_held': days_held,
            'max_favorable_move': max_favorable_move,
            'max_adverse_move': max_adverse_move,
            'updated_at': datetime.utcnow().isoformat()
        }

        supabase_client.table('strategy_alerts').update(data).eq('id', alert_id).execute()
        logger.info(f"✅ Updated strategy alert outcome: {outcome}")
        return True
    except Exception as e:
        logger.error(f"❌ update_strategy_alert_outcome failed: {e}")
        return False


def get_strategy_performance(
    pattern_type_id: str = None,
    days: int = 30
) -> Dict[str, Any]:
    """
    Get strategy performance metrics.

    Args:
        pattern_type_id: Optional filter by pattern type
        days: Number of days to analyze

    Returns:
        Performance metrics dict
    """
    try:
        cutoff = (datetime.utcnow() - timedelta(days=days)).isoformat()

        query = (
            supabase_client.table('strategy_alerts')
            .select('*')
            .gte('detected_at', cutoff)
        )

        if pattern_type_id:
            query = query.eq('pattern_type_id', pattern_type_id)

        response = query.execute()
        alerts = response.data or []

        if not alerts:
            return {'total_signals': 0, 'win_rate': None}

        # Calculate metrics
        total = len(alerts)
        buy_signals = len([a for a in alerts if a['signal_type'] == 'BUY'])
        sell_signals = len([a for a in alerts if a['signal_type'] == 'SELL'])
        targets_hit = len([a for a in alerts if a['outcome'] == 'target_hit'])
        stops_hit = len([a for a in alerts if a['outcome'] == 'stop_hit'])
        pending = len([a for a in alerts if a['outcome'] == 'pending'])

        completed = targets_hit + stops_hit
        win_rate = (targets_hit / completed * 100) if completed > 0 else None

        pnl_values = [a['pnl_percent'] for a in alerts if a['pnl_percent'] is not None]
        avg_pnl = sum(pnl_values) / len(pnl_values) if pnl_values else None

        confidence_values = [a['confidence'] for a in alerts if a['confidence'] is not None]
        avg_confidence = sum(confidence_values) / len(confidence_values) if confidence_values else None

        return {
            'period_days': days,
            'total_signals': total,
            'buy_signals': buy_signals,
            'sell_signals': sell_signals,
            'targets_hit': targets_hit,
            'stops_hit': stops_hit,
            'pending': pending,
            'win_rate': round(win_rate, 2) if win_rate else None,
            'avg_pnl_percent': round(avg_pnl, 2) if avg_pnl else None,
            'best_trade': max(pnl_values) if pnl_values else None,
            'worst_trade': min(pnl_values) if pnl_values else None,
            'avg_confidence': round(avg_confidence * 100, 2) if avg_confidence else None
        }
    except Exception as e:
        logger.error(f"❌ get_strategy_performance failed: {e}")
        return {}


def get_pending_strategy_alerts(days: int = 30) -> List[Dict[str, Any]]:
    """Get pending strategy alerts that need outcome tracking."""
    try:
        cutoff = (datetime.utcnow() - timedelta(days=days)).isoformat()
        response = (
            supabase_client.table('strategy_alerts')
            .select('*, stocks(*), pattern_types(*)')
            .eq('outcome', 'pending')
            .gte('detected_at', cutoff)
            .execute()
        )
        return response.data or []
    except Exception as e:
        logger.error(f"❌ get_pending_strategy_alerts failed: {e}")
        return []


# =============================================================================
# EMAIL CAMPAIGNS
# =============================================================================

def create_email_campaign(
    name: str,
    subject: str,
    content_html: str,
    content_text: str = None,
    segment_id: str = None,
    target_criteria: Dict = None,
    scheduled_at: datetime = None
) -> Dict[str, Any]:
    """Create a new email campaign."""
    try:
        data = {
            'name': name,
            'subject': subject,
            'content_html': content_html,
            'content_text': content_text,
            'segment_id': segment_id,
            'target_criteria': target_criteria,
            'status': 'scheduled' if scheduled_at else 'draft',
            'scheduled_at': scheduled_at.isoformat() if scheduled_at else None
        }

        response = supabase_client.table('email_campaigns').insert(data).execute()

        if response.data:
            logger.info(f"✅ Created email campaign: {name}")
            return response.data[0]

        raise Exception("Failed to create campaign")
    except Exception as e:
        logger.error(f"❌ create_email_campaign failed: {e}")
        raise


def get_email_campaigns(status: str = None, limit: int = 50) -> List[Dict[str, Any]]:
    """Get email campaigns."""
    try:
        query = supabase_client.table('email_campaigns').select('*')

        if status:
            query = query.eq('status', status)

        response = query.order('created_at', desc=True).limit(limit).execute()
        return response.data or []
    except Exception as e:
        logger.error(f"❌ get_email_campaigns failed: {e}")
        return []


def update_campaign_stats(
    campaign_id: str,
    sent: int = 0,
    delivered: int = 0,
    opened: int = 0,
    clicked: int = 0,
    bounced: int = 0
) -> bool:
    """Update campaign delivery statistics."""
    try:
        supabase_client.table('email_campaigns').update({
            'sent_count': sent,
            'delivered_count': delivered,
            'opened_count': opened,
            'clicked_count': clicked,
            'bounced_count': bounced,
            'updated_at': datetime.utcnow().isoformat()
        }).eq('id', campaign_id).execute()
        return True
    except Exception as e:
        logger.error(f"❌ update_campaign_stats failed: {e}")
        return False


# =============================================================================
# REPORTS
# =============================================================================

def create_report(
    name: str,
    report_type: str,
    config: Dict,
    schedule: str = None,
    email_recipients: List[str] = None,
    telegram_recipients: List[int] = None
) -> Dict[str, Any]:
    """Create a report configuration."""
    try:
        data = {
            'name': name,
            'report_type': report_type,
            'config': config,
            'schedule': schedule,
            'email_recipients': email_recipients or [],
            'telegram_recipients': telegram_recipients or [],
            'is_active': True
        }

        response = supabase_client.table('reports').insert(data).execute()

        if response.data:
            logger.info(f"✅ Created report: {name}")
            return response.data[0]

        raise Exception("Failed to create report")
    except Exception as e:
        logger.error(f"❌ create_report failed: {e}")
        raise


def get_reports(report_type: str = None, active_only: bool = True) -> List[Dict[str, Any]]:
    """Get report configurations."""
    try:
        query = supabase_client.table('reports').select('*')

        if report_type:
            query = query.eq('report_type', report_type)
        if active_only:
            query = query.eq('is_active', True)

        response = query.execute()
        return response.data or []
    except Exception as e:
        logger.error(f"❌ get_reports failed: {e}")
        return []


def save_report_execution(
    report_id: str,
    status: str,
    result_data: Dict = None,
    error_message: str = None
) -> Dict[str, Any]:
    """Save a report execution record."""
    try:
        data = {
            'report_id': report_id,
            'status': status,
            'result_data': result_data,
            'error_message': error_message,
            'completed_at': datetime.utcnow().isoformat() if status in ['completed', 'failed'] else None
        }

        response = supabase_client.table('report_executions').insert(data).execute()

        if response.data:
            return response.data[0]

        raise Exception("Failed to save report execution")
    except Exception as e:
        logger.error(f"❌ save_report_execution failed: {e}")
        raise


# =============================================================================
# MARKETING METRICS
# =============================================================================

def get_marketing_metrics(days: int = 30) -> Dict[str, Any]:
    """
    Get comprehensive marketing metrics.

    Returns:
        Dict with acquisition, engagement, and conversion metrics
    """
    try:
        cutoff = (datetime.utcnow() - timedelta(days=days)).isoformat()

        # User acquisition
        new_users = supabase_client.table('users').select('id', count='exact').gte('created_at', cutoff).execute()

        # Users with email
        with_email = supabase_client.table('users').select('id', count='exact').not_.is_('email', 'null').execute()

        # Marketing consent
        consent = supabase_client.table('users').select('id', count='exact').eq('marketing_consent', True).execute()

        # Active users (last 7 days)
        active_cutoff = (datetime.utcnow() - timedelta(days=7)).isoformat()
        active = supabase_client.table('users').select('id', count='exact').gte('last_active_at', active_cutoff).execute()

        # Total users
        total = supabase_client.table('users').select('id', count='exact').execute()

        # Conversions to paid
        conversions = supabase_client.table('subscriptions').select('id', count='exact').neq('plan_type', 'free').gte('created_at', cutoff).execute()

        return {
            'period_days': days,
            'total_users': total.count or 0,
            'new_users': new_users.count or 0,
            'users_with_email': with_email.count or 0,
            'email_rate': round((with_email.count or 0) / (total.count or 1) * 100, 1),
            'marketing_consent': consent.count or 0,
            'consent_rate': round((consent.count or 0) / (total.count or 1) * 100, 1),
            'active_users_7d': active.count or 0,
            'activity_rate': round((active.count or 0) / (total.count or 1) * 100, 1),
            'conversions': conversions.count or 0,
            'conversion_rate': round((conversions.count or 0) / (new_users.count or 1) * 100, 1)
        }
    except Exception as e:
        logger.error(f"❌ get_marketing_metrics failed: {e}")
        return {}


def get_funnel_metrics(funnel_id: str = None) -> Dict[str, Any]:
    """Get conversion funnel metrics."""
    try:
        # Get funnel definition
        if funnel_id:
            funnel_response = supabase_client.table('conversion_funnels').select('*').eq('id', funnel_id).execute()
        else:
            funnel_response = supabase_client.table('conversion_funnels').select('*').eq('name', 'main_conversion').execute()

        if not funnel_response.data:
            return {}

        funnel = funnel_response.data[0]
        steps = funnel.get('steps', [])

        # Count users at each step
        progress_response = supabase_client.table('funnel_user_progress').select('current_step', count='exact').eq('funnel_id', funnel['id']).execute()

        step_counts = {}
        for i, step in enumerate(steps):
            count_response = supabase_client.table('funnel_user_progress').select('id', count='exact').eq('funnel_id', funnel['id']).gte('current_step', i + 1).execute()
            step_counts[step['name']] = count_response.count or 0

        return {
            'funnel_name': funnel['name'],
            'steps': steps,
            'step_counts': step_counts
        }
    except Exception as e:
        logger.error(f"❌ get_funnel_metrics failed: {e}")
        return {}
