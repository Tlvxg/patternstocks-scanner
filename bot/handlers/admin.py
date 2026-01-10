"""
Admin Handlers for Telegram Bot

Provides administrative commands for bot management.
All commands are restricted to admin users only.
"""

import logging
import os
from datetime import datetime

from telegram import Update
from telegram.ext import ContextTypes

import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(__file__))))

from database.client import (
    get_user_by_telegram_id,
    get_user_by_id,
    create_subscription,
    get_subscription_stats,
    get_alert_stats,
    get_system_logs,
    get_users_with_notifications_enabled,
    log_system_event,
)

logger = logging.getLogger(__name__)


def get_admin_ids() -> list:
    """Get list of admin Telegram IDs."""
    admin_ids = os.getenv('ADMIN_CHAT_IDS', os.getenv('ADMIN_CHAT_ID', ''))
    if not admin_ids:
        return []
    return [int(x.strip()) for x in admin_ids.split(',') if x.strip().isdigit()]


def is_admin(telegram_id: int) -> bool:
    """Check if user is an admin."""
    return telegram_id in get_admin_ids()


async def admin_stats_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Handle /admin_stats command - Show system statistics.

    Admin only.
    """
    user = update.effective_user

    if not is_admin(user.id):
        await update.message.reply_text(
            "🔒 *Access Denied*\n\nThis command is restricted to administrators.",
            parse_mode='Markdown'
        )
        return

    try:
        # Get subscription stats
        sub_stats = get_subscription_stats()

        # Get alert stats
        alert_stats = get_alert_stats(days=30)

        # Get recent errors
        recent_errors = get_system_logs(level='ERROR', hours=24, limit=5)

        # Build stats message
        message = "📊 *Admin Statistics*\n\n"

        message += "💎 *Subscriptions:*\n"
        message += f"  • Active: {sub_stats.get('active_subscriptions', 0)}\n"
        message += f"  • Total Users: {sub_stats.get('total_users', 0)}\n"
        message += f"  • Revenue: {sub_stats.get('total_revenue', 0):.0f} SAR\n"
        message += f"  • Conversion: {sub_stats.get('conversion_rate', 0):.1f}%\n\n"

        message += "📈 *Alerts (30 days):*\n"
        message += f"  • Total: {alert_stats.get('total_alerts', 0)}\n"
        message += f"  • Sent: {alert_stats.get('sent', 0)}\n"
        message += f"  • Pending: {alert_stats.get('pending', 0)}\n\n"

        if recent_errors:
            message += "⚠️ *Recent Errors (24h):*\n"
            for error in recent_errors[:3]:
                component = error.get('component', 'unknown')
                msg = error.get('message', 'No message')[:50]
                message += f"  • [{component}] {msg}...\n"
        else:
            message += "✅ _No errors in last 24 hours_\n"

        await update.message.reply_text(
            message,
            parse_mode='Markdown'
        )

        log_system_event(
            level='INFO',
            component='admin',
            message='Admin stats viewed',
            metadata={'admin_id': user.id}
        )

    except Exception as e:
        logger.error(f"Error in admin_stats: {e}", exc_info=True)
        await update.message.reply_text(
            f"❌ *Error*\n\nFailed to retrieve stats: {str(e)[:200]}",
            parse_mode='Markdown'
        )


async def admin_activate_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Handle /admin_activate command - Manually activate subscription.

    Usage: /admin_activate <user_id_or_telegram_id> [plan_type] [days]

    Admin only.
    """
    user = update.effective_user

    if not is_admin(user.id):
        await update.message.reply_text(
            "🔒 *Access Denied*\n\nThis command is restricted to administrators.",
            parse_mode='Markdown'
        )
        return

    try:
        args = context.args

        if not args:
            await update.message.reply_text(
                "⚙️ *Admin Activate Subscription*\n\n"
                "📝 Usage: `/admin_activate <user_id> [plan] [days]`\n\n"
                "💡 *Examples:*\n"
                "• `/admin_activate 123456789`\n"
                "• `/admin_activate 123456789 premium 30`\n"
                "• `/admin_activate 123456789 trial 7`",
                parse_mode='Markdown'
            )
            return

        # Parse arguments
        user_identifier = args[0]
        plan_type = args[1] if len(args) > 1 else 'premium'
        duration_days = int(args[2]) if len(args) > 2 else 30

        # Validate plan - Only free, premium, or trial
        if plan_type not in ['free', 'premium', 'trial']:
            await update.message.reply_text(
                "❌ *Invalid Plan*\n\nUse: `free`, `premium`, or `trial`",
                parse_mode='Markdown'
            )
            return

        # Find user
        target_user = None

        # Try as telegram_id first
        if user_identifier.isdigit():
            target_user = get_user_by_telegram_id(int(user_identifier))

        # Try as UUID
        if not target_user:
            target_user = get_user_by_id(user_identifier)

        if not target_user:
            await update.message.reply_text(
                f"❌ *User Not Found*\n\nUser ID: `{user_identifier}`",
                parse_mode='Markdown'
            )
            return

        # Create subscription
        subscription = create_subscription(
            user_id=target_user['id'],
            plan_type=plan_type,
            duration_days=duration_days,
        )

        await update.message.reply_text(
            f"✅ *Subscription Activated!*\n\n"
            f"👤 User: {target_user.get('telegram_username') or target_user['telegram_id']}\n"
            f"💎 Plan: {plan_type.title()}\n"
            f"⏱️ Duration: {duration_days} days\n"
            f"📅 Expires: {subscription.get('expires_at', 'N/A')[:10]}",
            parse_mode='Markdown'
        )

        log_system_event(
            level='INFO',
            component='admin',
            message=f'Admin activated subscription',
            metadata={
                'admin_id': user.id,
                'target_user': target_user['id'],
                'plan': plan_type,
                'days': duration_days
            }
        )

    except Exception as e:
        logger.error(f"Error in admin_activate: {e}", exc_info=True)
        await update.message.reply_text(
            f"❌ *Error*\n\n{str(e)[:300]}",
            parse_mode='Markdown'
        )


async def admin_broadcast_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Handle /admin_broadcast command - Send message to all users.

    Usage: /admin_broadcast <message>

    Admin only.
    """
    user = update.effective_user

    if not is_admin(user.id):
        await update.message.reply_text(
            "🔒 *Access Denied*\n\nThis command is restricted to administrators.",
            parse_mode='Markdown'
        )
        return

    try:
        # Get message text
        if not context.args:
            await update.message.reply_text(
                "📢 *Admin Broadcast*\n\n"
                "📝 Usage: `/admin_broadcast <message>`\n\n"
                "💡 *Example:*\n"
                "`/admin_broadcast New patterns added! Check /patterns`",
                parse_mode='Markdown'
            )
            return

        broadcast_message = ' '.join(context.args)

        # Get all users with notifications enabled
        users = get_users_with_notifications_enabled()

        if not users:
            await update.message.reply_text(
                "📭 *No Recipients*\n\nNo users have notifications enabled.",
                parse_mode='Markdown'
            )
            return

        # Confirm before sending
        await update.message.reply_text(
            f"📢 *Broadcast Preview*\n\n"
            f"👥 Recipients: {len(users)} users\n\n"
            f"📝 Message:\n\"{broadcast_message}\"\n\n"
            f"⚠️ Send `/admin_broadcast_confirm` to proceed.",
            parse_mode='Markdown'
        )

        # Store broadcast data in context
        context.user_data['pending_broadcast'] = {
            'message': broadcast_message,
            'users': users,
            'admin_id': user.id
        }

    except Exception as e:
        logger.error(f"Error in admin_broadcast: {e}", exc_info=True)
        await update.message.reply_text(
            f"❌ *Error*\n\n{str(e)[:300]}",
            parse_mode='Markdown'
        )


async def admin_broadcast_confirm(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Execute pending broadcast."""
    user = update.effective_user

    if not is_admin(user.id):
        await update.message.reply_text(
            "🔒 *Access Denied*\n\nThis command is restricted to administrators.",
            parse_mode='Markdown'
        )
        return

    try:
        pending = context.user_data.get('pending_broadcast')
        if not pending:
            await update.message.reply_text(
                "📭 *No Pending Broadcast*\n\n"
                "Use /admin_broadcast first to prepare a broadcast.",
                parse_mode='Markdown'
            )
            return

        broadcast_message = pending['message']
        users = pending['users']

        sent_count = 0
        failed_count = 0

        await update.message.reply_text(
            f"📢 *Broadcasting...*\n\n👥 Sending to {len(users)} users...",
            parse_mode='Markdown'
        )

        for db_user in users:
            try:
                telegram_id = db_user.get('telegram_id')
                if telegram_id:
                    await context.bot.send_message(
                        chat_id=telegram_id,
                        text=f"📢 *Announcement*\n\n{broadcast_message}",
                        parse_mode='Markdown'
                    )
                    sent_count += 1
            except Exception as e:
                logger.warning(f"Failed to send to {telegram_id}: {e}")
                failed_count += 1

        # Clear pending broadcast
        context.user_data.pop('pending_broadcast', None)

        await update.message.reply_text(
            f"✅ *Broadcast Complete!*\n\n"
            f"📤 Sent: {sent_count}\n"
            f"❌ Failed: {failed_count}",
            parse_mode='Markdown'
        )

        log_system_event(
            level='INFO',
            component='admin',
            message='Admin broadcast sent',
            metadata={
                'admin_id': user.id,
                'sent': sent_count,
                'failed': failed_count,
                'message': broadcast_message[:100]
            }
        )

    except Exception as e:
        logger.error(f"Error in admin_broadcast_confirm: {e}", exc_info=True)
        await update.message.reply_text(
            f"❌ *Broadcast Failed*\n\n{str(e)[:300]}",
            parse_mode='Markdown'
        )


async def send_admin_notification(
    context: ContextTypes.DEFAULT_TYPE,
    message: str,
    level: str = 'INFO'
) -> None:
    """
    Send notification to admin chat.

    Args:
        context: Telegram context
        message: Message to send
        level: Log level (INFO, WARN, ERROR)
    """
    admin_ids = get_admin_ids()

    if not admin_ids:
        logger.warning("No admin IDs configured for notifications")
        return

    # Add prefix based on level
    prefix = {
        'INFO': '',
        'WARN': '⚠️ ',
        'ERROR': '❌ ',
        'CRITICAL': '🚨 '
    }.get(level, '')

    for admin_id in admin_ids:
        try:
            await context.bot.send_message(
                chat_id=admin_id,
                text=f"{prefix}{message}",
                parse_mode='Markdown'
            )
        except Exception as e:
            logger.error(f"Failed to notify admin {admin_id}: {e}")


async def admin_users_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Handle /admin_users command - Show user list with emails.

    Usage: /admin_users [limit]

    Admin only.
    """
    user = update.effective_user

    if not is_admin(user.id):
        await update.message.reply_text(
            "🔒 *Access Denied*\n\nThis command is restricted to administrators.",
            parse_mode='Markdown'
        )
        return

    try:
        from database.client import supabase_client

        limit = int(context.args[0]) if context.args else 20

        # Get recent users with email info
        response = supabase_client.table('users').select(
            'id, telegram_id, telegram_username, first_name, email, email_collection_status, created_at'
        ).order('created_at', desc=True).limit(limit).execute()

        users = response.data or []

        if not users:
            await update.message.reply_text("📭 No users found.")
            return

        # Count stats
        total_with_email = sum(1 for u in users if u.get('email'))

        message = f"👥 *Recent Users* ({len(users)} shown)\n\n"
        message += f"📧 With email: {total_with_email}/{len(users)}\n\n"

        for i, u in enumerate(users[:10], 1):  # Show first 10 in detail
            username = u.get('telegram_username') or u.get('first_name') or 'Unknown'
            email = u.get('email') or '❌ None'
            status = u.get('email_collection_status', 'not_asked')

            message += f"{i}. @{username}\n"
            message += f"   📧 {email}\n"
            message += f"   📊 Status: {status}\n\n"

        await update.message.reply_text(message, parse_mode='Markdown')

    except Exception as e:
        logger.error(f"Error in admin_users: {e}", exc_info=True)
        await update.message.reply_text(
            f"❌ *Error*\n\n{str(e)[:300]}",
            parse_mode='Markdown'
        )


async def send_daily_summary(context: ContextTypes.DEFAULT_TYPE) -> None:
    """Send daily summary to admins."""
    try:
        # Get stats
        sub_stats = get_subscription_stats()
        alert_stats = get_alert_stats(days=1)

        # Build summary
        today = datetime.utcnow().strftime('%Y-%m-%d')
        summary = f"*Daily Summary - {today}*\n\n"

        summary += f"*Users:* {sub_stats.get('total_users', 0)}\n"
        summary += f"*Active Subs:* {sub_stats.get('active_subscriptions', 0)}\n"
        summary += f"*Alerts Today:* {alert_stats.get('total_alerts', 0)}\n"
        summary += f"*Revenue:* {sub_stats.get('total_revenue', 0):.0f} SAR\n"

        # Check for errors
        errors = get_system_logs(level='ERROR', hours=24)
        if errors:
            summary += f"\n⚠️ {len(errors)} errors in last 24h"

        await send_admin_notification(context, summary)

        log_system_event(
            level='INFO',
            component='admin',
            message='Daily summary sent'
        )

    except Exception as e:
        logger.error(f"Failed to send daily summary: {e}")
