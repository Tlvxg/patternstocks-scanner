"""
Subscription Service

Manages user subscriptions, expiry checks, and renewal reminders.
"""

import logging
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(__file__))))

from database.client import (
    get_active_subscription,
    get_expiring_subscriptions,
    expire_subscription,
    get_user_by_id,
    log_system_event,
    supabase_client,
)

logger = logging.getLogger(__name__)


class SubscriptionService:
    """
    Service for managing subscriptions.

    Handles:
    - Subscription status checks
    - Expiry processing
    - Renewal reminders
    - Plan upgrades/downgrades
    """

    def __init__(self):
        """Initialize subscription service."""
        pass

    def check_subscription_status(self, user_id: str) -> Dict[str, Any]:
        """
        Get comprehensive subscription status for a user.

        Args:
            user_id: User UUID

        Returns:
            Dict with status information
        """
        try:
            subscription = get_active_subscription(user_id)

            if not subscription:
                return {
                    'is_active': False,
                    'plan': 'free',
                    'expires_at': None,
                    'days_remaining': None,
                    'is_expiring_soon': False,
                    'auto_renew': False
                }

            expires_at = subscription.get('expires_at')
            if expires_at:
                if isinstance(expires_at, str):
                    expires_at = datetime.fromisoformat(expires_at.replace('Z', '+00:00'))

                now = datetime.utcnow()
                if expires_at.tzinfo:
                    now = now.replace(tzinfo=expires_at.tzinfo)

                days_remaining = (expires_at - now).days
                is_expiring_soon = days_remaining <= 7
            else:
                days_remaining = None
                is_expiring_soon = False

            return {
                'is_active': True,
                'plan': subscription.get('plan_type', 'premium'),
                'expires_at': expires_at.isoformat() if expires_at else None,
                'days_remaining': days_remaining,
                'is_expiring_soon': is_expiring_soon,
                'auto_renew': subscription.get('auto_renew', False),
                'subscription_id': subscription.get('id'),
                'started_at': subscription.get('started_at')
            }

        except Exception as e:
            logger.error(f"Error checking subscription status: {e}")
            return {
                'is_active': False,
                'plan': 'free',
                'error': str(e)
            }

    def process_expired_subscriptions(self) -> Dict[str, int]:
        """
        Process all expired subscriptions.

        Checks for subscriptions past their expiry date
        and marks them as expired.

        Returns:
            Dict with counts of processed subscriptions
        """
        stats = {
            'checked': 0,
            'expired': 0,
            'errors': 0
        }

        try:
            # Query subscriptions that need expiry check
            now = datetime.utcnow().isoformat()
            response = (
                supabase_client.table('subscriptions')
                .select('*')
                .eq('status', 'active')
                .lt('expires_at', now)
                .execute()
            )

            subscriptions = response.data or []
            stats['checked'] = len(subscriptions)

            for sub in subscriptions:
                try:
                    expire_subscription(sub['id'])
                    stats['expired'] += 1

                    # Log the expiry
                    log_system_event(
                        level='INFO',
                        component='subscription',
                        message=f"Subscription expired: {sub['id']}",
                        metadata={
                            'subscription_id': sub['id'],
                            'user_id': sub.get('user_id'),
                            'plan': sub.get('plan_type')
                        }
                    )

                except Exception as e:
                    logger.error(f"Failed to expire subscription {sub['id']}: {e}")
                    stats['errors'] += 1

            logger.info(f"Processed expired subscriptions: {stats}")
            return stats

        except Exception as e:
            logger.error(f"Error processing expired subscriptions: {e}")
            return stats

    def get_users_needing_renewal_reminder(
        self,
        days_before_expiry: int = 3
    ) -> List[Dict[str, Any]]:
        """
        Get users who should receive renewal reminders.

        Args:
            days_before_expiry: Send reminder this many days before expiry

        Returns:
            List of subscriptions with user info
        """
        try:
            subscriptions = get_expiring_subscriptions(days=days_before_expiry)

            # Filter to only those who haven't been reminded recently
            # (Could add a 'last_reminder_sent' column to track this)
            return subscriptions

        except Exception as e:
            logger.error(f"Error getting renewal reminders: {e}")
            return []

    def calculate_proration(
        self,
        current_plan: str,
        new_plan: str,
        days_remaining: int
    ) -> Dict[str, Any]:
        """
        Calculate proration for plan upgrade/downgrade.

        Args:
            current_plan: Current plan type
            new_plan: New plan type
            days_remaining: Days remaining on current plan

        Returns:
            Dict with proration details
        """
        # Plan prices (SAR per month)
        prices = {
            'free': 0,
            'premium': 99,
            'pro': 199
        }

        current_price = prices.get(current_plan, 0)
        new_price = prices.get(new_plan, 0)

        # Calculate daily rates
        current_daily = current_price / 30
        new_daily = new_price / 30

        # Calculate credit and charge
        credit = current_daily * days_remaining
        new_charge = new_daily * days_remaining
        proration = new_charge - credit

        return {
            'current_plan': current_plan,
            'new_plan': new_plan,
            'days_remaining': days_remaining,
            'credit': round(credit, 2),
            'charge': round(new_charge, 2),
            'proration_amount': round(proration, 2),
            'is_upgrade': new_price > current_price
        }

    def get_subscription_metrics(self) -> Dict[str, Any]:
        """
        Get subscription metrics for reporting.

        Returns:
            Dict with various metrics
        """
        try:
            # Count by status
            response = supabase_client.table('subscriptions').select('status').execute()
            subscriptions = response.data or []

            status_counts = {}
            for sub in subscriptions:
                status = sub.get('status', 'unknown')
                status_counts[status] = status_counts.get(status, 0) + 1

            # Count by plan
            active_response = (
                supabase_client.table('subscriptions')
                .select('plan_type')
                .eq('status', 'active')
                .execute()
            )
            active_subs = active_response.data or []

            plan_counts = {}
            for sub in active_subs:
                plan = sub.get('plan_type', 'unknown')
                plan_counts[plan] = plan_counts.get(plan, 0) + 1

            # Get churn (expired in last 30 days)
            thirty_days_ago = (datetime.utcnow() - timedelta(days=30)).isoformat()
            churn_response = (
                supabase_client.table('subscriptions')
                .select('id', count='exact')
                .eq('status', 'expired')
                .gte('updated_at', thirty_days_ago)
                .execute()
            )

            return {
                'by_status': status_counts,
                'by_plan': plan_counts,
                'total_active': status_counts.get('active', 0),
                'monthly_churn': churn_response.count or 0,
                'churn_rate': (
                    (churn_response.count or 0) /
                    max(status_counts.get('active', 1), 1) * 100
                )
            }

        except Exception as e:
            logger.error(f"Error getting subscription metrics: {e}")
            return {}


# Singleton instance
_subscription_service = None


def get_subscription_service() -> SubscriptionService:
    """Get singleton SubscriptionService instance."""
    global _subscription_service
    if _subscription_service is None:
        _subscription_service = SubscriptionService()
    return _subscription_service
