"""
Onboarding Handlers - Email Collection & User Setup

Implements multi-step onboarding flow:
1. Welcome message
2. Email collection (with validation)
3. Marketing consent
4. First stock recommendation
"""

import logging
import re
from typing import Optional

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardMarkup, KeyboardButton, ReplyKeyboardRemove
from telegram.ext import (
    ContextTypes,
    ConversationHandler,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    filters,
)

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(__file__))))

from database.client import (
    get_or_create_user,
    get_user_by_telegram_id,
    update_user_email,
    update_user_marketing_consent,
    log_user_event,
)

logger = logging.getLogger(__name__)

# Conversation states
ASKING_EMAIL, CONFIRMING_EMAIL, ASKING_CONSENT, ASKING_PHONE = range(4)

# Email validation regex
EMAIL_REGEX = re.compile(r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$')


def validate_email(email: str) -> bool:
    """Validate email format."""
    return bool(EMAIL_REGEX.match(email.strip().lower()))


async def start_command_with_onboarding(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """
    Enhanced /start command that initiates onboarding flow.

    Returns conversation state for email collection.
    """
    user = update.effective_user

    try:
        # Register or get existing user
        db_user = get_or_create_user(
            telegram_id=user.id,
            username=user.username,
            first_name=user.first_name,
            last_name=user.last_name
        )

        if not db_user:
            await update.message.reply_text(
                "Sorry, there was an error registering you. Please try again later."
            )
            return ConversationHandler.END

        # Log registration event
        log_user_event(
            user_id=db_user['id'],
            telegram_id=user.id,
            event_type='registration',
            event_category='acquisition',
            event_data={'username': user.username, 'source': 'telegram'}
        )

        logger.info(f"User registered/retrieved: {user.id} (@{user.username})")

        # Check if user already has email
        if db_user.get('email') and db_user.get('email_verified'):
            # Existing user with email - show regular welcome
            await update.message.reply_text(
                f"Welcome back, {user.first_name}! \n\n"
                "Use /help to see all available commands.",
                parse_mode='Markdown'
            )
            return ConversationHandler.END

        # New user or no email - start onboarding
        welcome_message = f"""
🚀 *Welcome to PatternStocks*, {user.first_name}!

I detect profitable chart patterns in US stocks using advanced technical analysis and Monte Carlo validation.

📊 *What You Get:*
• 14 validated pattern strategies
• 4 daily scans during market hours
• Risk metrics (VaR) with each alert
• High-confidence signals only (>68% win rate)

💎 *Plans:*
• *Free*: 5 alerts/month
• *Premium*: Unlimited alerts

📧 To get the best experience, would you like to add your email?
"""

        keyboard = InlineKeyboardMarkup([
            [InlineKeyboardButton("📧 Add Email", callback_data="email_yes")],
            [InlineKeyboardButton("⏭️ Skip", callback_data="email_skip")],
        ])

        await update.message.reply_text(
            welcome_message,
            parse_mode='Markdown',
            reply_markup=keyboard
        )

        return ASKING_EMAIL

    except Exception as e:
        logger.error(f"Error in start_command_with_onboarding: {e}")
        await update.message.reply_text(
            "Sorry, something went wrong. Please try again later."
        )
        return ConversationHandler.END


async def email_decision_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Handle user's decision about providing email."""
    query = update.callback_query
    await query.answer()

    user = update.effective_user

    if query.data == "email_yes":
        await query.edit_message_text(
            "📧 *Enter Your Email*\n\nPlease type your email address:",
            parse_mode='Markdown'
        )
        return CONFIRMING_EMAIL

    elif query.data == "email_skip":
        # Update user status
        db_user = get_user_by_telegram_id(user.id)
        if db_user:
            from database.client import supabase_client
            try:
                supabase_client.table('users').update({
                    'email_collection_status': 'skipped'
                }).eq('id', db_user['id']).execute()

                log_user_event(
                    user_id=db_user['id'],
                    telegram_id=user.id,
                    event_type='email_skipped',
                    event_category='activation',
                    event_data={}
                )
            except Exception as e:
                logger.error(f"Error updating email status: {e}")

        await query.edit_message_text(
            "✅ *You're All Set!*\n\n"
            "📌 *Quick Start:*\n"
            "• /watch AAPL TSLA - Add stocks to watchlist\n"
            "• /alerts - View your alerts\n"
            "• /help - See all commands\n\n"
            "💡 You can add your email anytime in /settings",
            parse_mode='Markdown'
        )
        return ConversationHandler.END

    return ASKING_EMAIL


async def receive_email(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Process email input from user."""
    user = update.effective_user
    email = update.message.text.strip().lower()

    # Validate email format
    if not validate_email(email):
        await update.message.reply_text(
            "❌ *Invalid Email Format*\n\n"
            "Please enter a valid email address.\n"
            "Example: `yourname@email.com`\n\n"
            "Or send /skip to skip this step.",
            parse_mode='Markdown'
        )
        return CONFIRMING_EMAIL

    # Store email temporarily for confirmation
    context.user_data['pending_email'] = email

    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton("✅ Confirm", callback_data="email_confirm")],
        [InlineKeyboardButton("✏️ Re-enter", callback_data="email_retry")],
    ])

    await update.message.reply_text(
        f"📧 *Confirm Your Email*\n\n`{email}`\n\nIs this correct?",
        parse_mode='Markdown',
        reply_markup=keyboard
    )

    return ASKING_CONSENT


async def email_confirmation_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Handle email confirmation."""
    query = update.callback_query
    await query.answer()

    user = update.effective_user

    if query.data == "email_confirm":
        email = context.user_data.get('pending_email')

        if not email:
            await query.edit_message_text(
                "Something went wrong. Please use /start to try again."
            )
            return ConversationHandler.END

        # Save email to database
        db_user = get_user_by_telegram_id(user.id)
        if db_user:
            success = update_user_email(db_user['id'], email)

            if success:
                log_user_event(
                    user_id=db_user['id'],
                    telegram_id=user.id,
                    event_type='email_provided',
                    event_category='activation',
                    event_data={'email': email}
                )

        # Ask for marketing consent
        keyboard = InlineKeyboardMarkup([
            [InlineKeyboardButton("✅ Yes, send updates", callback_data="consent_yes")],
            [InlineKeyboardButton("📊 Alerts only", callback_data="consent_no")],
        ])

        await query.edit_message_text(
            "✅ *Email Saved!*\n\n"
            "Would you like to receive:\n"
            "• Weekly market insights\n"
            "• Strategy performance reports\n"
            "• Exclusive tips & offers\n\n"
            "_You can unsubscribe anytime._",
            parse_mode='Markdown',
            reply_markup=keyboard
        )

        return ASKING_CONSENT

    elif query.data == "email_retry":
        await query.edit_message_text(
            "Please type your email address again:"
        )
        return CONFIRMING_EMAIL

    return ASKING_CONSENT


async def consent_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Handle marketing consent response."""
    query = update.callback_query
    await query.answer()

    user = update.effective_user
    consent = query.data == "consent_yes"

    # Save consent to database
    db_user = get_user_by_telegram_id(user.id)
    if db_user:
        update_user_marketing_consent(db_user['id'], consent)

        log_user_event(
            user_id=db_user['id'],
            telegram_id=user.id,
            event_type='marketing_consent_set',
            event_category='activation',
            event_data={'consent': consent}
        )

    # Clear pending data
    context.user_data.pop('pending_email', None)

    # Show completion message
    if consent:
        message = (
            "🎉 *You're All Set!*\n\n"
            "📌 *Quick Start Guide:*\n"
            "1️⃣ `/watch AAPL TSLA NVDA` - Track stocks\n"
            "2️⃣ `/alerts` - View detected patterns\n"
            "3️⃣ `/subscribe` - Unlock unlimited alerts\n\n"
            "📬 You'll receive market insights & tips!\n\n"
            "Happy trading! 📈"
        )
    else:
        message = (
            "✅ *You're All Set!*\n\n"
            "📌 *Quick Start Guide:*\n"
            "1️⃣ `/watch AAPL TSLA NVDA` - Track stocks\n"
            "2️⃣ `/alerts` - View detected patterns\n"
            "3️⃣ `/subscribe` - Unlock unlimited alerts\n\n"
            "Happy trading! 📈"
        )

    await query.edit_message_text(
        message,
        parse_mode='Markdown'
    )

    return ConversationHandler.END


async def skip_email_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Handle /skip command during email collection."""
    user = update.effective_user

    db_user = get_user_by_telegram_id(user.id)
    if db_user:
        from database.client import supabase_client
        try:
            supabase_client.table('users').update({
                'email_collection_status': 'skipped'
            }).eq('id', db_user['id']).execute()
        except Exception as e:
            logger.error(f"Error updating email status: {e}")

    await update.message.reply_text(
        "✅ *No Problem!*\n\n"
        "📌 *Quick Start:*\n"
        "• `/watch AAPL TSLA` - Track stocks\n"
        "• `/alerts` - View alerts\n"
        "• `/help` - All commands\n\n"
        "💡 Add email anytime in /settings",
        parse_mode='Markdown'
    )

    return ConversationHandler.END


async def cancel_onboarding(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Cancel onboarding conversation."""
    await update.message.reply_text(
        "Onboarding cancelled. Use /start to begin again."
    )
    context.user_data.clear()
    return ConversationHandler.END


async def request_email_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    /request_email - Ask existing users to provide email.
    Can be triggered from settings or as a reminder.
    """
    user = update.effective_user

    db_user = get_user_by_telegram_id(user.id)
    if not db_user:
        await update.message.reply_text("Please use /start first to register.")
        return

    if db_user.get('email'):
        await update.message.reply_text(
            f"You already have an email registered: {db_user['email']}\n\n"
            "Use /settings to update it."
        )
        return

    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton("Provide Email", callback_data="email_yes")],
        [InlineKeyboardButton("Not Now", callback_data="email_skip")],
    ])

    await update.message.reply_text(
        "*Add Your Email*\n\n"
        "Benefits of adding your email:\n"
        "- Receive weekly performance reports\n"
        "- Get notified about new features\n"
        "- Account recovery option\n"
        "- Exclusive trading insights",
        parse_mode='Markdown',
        reply_markup=keyboard
    )


async def collect_phone_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    /phone - Collect phone number (optional).
    Uses Telegram's built-in contact sharing.
    """
    user = update.effective_user

    db_user = get_user_by_telegram_id(user.id)
    if not db_user:
        await update.message.reply_text("Please use /start first to register.")
        return

    keyboard = ReplyKeyboardMarkup(
        [[KeyboardButton("Share Phone Number", request_contact=True)]],
        one_time_keyboard=True,
        resize_keyboard=True
    )

    await update.message.reply_text(
        "*Share Your Phone Number*\n\n"
        "This is optional and will only be used for:\n"
        "- SMS alerts for critical patterns\n"
        "- Account security\n\n"
        "Tap the button below or send /skip to skip.",
        parse_mode='Markdown',
        reply_markup=keyboard
    )


async def receive_contact(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Process shared contact (phone number)."""
    user = update.effective_user
    contact = update.message.contact

    if contact.user_id != user.id:
        await update.message.reply_text(
            "Please share your own phone number.",
            reply_markup=ReplyKeyboardRemove()
        )
        return

    phone = contact.phone_number

    db_user = get_user_by_telegram_id(user.id)
    if db_user:
        from database.client import supabase_client
        supabase_client.table('users').update({
            'phone': phone,
            'phone_verified': True
        }).eq('id', db_user['id']).execute()

        log_user_event(
            user_id=db_user['id'],
            telegram_id=user.id,
            event_type='phone_provided',
            event_category='activation',
            event_data={'phone_prefix': phone[:4] + '***'}
        )

    await update.message.reply_text(
        "Phone number saved!\n\n"
        "You can now receive SMS alerts for critical patterns.",
        reply_markup=ReplyKeyboardRemove()
    )


def get_onboarding_conversation_handler() -> ConversationHandler:
    """
    Create conversation handler for onboarding flow.

    Returns:
        ConversationHandler for registration with email collection
    """
    return ConversationHandler(
        entry_points=[
            CommandHandler("start", start_command_with_onboarding),
            CommandHandler("request_email", request_email_command),
        ],
        states={
            ASKING_EMAIL: [
                CallbackQueryHandler(email_decision_callback, pattern=r'^email_'),
            ],
            CONFIRMING_EMAIL: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, receive_email),
                CommandHandler("skip", skip_email_command),
            ],
            ASKING_CONSENT: [
                CallbackQueryHandler(email_confirmation_callback, pattern=r'^email_'),
                CallbackQueryHandler(consent_callback, pattern=r'^consent_'),
            ],
        },
        fallbacks=[
            CommandHandler("cancel", cancel_onboarding),
            CommandHandler("skip", skip_email_command),
        ],
        name="onboarding_conversation",
        persistent=False,
    )
