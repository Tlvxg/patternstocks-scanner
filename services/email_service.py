"""
Email Service for Marketing Campaigns

Supports multiple email providers:
- Resend (recommended)
- SendGrid
- SMTP (fallback)

Handles:
- Transactional emails (payment confirmations, alerts)
- Marketing campaigns
- Template rendering
- Tracking (opens, clicks)
- Unsubscribe management
"""

import logging
import os
from typing import List, Dict, Any, Optional
from datetime import datetime
import hashlib
import hmac
import base64

logger = logging.getLogger(__name__)

# Try to import email providers
try:
    import resend
    RESEND_AVAILABLE = True
except ImportError:
    RESEND_AVAILABLE = False

try:
    from sendgrid import SendGridAPIClient
    from sendgrid.helpers.mail import Mail, Attachment, FileContent, FileName, FileType
    SENDGRID_AVAILABLE = True
except ImportError:
    SENDGRID_AVAILABLE = False

import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from database.client import (
    supabase_client,
    get_users_with_email,
    get_users_by_segment,
    log_system_event,
)


class EmailService:
    """
    Unified email service supporting multiple providers.

    Usage:
        service = EmailService()
        service.send_email(
            to="user@example.com",
            subject="Welcome!",
            html="<h1>Welcome</h1>",
            template_name="welcome"
        )
    """

    def __init__(self, provider: str = None):
        """
        Initialize email service.

        Args:
            provider: 'resend', 'sendgrid', or 'smtp'. Auto-detects if not specified.
        """
        self.provider = provider or self._detect_provider()
        self.from_email = os.getenv('EMAIL_FROM', 'alerts@patternstocks.com')
        self.from_name = os.getenv('EMAIL_FROM_NAME', 'PatternStocks')
        self.base_url = os.getenv('APP_BASE_URL', 'https://patternstocks.com')

        self._init_provider()

    def _detect_provider(self) -> str:
        """Auto-detect available email provider."""
        if os.getenv('RESEND_API_KEY') and RESEND_AVAILABLE:
            return 'resend'
        elif os.getenv('SENDGRID_API_KEY') and SENDGRID_AVAILABLE:
            return 'sendgrid'
        else:
            return 'log'  # Just log emails (for development)

    def _init_provider(self) -> None:
        """Initialize the selected provider."""
        if self.provider == 'resend':
            resend.api_key = os.getenv('RESEND_API_KEY')
            logger.info("Email service initialized with Resend")

        elif self.provider == 'sendgrid':
            self.sg_client = SendGridAPIClient(os.getenv('SENDGRID_API_KEY'))
            logger.info("Email service initialized with SendGrid")

        elif self.provider == 'log':
            logger.warning("No email provider configured - emails will be logged only")

    def _generate_unsubscribe_token(self, user_id: str) -> str:
        """Generate secure unsubscribe token."""
        secret = os.getenv('EMAIL_SECRET_KEY', 'default-secret-change-me')
        token_data = f"{user_id}:{datetime.utcnow().strftime('%Y%m')}"
        signature = hmac.new(
            secret.encode(),
            token_data.encode(),
            hashlib.sha256
        ).hexdigest()[:32]
        return base64.urlsafe_b64encode(f"{user_id}:{signature}".encode()).decode()

    def _add_tracking(self, html: str, campaign_id: str = None, recipient_id: str = None) -> str:
        """Add tracking pixels and link tracking to HTML."""
        if not campaign_id or not recipient_id:
            return html

        # Add tracking pixel
        tracking_pixel = f'<img src="{self.base_url}/api/email/track/open/{campaign_id}/{recipient_id}" width="1" height="1" />'
        if '</body>' in html:
            html = html.replace('</body>', f'{tracking_pixel}</body>')
        else:
            html += tracking_pixel

        # TODO: Add link click tracking by rewriting URLs
        # This would replace links with tracking URLs that redirect

        return html

    def _render_template(self, template_name: str, variables: Dict[str, Any]) -> Dict[str, str]:
        """
        Render email template with variables.

        Args:
            template_name: Name of template
            variables: Variables to substitute

        Returns:
            Dict with 'subject', 'html', 'text'
        """
        try:
            # Get template from database
            response = supabase_client.table('email_templates').select('*').eq('name', template_name).execute()

            if not response.data:
                logger.warning(f"Template not found: {template_name}")
                return {'subject': '', 'html': '', 'text': ''}

            template = response.data[0]
            subject = template['subject']
            html = template['content_html']
            text = template.get('content_text', '')

            # Substitute variables
            for key, value in variables.items():
                placeholder = '{{' + key + '}}'
                subject = subject.replace(placeholder, str(value))
                html = html.replace(placeholder, str(value))
                text = text.replace(placeholder, str(value))

            return {
                'subject': subject,
                'html': html,
                'text': text
            }

        except Exception as e:
            logger.error(f"Failed to render template {template_name}: {e}")
            return {'subject': '', 'html': '', 'text': ''}

    def send_email(
        self,
        to: str,
        subject: str,
        html: str,
        text: str = None,
        template_name: str = None,
        template_vars: Dict[str, Any] = None,
        campaign_id: str = None,
        recipient_id: str = None,
        user_id: str = None,
        tags: List[str] = None
    ) -> Dict[str, Any]:
        """
        Send a single email.

        Args:
            to: Recipient email address
            subject: Email subject
            html: HTML content
            text: Plain text content (optional)
            template_name: Template name to use instead of html/subject
            template_vars: Variables for template
            campaign_id: Campaign ID for tracking
            recipient_id: Recipient ID for tracking
            user_id: User ID for unsubscribe link
            tags: Tags for analytics

        Returns:
            Dict with 'success', 'message_id', 'error'
        """
        try:
            # Render template if specified
            if template_name:
                rendered = self._render_template(template_name, template_vars or {})
                subject = rendered['subject'] or subject
                html = rendered['html'] or html
                text = rendered['text'] or text

            # Add tracking
            if campaign_id and recipient_id:
                html = self._add_tracking(html, campaign_id, recipient_id)

            # Add unsubscribe link
            if user_id:
                token = self._generate_unsubscribe_token(user_id)
                unsubscribe_url = f"{self.base_url}/api/email/unsubscribe/{token}"
                unsubscribe_html = f'<p style="text-align:center;font-size:12px;color:#666;margin-top:20px;"><a href="{unsubscribe_url}">Unsubscribe</a></p>'
                if '</body>' in html:
                    html = html.replace('</body>', f'{unsubscribe_html}</body>')
                else:
                    html += unsubscribe_html

            # Send via provider
            if self.provider == 'resend':
                return self._send_resend(to, subject, html, text, tags)
            elif self.provider == 'sendgrid':
                return self._send_sendgrid(to, subject, html, text, tags)
            else:
                return self._send_log(to, subject, html, text)

        except Exception as e:
            logger.error(f"Failed to send email to {to}: {e}")
            return {'success': False, 'error': str(e)}

    def _send_resend(self, to: str, subject: str, html: str, text: str, tags: List[str]) -> Dict[str, Any]:
        """Send via Resend."""
        try:
            params = {
                "from": f"{self.from_name} <{self.from_email}>",
                "to": [to],
                "subject": subject,
                "html": html,
            }

            if text:
                params["text"] = text
            if tags:
                params["tags"] = [{"name": tag, "value": "true"} for tag in tags[:3]]  # Resend limit

            result = resend.Emails.send(params)

            return {
                'success': True,
                'message_id': result.get('id'),
                'provider': 'resend'
            }

        except Exception as e:
            logger.error(f"Resend error: {e}")
            return {'success': False, 'error': str(e), 'provider': 'resend'}

    def _send_sendgrid(self, to: str, subject: str, html: str, text: str, tags: List[str]) -> Dict[str, Any]:
        """Send via SendGrid."""
        try:
            message = Mail(
                from_email=(self.from_email, self.from_name),
                to_emails=to,
                subject=subject,
                html_content=html
            )

            if text:
                message.plain_text_content = text

            response = self.sg_client.send(message)

            return {
                'success': response.status_code in [200, 201, 202],
                'message_id': response.headers.get('X-Message-Id'),
                'provider': 'sendgrid',
                'status_code': response.status_code
            }

        except Exception as e:
            logger.error(f"SendGrid error: {e}")
            return {'success': False, 'error': str(e), 'provider': 'sendgrid'}

    def _send_log(self, to: str, subject: str, html: str, text: str) -> Dict[str, Any]:
        """Log email (for development)."""
        logger.info(f"[EMAIL LOG] To: {to}, Subject: {subject}")
        logger.debug(f"[EMAIL LOG] HTML: {html[:200]}...")
        return {'success': True, 'message_id': f'log-{datetime.utcnow().timestamp()}', 'provider': 'log'}

    def send_campaign(
        self,
        campaign_id: str,
        subject: str,
        html: str,
        text: str = None,
        segment_criteria: Dict = None,
        segment_id: str = None,
        batch_size: int = 100,
        delay_seconds: float = 0.1
    ) -> Dict[str, Any]:
        """
        Send email campaign to segment.

        Args:
            campaign_id: Campaign ID for tracking
            subject: Email subject
            html: HTML content
            text: Plain text content
            segment_criteria: Direct criteria for user selection
            segment_id: Segment ID to use
            batch_size: Number of emails per batch
            delay_seconds: Delay between emails (rate limiting)

        Returns:
            Campaign send statistics
        """
        import time

        stats = {
            'campaign_id': campaign_id,
            'total': 0,
            'sent': 0,
            'failed': 0,
            'errors': []
        }

        try:
            # Get recipients
            if segment_id:
                response = supabase_client.table('user_segments').select('criteria').eq('id', segment_id).execute()
                if response.data:
                    segment_criteria = response.data[0].get('criteria', {})

            if segment_criteria:
                segment_criteria['has_email'] = True
                segment_criteria['marketing_consent'] = True
                users = get_users_by_segment(segment_criteria)
            else:
                users = get_users_with_email(marketing_consent_only=True)

            stats['total'] = len(users)
            logger.info(f"Sending campaign {campaign_id} to {len(users)} recipients")

            # Update campaign status
            supabase_client.table('email_campaigns').update({
                'status': 'sending',
                'started_at': datetime.utcnow().isoformat(),
                'total_recipients': len(users)
            }).eq('id', campaign_id).execute()

            # Send emails
            for i, user in enumerate(users):
                email = user.get('email')
                user_id = user.get('id')

                if not email:
                    continue

                # Create recipient record
                recipient_response = supabase_client.table('email_campaign_recipients').insert({
                    'campaign_id': campaign_id,
                    'user_id': user_id,
                    'email': email,
                    'status': 'pending'
                }).execute()

                recipient_id = recipient_response.data[0]['id'] if recipient_response.data else None

                # Personalize email
                personalized_html = html.replace('{{first_name}}', user.get('first_name', 'there'))
                personalized_html = personalized_html.replace('{{email}}', email)

                # Send
                result = self.send_email(
                    to=email,
                    subject=subject,
                    html=personalized_html,
                    text=text,
                    campaign_id=campaign_id,
                    recipient_id=recipient_id,
                    user_id=user_id,
                    tags=['campaign', f'campaign-{campaign_id[:8]}']
                )

                # Update recipient status
                if recipient_id:
                    status = 'sent' if result['success'] else 'failed'
                    update_data = {
                        'status': status,
                        'sent_at': datetime.utcnow().isoformat() if result['success'] else None,
                        'email_provider_id': result.get('message_id'),
                        'error_message': result.get('error')
                    }
                    supabase_client.table('email_campaign_recipients').update(update_data).eq('id', recipient_id).execute()

                if result['success']:
                    stats['sent'] += 1
                else:
                    stats['failed'] += 1
                    stats['errors'].append({'email': email, 'error': result.get('error')})

                # Rate limiting
                time.sleep(delay_seconds)

                # Log progress every 100 emails
                if (i + 1) % 100 == 0:
                    logger.info(f"Campaign {campaign_id}: Sent {i + 1}/{len(users)} emails")

            # Update campaign status
            supabase_client.table('email_campaigns').update({
                'status': 'sent',
                'completed_at': datetime.utcnow().isoformat(),
                'sent_count': stats['sent'],
                'bounced_count': stats['failed']
            }).eq('id', campaign_id).execute()

            log_system_event(
                level='INFO',
                component='email_service',
                message=f"Campaign {campaign_id} completed",
                metadata=stats
            )

            return stats

        except Exception as e:
            logger.error(f"Campaign send failed: {e}")
            stats['errors'].append({'error': str(e)})

            supabase_client.table('email_campaigns').update({
                'status': 'failed',
                'completed_at': datetime.utcnow().isoformat()
            }).eq('id', campaign_id).execute()

            return stats

    # Convenience methods for common emails

    def send_welcome_email(self, user: Dict[str, Any]) -> Dict[str, Any]:
        """Send welcome email to new user."""
        return self.send_email(
            to=user['email'],
            subject="Welcome to PatternStocks!",
            html="",  # Will use template
            template_name="welcome",
            template_vars={
                'first_name': user.get('first_name', 'there'),
                'telegram_username': user.get('telegram_username', '')
            },
            user_id=user['id'],
            tags=['transactional', 'welcome']
        )

    def send_alert_email(
        self,
        user: Dict[str, Any],
        symbol: str,
        pattern_name: str,
        signal_type: str,
        confidence: float,
        entry_price: float,
        stop_loss: float = None,
        target_price: float = None
    ) -> Dict[str, Any]:
        """Send alert email for pattern detection."""
        return self.send_email(
            to=user['email'],
            subject=f"{signal_type} Alert: {symbol} - {pattern_name}",
            html="",  # Will use template
            template_name="alert_notification",
            template_vars={
                'symbol': symbol,
                'pattern_name': pattern_name,
                'signal_type': signal_type,
                'confidence': int(confidence * 100),
                'entry_price': f"{entry_price:.2f}",
                'stop_loss': f"{stop_loss:.2f}" if stop_loss else 'N/A',
                'target_price': f"{target_price:.2f}" if target_price else 'N/A'
            },
            user_id=user['id'],
            tags=['transactional', 'alert']
        )

    def send_subscription_expiring(self, user: Dict[str, Any], plan_type: str, expires_at: str) -> Dict[str, Any]:
        """Send subscription expiring reminder."""
        return self.send_email(
            to=user['email'],
            subject="Your PatternStocks subscription expires soon",
            html="",
            template_name="subscription_expiring",
            template_vars={
                'first_name': user.get('first_name', 'there'),
                'plan_type': plan_type,
                'expires_at': expires_at[:10]
            },
            user_id=user['id'],
            tags=['transactional', 'retention']
        )

    def send_payment_confirmation(
        self,
        user: Dict[str, Any],
        plan_type: str,
        amount: float,
        next_billing_date: str
    ) -> Dict[str, Any]:
        """Send payment confirmation."""
        return self.send_email(
            to=user['email'],
            subject="Payment Confirmed - PatternStocks",
            html="",
            template_name="payment_success",
            template_vars={
                'first_name': user.get('first_name', 'there'),
                'plan_type': plan_type,
                'amount': f"{amount:.2f}",
                'next_billing_date': next_billing_date[:10]
            },
            user_id=user['id'],
            tags=['transactional', 'payment']
        )


# Singleton instance
_email_service: Optional[EmailService] = None


def get_email_service() -> EmailService:
    """Get or create email service singleton."""
    global _email_service
    if _email_service is None:
        _email_service = EmailService()
    return _email_service


if __name__ == '__main__':
    # Test
    logging.basicConfig(level=logging.INFO)

    service = EmailService()
    print(f"Email provider: {service.provider}")

    # Test send
    result = service.send_email(
        to="test@example.com",
        subject="Test Email",
        html="<h1>Hello!</h1><p>This is a test email.</p>"
    )
    print(f"Result: {result}")
