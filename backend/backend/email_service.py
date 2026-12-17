"""
Email service for sending notifications using SMTP and Resend
"""
import smtplib
import socket
import ssl
from email.header import Header
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.mime.base import MIMEBase
from email import encoders
from django.conf import settings
from django.template.loader import render_to_string
from django.core.mail import EmailMultiAlternatives, get_connection, send_mail
from django.utils import timezone
import logging
import os
import requests
from pathlib import Path

logger = logging.getLogger(__name__)


class EmailService:
    """Service class for handling email notifications"""

    @staticmethod
    def _clean_header_value(value):
        """Strip CR/LF/NUL characters as defense-in-depth against header injection."""
        if value is None:
            return ''
        return str(value).replace('\r', ' ').replace('\n', ' ').replace('\x00', '').strip()

    @staticmethod
    def _encode_smtp_header(value):
        """Preserve ASCII headers as plain strings and RFC-2047 encode non-ASCII UTF-8 headers."""
        if value.isascii():
            return value
        return Header(value, 'utf-8')

    @staticmethod
    def _resolve_timeout(timeout=None, fallback_setting='EMAIL_TIMEOUT', default=15):
        candidate = timeout
        if candidate is None:
            candidate = getattr(settings, fallback_setting, default)
        try:
            resolved = int(candidate)
        except (TypeError, ValueError):
            resolved = default
        return resolved if resolved > 0 else default

    @staticmethod
    def _format_email_timestamp(dt):
        local_dt = timezone.localtime(dt or timezone.now())
        tz_label = local_dt.tzname() or 'UTC'
        return f"{local_dt.strftime('%Y-%m-%d %H:%M')} {tz_label}"

    def _get_smtp_config(self, timeout=None, smtp_config=None):
        if smtp_config is not None:
            host = (smtp_config.get('host') or '').strip()
            port = smtp_config.get('port')
            username = smtp_config.get('username')
            password = smtp_config.get('password')
            from_email = (smtp_config.get('from_email') or '').strip()
            use_tls = bool(smtp_config.get('use_tls', False))
            use_ssl = bool(smtp_config.get('use_ssl', False))
            effective_timeout = self._resolve_timeout(
                timeout=timeout if timeout is not None else smtp_config.get('timeout'),
                fallback_setting='CONTACT_FORM_EMAIL_TIMEOUT',
                default=8,
            )
            return {
                'host': host,
                'port': port,
                'username': username,
                'password': password,
                'from_email': from_email,
                'use_tls': use_tls,
                'use_ssl': use_ssl,
                'timeout': effective_timeout,
            }

        host = (getattr(settings, 'EMAIL_HOST', '') or '').strip()
        port = getattr(settings, 'EMAIL_PORT', None)
        username = getattr(settings, 'EMAIL_HOST_USER', None)
        password = getattr(settings, 'EMAIL_HOST_PASSWORD', None)
        from_email = getattr(settings, 'DEFAULT_FROM_EMAIL', None) or username
        use_tls = bool(getattr(settings, 'EMAIL_USE_TLS', False))
        use_ssl = bool(getattr(settings, 'EMAIL_USE_SSL', False))
        effective_timeout = self._resolve_timeout(timeout=timeout)
        return {
            'host': host,
            'port': port,
            'username': username,
            'password': password,
            'from_email': from_email,
            'use_tls': use_tls,
            'use_ssl': use_ssl,
            'timeout': effective_timeout,
        }

    def send_email_smtp(
        self,
        to_email,
        subject,
        html_content=None,
        text_content=None,
        attachments=None,
        reply_to=None,
        timeout=None,
        smtp_config=None,
    ):
        """
        Send email using SMTP with STARTTLS (e.g. port 587) or implicit TLS/SSL (e.g. port 465).
        """
        try:
            cfg = self._get_smtp_config(timeout=timeout, smtp_config=smtp_config)
            if (
                not cfg['host']
                or cfg['port'] is None
                or not cfg['username']
                or not cfg['password']
                or not cfg['from_email']
            ):
                logger.error("SMTP configuration is incomplete")
                return {'success': False, 'message': 'SMTP configuration is incomplete'}

            try:
                port_num = int(cfg['port'])
            except (TypeError, ValueError):
                logger.error("SMTP port configuration is invalid")
                return {'success': False, 'message': 'SMTP configuration is invalid'}

            if not (1 <= port_num <= 65535):
                logger.error("SMTP port configuration is out of range")
                return {'success': False, 'message': 'SMTP configuration is invalid'}

            if cfg['use_tls'] and cfg['use_ssl']:
                logger.error("SMTP TLS and SSL cannot both be enabled")
                return {'success': False, 'message': 'Conflicting SMTP TLS/SSL settings'}

            if not cfg['use_tls'] and not cfg['use_ssl']:
                logger.error("SMTP TLS or SSL encryption must be enabled")
                return {'success': False, 'message': 'SMTP encryption mode is not configured'}

            clean_to = self._clean_header_value(to_email)
            clean_subject = self._clean_header_value(subject)
            clean_from = self._clean_header_value(cfg['from_email'])
            clean_reply_to = self._clean_header_value(reply_to) if reply_to else ''

            message = MIMEMultipart("alternative")
            message["Subject"] = self._encode_smtp_header(clean_subject)
            message["From"] = clean_from
            message["To"] = clean_to
            if clean_reply_to:
                message["Reply-To"] = clean_reply_to

            if text_content:
                message.attach(MIMEText(text_content, "plain", "utf-8"))

            if html_content:
                message.attach(MIMEText(html_content, "html", "utf-8"))

            if attachments:
                for file_path in attachments:
                    if os.path.exists(file_path):
                        with open(file_path, "rb") as attachment:
                            part = MIMEBase("application", "octet-stream")
                            part.set_payload(attachment.read())
                            encoders.encode_base64(part)
                            part.add_header(
                                "Content-Disposition",
                                f"attachment; filename= {os.path.basename(file_path)}"
                            )
                            message.attach(part)

            context = ssl.create_default_context()
            if cfg['use_ssl']:
                with smtplib.SMTP_SSL(
                    cfg['host'],
                    port_num,
                    timeout=cfg['timeout'],
                    context=context,
                ) as server:
                    server.ehlo()
                    server.login(cfg['username'], cfg['password'])
                    server.sendmail(clean_from, [clean_to], message.as_string())
            else:
                with smtplib.SMTP(
                    cfg['host'],
                    port_num,
                    timeout=cfg['timeout'],
                ) as server:
                    server.ehlo()
                    server.starttls(context=context)
                    server.ehlo()
                    server.login(cfg['username'], cfg['password'])
                    server.sendmail(clean_from, [clean_to], message.as_string())

            logger.info("Email sent successfully via SMTP")
            return {'success': True, 'message': 'Email sent successfully'}

        except (TimeoutError, socket.timeout):
            logger.error("SMTP email delivery timed out")
            return {'success': False, 'message': 'SMTP email delivery timed out'}
        except Exception:
            logger.error("Failed to send email via SMTP")
            return {'success': False, 'message': 'Failed to send email via SMTP'}

    def send_email_django(
        self,
        to_email,
        subject,
        html_content=None,
        text_content=None,
        reply_to=None,
        timeout=None,
        from_email=None,
    ):
        """
        Send email via Django's configured EMAIL_BACKEND (isolated to DEBUG=True development).
        """
        try:
            clean_to = self._clean_header_value(to_email)
            clean_subject = self._clean_header_value(subject)
            clean_from = self._clean_header_value(
                from_email or getattr(settings, 'DEFAULT_FROM_EMAIL', 'farmconnect@hpc.ac.zw')
            )
            clean_reply_to = self._clean_header_value(reply_to) if reply_to else ''

            connection = None
            if timeout is not None:
                effective_timeout = self._resolve_timeout(timeout=timeout)
                connection = get_connection(
                    timeout=effective_timeout,
                    fail_silently=False,
                )

            email_message = EmailMultiAlternatives(
                subject=clean_subject,
                body=text_content or '',
                from_email=clean_from,
                to=[clean_to],
                reply_to=[clean_reply_to] if clean_reply_to else None,
                connection=connection,
            )
            if html_content:
                email_message.attach_alternative(html_content, 'text/html')

            sent_count = email_message.send(fail_silently=False)
            if sent_count == 1:
                logger.info("Email sent successfully via Django email backend")
                return {'success': True, 'message': 'Email sent successfully'}

            logger.error("Django email backend did not send the email")
            return {'success': False, 'message': 'Failed to send email via Django email backend'}
        except (TimeoutError, socket.timeout):
            logger.error("Django email backend timed out")
            return {'success': False, 'message': 'Email delivery timed out'}
        except Exception:
            logger.error("Failed to send email via Django email backend")
            return {'success': False, 'message': 'Failed to send email via Django email backend'}

    def send_email_resend(
        self,
        to_email,
        subject,
        html_content=None,
        text_content=None,
        reply_to=None,
        timeout=None,
        from_email=None,
    ):
        """
        Send email using Resend API directly with bounded timeout.
        """
        try:
            api_key = os.environ.get('RESEND_API_KEY')
            if not api_key:
                logger.error("Resend API key not configured")
                return {'success': False, 'message': 'Resend API key not configured'}

            clean_to = self._clean_header_value(to_email)
            clean_subject = self._clean_header_value(subject)
            clean_from = self._clean_header_value(
                from_email or getattr(settings, 'DEFAULT_FROM_EMAIL', 'farmconnect@hpc.ac.zw')
            )
            clean_reply_to = self._clean_header_value(reply_to) if reply_to else ''

            payload = {
                "from": clean_from,
                "to": [clean_to],
                "subject": clean_subject,
            }

            if clean_reply_to:
                payload["reply_to"] = clean_reply_to
            if html_content:
                payload["html"] = html_content
            if text_content:
                payload["text"] = text_content

            headers = {
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json"
            }

            effective_timeout = self._resolve_timeout(timeout=timeout)
            response = requests.post(
                "https://api.resend.com/emails",
                json=payload,
                headers=headers,
                timeout=effective_timeout,
            )

            if response.status_code in [200, 201]:
                logger.info("Email sent successfully via Resend")
                return {'success': True, 'message': 'Email sent successfully'}
            else:
                try:
                    error_data = response.json()
                except ValueError:
                    error_data = {}
                logger.error("Resend API returned status %s", response.status_code)
                return {
                    'success': False,
                    'message': f"Resend API error: {error_data.get('message', 'Unknown error')}",
                }

        except (requests.exceptions.Timeout, TimeoutError, socket.timeout):
            logger.error("Resend email delivery timed out")
            return {'success': False, 'message': 'Email delivery timed out'}
        except Exception:
            logger.error("Failed to send email via Resend")
            return {'success': False, 'message': 'Failed to send email via Resend'}

    def send_email(
        self,
        to_email,
        subject,
        html_content=None,
        text_content=None,
        attachments=None,
        use_resend=None,
        reply_to=None,
        timeout=None,
    ):
        """
        Send email using configured provider ('django' in DEBUG, 'smtp', or 'resend').
        """
        if use_resend is True:
            return self.send_email_resend(
                to_email,
                subject,
                html_content,
                text_content,
                reply_to=reply_to,
                timeout=timeout,
            )
        if use_resend is False:
            return self.send_email_smtp(
                to_email,
                subject,
                html_content,
                text_content,
                attachments=attachments,
                reply_to=reply_to,
                timeout=timeout,
            )

        provider = getattr(settings, 'PASSWORD_RESET_EMAIL_PROVIDER', 'resend')
        if getattr(settings, 'DEBUG', False) and provider == 'django':
            return self.send_email_django(
                to_email,
                subject,
                html_content,
                text_content,
                reply_to=reply_to,
                timeout=timeout,
            )
        if provider == 'smtp':
            return self.send_email_smtp(
                to_email,
                subject,
                html_content,
                text_content,
                attachments=attachments,
                reply_to=reply_to,
                timeout=timeout,
            )
        return self.send_email_resend(
            to_email,
            subject,
            html_content,
            text_content,
            reply_to=reply_to,
            timeout=timeout,
        )
    
    def send_welcome_email(self, user_email, user_name):
        """Send welcome email to new user"""
        subject = "Welcome to FarmConnect!"
        
        html_content = f"""
        <html>
        <body>
            <h2>Welcome to FarmConnect, {user_name}!</h2>
            <p>Thank you for joining our community of fresh produce enthusiasts.</p>
            <p>Start exploring our wide selection of fresh fruits, vegetables, and farm products.</p>
            <p>If you have any questions, feel free to contact our support team.</p>
            <br>
            <p>Happy shopping!</p>
            <p>The FarmConnect Team</p>
        </body>
        </html>
        """
        
        text_content = f"""
        Welcome to FarmConnect, {user_name}!
        
        Thank you for joining our community of fresh produce enthusiasts.
        Start exploring our wide selection of fresh fruits, vegetables, and farm products.
        If you have any questions, feel free to contact our support team.
        
        Happy shopping!
        The FarmConnect Team
        """
        
        return self.send_email(user_email, subject, html_content, text_content)
    
    def send_order_confirmation(self, user_email, user_name, order_id, order_items, total_amount):
        """Send order confirmation email"""
        subject = f"Order Confirmation #{order_id}"
        
        items_html = ""
        for item in order_items:
            items_html += f"<tr><td>{item.get('name', 'Product')}</td><td>{item.get('quantity', 0)}</td><td>${item.get('price', 0):.2f}</td></tr>"
        
        html_content = f"""
        <html>
        <body>
            <h2>Order Confirmation #{order_id}</h2>
            <p>Dear {user_name},</p>
            <p>Thank you for your order! We're preparing your fresh items for delivery.</p>
            
            <h3>Order Details:</h3>
            <table border="1" style="border-collapse: collapse; width: 100%;">
                <tr><th>Product</th><th>Quantity</th><th>Price</th></tr>
                {items_html}
                <tr><td colspan="2"><strong>Total</strong></td><td><strong>${total_amount:.2f}</strong></td></tr>
            </table>
            
            <p>We'll notify you when your order is on its way!</p>
            <p>The FarmConnect Team</p>
        </body>
        </html>
        """
        
        text_content = f"""
        Order Confirmation #{order_id}
        
        Dear {user_name},
        
        Thank you for your order! We're preparing your fresh items for delivery.
        
        Order Details:
        {chr(10).join([f"- {item.get('name', 'Product')}: {item.get('quantity', 0)} x ${item.get('price', 0):.2f}" for item in order_items])}
        
        Total: ${total_amount:.2f}
        
        We'll notify you when your order is on its way!
        The FarmConnect Team
        """
        
        return self.send_email(user_email, subject, html_content, text_content)
    
    def send_order_status_update(self, user_email, user_name, order_id, status):
        """Send order status update email"""
        status_messages = {
            'processing': 'Your order is being prepared',
            'shipped': 'Your order has been shipped!',
            'delivered': 'Your order has been delivered',
            'cancelled': 'Your order has been cancelled'
        }
        
        subject = f"Order Update #{order_id}"
        message = status_messages.get(status, 'Your order status has been updated')
        
        html_content = f"""
        <html>
        <body>
            <h2>Order Update #{order_id}</h2>
            <p>Dear {user_name},</p>
            <p>{message}</p>
            <p>You can track your order status in your account dashboard.</p>
            <p>The FarmConnect Team</p>
        </body>
        </html>
        """
        
        text_content = f"""
        Order Update #{order_id}
        
        Dear {user_name},
        
        {message}
        
        You can track your order status in your account dashboard.
        The FarmConnect Team
        """
        
        return self.send_email(user_email, subject, html_content, text_content)
    
    def send_password_reset(self, user_email, user_name, reset_link):
        """Send password reset email"""
        subject = "Password Reset Request"
        
        html_content = f"""
        <html>
        <body>
            <h2>Password Reset Request</h2>
            <p>Dear {user_name},</p>
            <p>We received a request to reset your password for your FarmConnect account.</p>
            <p>Click the link below to reset your password:</p>
            <p><a href="{reset_link}">Reset Password</a></p>
            <p>This link will expire in 24 hours.</p>
            <p>If you didn't request this, please ignore this email.</p>
            <p>The FarmConnect Team</p>
        </body>
        </html>
        """
        
        text_content = f"""
        Password Reset Request
        
        Dear {user_name},
        
        We received a request to reset your password for your FarmConnect account.
        
        Click the link below to reset your password:
        {reset_link}
        
        This link will expire in 24 hours.
        
        If you didn't request this, please ignore this email.
        The FarmConnect Team
        """

        if settings.DEBUG and settings.PASSWORD_RESET_EMAIL_PROVIDER == 'django':
            try:
                sent_count = send_mail(
                    subject,
                    text_content,
                    settings.DEFAULT_FROM_EMAIL,
                    [user_email],
                    html_message=html_content,
                    fail_silently=False,
                )
            except Exception:
                logger.error("Failed to send password reset email via Django email backend")
                return {'success': False, 'message': 'Failed to send email'}

            if sent_count == 1:
                logger.info("Password reset email sent via Django email backend")
                return {'success': True, 'message': 'Email sent successfully'}

            logger.error("Django email backend did not send the password reset email")
            return {'success': False, 'message': 'Failed to send email'}

        if settings.PASSWORD_RESET_EMAIL_PROVIDER == 'smtp':
            return self.send_email_smtp(user_email, subject, html_content, text_content)

        return self.send_email_resend(user_email, subject, html_content, text_content)

    def _get_contact_notification_email(self):
        return self._clean_header_value(
            getattr(settings, 'CONTACT_FORM_NOTIFICATION_EMAIL', None)
            or getattr(settings, 'CONTACT_NOTIFICATION_EMAIL', None)
            or 'farmconnect@hpc.ac.zw'
        )

    def _resolve_contact_timeout(self, timeout=None):
        if timeout is not None:
            return self._resolve_timeout(timeout=timeout, default=8)
        configured = getattr(settings, 'CONTACT_FORM_EMAIL_TIMEOUT', None)
        if configured is None:
            configured = getattr(settings, 'CONTACT_EMAIL_TIMEOUT', 8)
        return self._resolve_timeout(timeout=configured, default=8)

    def _send_contact_email(
        self,
        to_email,
        subject,
        html_content,
        text_content,
        reply_to=None,
        timeout=None,
    ):
        """
        Dispatch Contact Us email using dedicated CONTACT_FORM_* transport settings when
        CONTACT_FORM_EMAIL_PROVIDER is configured, or fall back cleanly to the standard
        configured email transport (e.g. organizational SMTP in production) when unset.
        Never falls back to Gmail SMTP when dedicated SMTP settings are incomplete/invalid.
        """
        contact_timeout = self._resolve_contact_timeout(timeout=timeout)
        dedicated_provider = (
            getattr(settings, 'CONTACT_FORM_EMAIL_PROVIDER', '') or ''
        ).strip().lower()
        dedicated_from = (
            getattr(settings, 'CONTACT_FORM_DEFAULT_FROM_EMAIL', '') or ''
        ).strip()

        if dedicated_provider:
            if dedicated_provider == 'smtp':
                dedicated_smtp_config = {
                    'host': getattr(settings, 'CONTACT_FORM_EMAIL_HOST', ''),
                    'port': getattr(settings, 'CONTACT_FORM_EMAIL_PORT', None),
                    'username': getattr(settings, 'CONTACT_FORM_EMAIL_HOST_USER', ''),
                    'password': getattr(settings, 'CONTACT_FORM_EMAIL_HOST_PASSWORD', ''),
                    'from_email': dedicated_from,
                    'use_tls': bool(getattr(settings, 'CONTACT_FORM_EMAIL_USE_TLS', False)),
                    'use_ssl': bool(getattr(settings, 'CONTACT_FORM_EMAIL_USE_SSL', False)),
                    'timeout': contact_timeout,
                }
                return self.send_email_smtp(
                    to_email=to_email,
                    subject=subject,
                    html_content=html_content,
                    text_content=text_content,
                    reply_to=reply_to,
                    timeout=contact_timeout,
                    smtp_config=dedicated_smtp_config,
                )

            if dedicated_provider == 'django':
                if not getattr(settings, 'DEBUG', False):
                    logger.error("Contact Django email provider is restricted to DEBUG=True")
                    return {'success': False, 'message': 'Contact email configuration is invalid'}
                return self.send_email_django(
                    to_email=to_email,
                    subject=subject,
                    html_content=html_content,
                    text_content=text_content,
                    reply_to=reply_to,
                    timeout=contact_timeout,
                    from_email=dedicated_from or None,
                )

            if dedicated_provider == 'resend':
                return self.send_email_resend(
                    to_email=to_email,
                    subject=subject,
                    html_content=html_content,
                    text_content=text_content,
                    reply_to=reply_to,
                    timeout=contact_timeout,
                    from_email=dedicated_from or None,
                )

            logger.error("Unsupported Contact Us email provider configured")
            return {'success': False, 'message': 'Contact email configuration is invalid'}

        # Fallback to standard configured provider (preserves production organizational SMTP)
        provider = (getattr(settings, 'PASSWORD_RESET_EMAIL_PROVIDER', 'resend') or 'resend').strip().lower()
        if getattr(settings, 'DEBUG', False) and provider == 'django':
            return self.send_email_django(
                to_email=to_email,
                subject=subject,
                html_content=html_content,
                text_content=text_content,
                reply_to=reply_to,
                timeout=contact_timeout,
                from_email=dedicated_from or None,
            )
        if provider == 'smtp':
            fallback_smtp_config = None
            if dedicated_from:
                base_cfg = self._get_smtp_config(timeout=contact_timeout)
                base_cfg['from_email'] = dedicated_from
                fallback_smtp_config = base_cfg
            return self.send_email_smtp(
                to_email=to_email,
                subject=subject,
                html_content=html_content,
                text_content=text_content,
                reply_to=reply_to,
                timeout=contact_timeout,
                smtp_config=fallback_smtp_config,
            )
        return self.send_email_resend(
            to_email=to_email,
            subject=subject,
            html_content=html_content,
            text_content=text_content,
            reply_to=reply_to,
            timeout=contact_timeout,
            from_email=dedicated_from or None,
        )

    def send_contact_enquiry_notification(self, enquiry, recipient_email=None, timeout=None):
        """
        Send an internal email notification to the FarmConnect team for a saved
        ContactEnquiry, with Reply-To set to the customer's validated email.
        """
        target_email = self._clean_header_value(
            recipient_email or self._get_contact_notification_email()
        )
        submitted_at = self._format_email_timestamp(enquiry.created_at)

        context = {
            'enquiry_id': enquiry.pk,
            'customer_name': enquiry.name,
            'customer_email': enquiry.email,
            'subject': enquiry.subject,
            'message': enquiry.message,
            'submitted_at': submitted_at,
        }

        html_content = render_to_string(
            'emails/contact_enquiry_notification.html',
            context,
        )
        text_content = render_to_string(
            'emails/contact_enquiry_notification.txt',
            context,
        )
        email_subject = self._clean_header_value(f"[FarmConnect Contact] {enquiry.subject}")

        return self._send_contact_email(
            to_email=target_email,
            subject=email_subject,
            html_content=html_content,
            text_content=text_content,
            reply_to=enquiry.email,
            timeout=timeout,
        )

    def send_contact_enquiry_acknowledgement(self, enquiry, timeout=None):
        """
        Send an acknowledgement email confirming receipt of a customer's enquiry.
        Does not promise an unapproved response timeframe.
        """
        support_email = self._get_contact_notification_email()
        submitted_at = self._format_email_timestamp(enquiry.created_at)

        context = {
            'enquiry_id': enquiry.pk,
            'customer_name': enquiry.name,
            'subject': enquiry.subject,
            'submitted_at': submitted_at,
            'support_email': support_email,
        }

        html_content = render_to_string(
            'emails/contact_enquiry_acknowledgement.html',
            context,
        )
        text_content = render_to_string(
            'emails/contact_enquiry_acknowledgement.txt',
            context,
        )
        email_subject = self._clean_header_value(
            f"FarmConnect Enquiry Received (#{enquiry.pk}): {enquiry.subject}"
        )

        return self._send_contact_email(
            to_email=enquiry.email,
            subject=email_subject,
            html_content=html_content,
            text_content=text_content,
            reply_to=support_email,
            timeout=timeout,
        )

    def _resolve_newsletter_timeout(self, timeout=None):
        return self._resolve_timeout(
            timeout=timeout,
            fallback_setting='NEWSLETTER_EMAIL_TIMEOUT',
            default=8,
        )

    def send_newsletter_confirmation(
        self,
        subscriber,
        confirm_url,
        unsubscribe_url,
        timeout=None,
    ):
        """
        Send a double opt-in newsletter confirmation email containing a 24-hour
        confirmation link and a working unsubscribe link, reusing the existing
        organisational SMTP transport with bounded timeout.
        """
        support_email = self._get_contact_notification_email()
        expires_at = self._format_email_timestamp(subscriber.confirmation_expires_at)
        newsletter_timeout = self._resolve_newsletter_timeout(timeout=timeout)

        context = {
            'subscriber_email': subscriber.email,
            'confirm_url': confirm_url,
            'unsubscribe_url': unsubscribe_url,
            'expires_at': expires_at,
            'support_email': support_email,
        }

        html_content = render_to_string(
            'emails/newsletter_confirmation.html',
            context,
        )
        text_content = render_to_string(
            'emails/newsletter_confirmation.txt',
            context,
        )
        email_subject = self._clean_header_value(
            'Confirm your FarmConnect newsletter subscription'
        )

        return self._send_contact_email(
            to_email=subscriber.email,
            subject=email_subject,
            html_content=html_content,
            text_content=text_content,
            reply_to=support_email,
            timeout=newsletter_timeout,
        )


# Global email service instance
email_service = EmailService()
