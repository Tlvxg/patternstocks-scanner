"""
Alert Notifiers - Send notifications via Telegram and Email

Supports:
- Telegram Bot API
- Email via SMTP
"""

import logging
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from typing import List
from datetime import datetime

import requests

import config

logger = logging.getLogger(__name__)


class TelegramNotifier:
    """
    Send alerts via Telegram Bot.

    Setup:
    1. Message @BotFather on Telegram
    2. Send /newbot and follow prompts
    3. Copy the bot token
    4. Start a chat with your bot
    5. Get chat ID via: curl https://api.telegram.org/bot<TOKEN>/getUpdates
    6. Set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID in .env
    """

    def __init__(self, bot_token: str = None, chat_id: str = None):
        """
        Initialize Telegram notifier.

        Args:
            bot_token: Telegram bot token (default: from config)
            chat_id: Chat ID to send messages to (default: from config)
        """
        self.bot_token = bot_token or config.TELEGRAM_BOT_TOKEN
        self.chat_id = chat_id or config.TELEGRAM_CHAT_ID
        self.api_url = f"https://api.telegram.org/bot{self.bot_token}"

        if not self.bot_token or not self.chat_id:
            logger.warning("Telegram not configured: missing bot_token or chat_id")

    def is_configured(self) -> bool:
        """Check if Telegram is properly configured."""
        return bool(self.bot_token and self.chat_id)

    def send(self, alerts: List) -> bool:
        """
        Send alerts via Telegram.

        Args:
            alerts: List of Alert objects

        Returns:
            True if sent successfully
        """
        if not self.is_configured():
            logger.warning("Telegram not configured, skipping")
            return False

        if not alerts:
            return True

        message = self._format_message(alerts)

        try:
            response = requests.post(
                f"{self.api_url}/sendMessage",
                json={
                    "chat_id": self.chat_id,
                    "text": message,
                    "parse_mode": "Markdown"
                },
                timeout=10
            )

            if response.ok:
                logger.info(f"Telegram: Sent {len(alerts)} alerts")
                return True
            else:
                logger.error(f"Telegram error: {response.text}")
                return False

        except Exception as e:
            logger.error(f"Telegram failed: {e}")
            return False

    def _format_message(self, alerts: List) -> str:
        """Format alerts as Telegram message."""
        lines = [
            "*Strategy Alerts*",
            f"_{datetime.now().strftime('%Y-%m-%d %H:%M')}_",
            ""
        ]

        for alert in alerts:
            emoji = "BUY" if alert.signal == "BUY" else "SELL"
            lines.append(f"*{alert.symbol}* - {emoji}")
            lines.append(f"  Strategy: {alert.strategy}")
            lines.append(f"  Confidence: {alert.confidence} ({alert.robustness:.0f}%)")
            lines.append(f"  Price: ${alert.price:.2f}")
            lines.append("")

        lines.append(f"_Total: {len(alerts)} alerts_")

        return "\n".join(lines)

    def send_test(self) -> bool:
        """Send a test message."""
        if not self.is_configured():
            return False

        try:
            response = requests.post(
                f"{self.api_url}/sendMessage",
                json={
                    "chat_id": self.chat_id,
                    "text": "Test message from PattrenStocks Alert Service",
                },
                timeout=10
            )
            return response.ok
        except:
            return False


class EmailNotifier:
    """
    Send alerts via Email (SMTP).

    Setup:
    Set SMTP_SERVER, SMTP_PORT, SMTP_USERNAME, SMTP_PASSWORD, ALERT_RECIPIENTS in .env
    """

    def __init__(
        self,
        smtp_server: str = None,
        smtp_port: int = None,
        username: str = None,
        password: str = None,
        recipients: List[str] = None
    ):
        """
        Initialize Email notifier.

        Args:
            smtp_server: SMTP server address
            smtp_port: SMTP port (default: 587)
            username: SMTP username
            password: SMTP password
            recipients: List of email addresses
        """
        self.smtp_server = smtp_server or config.SMTP_SERVER
        self.smtp_port = smtp_port or config.SMTP_PORT
        self.username = username or config.SMTP_USERNAME
        self.password = password or config.SMTP_PASSWORD
        self.recipients = recipients or config.ALERT_RECIPIENTS

        if not self.smtp_server or not self.username:
            logger.warning("Email not configured: missing smtp_server or username")

    def is_configured(self) -> bool:
        """Check if Email is properly configured."""
        return bool(self.smtp_server and self.username and self.password and self.recipients)

    def send(self, alerts: List) -> bool:
        """
        Send alerts via Email.

        Args:
            alerts: List of Alert objects

        Returns:
            True if sent successfully
        """
        if not self.is_configured():
            logger.warning("Email not configured, skipping")
            return False

        if not alerts:
            return True

        subject = f"Strategy Alerts - {len(alerts)} signals ({datetime.now().strftime('%Y-%m-%d')})"
        body = self._format_html(alerts)

        try:
            msg = MIMEMultipart('alternative')
            msg['Subject'] = subject
            msg['From'] = self.username
            msg['To'] = ', '.join(self.recipients)

            html_part = MIMEText(body, 'html')
            msg.attach(html_part)

            with smtplib.SMTP(self.smtp_server, self.smtp_port) as server:
                server.starttls()
                server.login(self.username, self.password)
                server.sendmail(self.username, self.recipients, msg.as_string())

            logger.info(f"Email: Sent {len(alerts)} alerts to {len(self.recipients)} recipients")
            return True

        except Exception as e:
            logger.error(f"Email failed: {e}")
            return False

    def _format_html(self, alerts: List) -> str:
        """Format alerts as HTML email."""
        rows = []
        for alert in alerts:
            color = "#00C853" if alert.signal == "BUY" else "#FF1744"
            rows.append(f"""
                <tr>
                    <td style="padding: 10px; font-weight: bold;">{alert.symbol}</td>
                    <td style="padding: 10px; color: {color}; font-weight: bold;">{alert.signal}</td>
                    <td style="padding: 10px;">{alert.strategy}</td>
                    <td style="padding: 10px;">{alert.confidence} ({alert.robustness:.0f}%)</td>
                    <td style="padding: 10px;">${alert.price:.2f}</td>
                </tr>
            """)

        return f"""
        <html>
        <body style="font-family: Arial, sans-serif; padding: 20px;">
            <h2>Strategy Alerts</h2>
            <p>{datetime.now().strftime('%Y-%m-%d %H:%M')}</p>

            <table style="border-collapse: collapse; width: 100%;">
                <tr style="background-color: #f0f0f0;">
                    <th style="padding: 10px; text-align: left;">Symbol</th>
                    <th style="padding: 10px; text-align: left;">Signal</th>
                    <th style="padding: 10px; text-align: left;">Strategy</th>
                    <th style="padding: 10px; text-align: left;">Confidence</th>
                    <th style="padding: 10px; text-align: left;">Price</th>
                </tr>
                {''.join(rows)}
            </table>

            <p style="margin-top: 20px; color: #666;">
                Total: {len(alerts)} alerts<br>
                Generated by PattrenStocks Alert Service
            </p>
        </body>
        </html>
        """
