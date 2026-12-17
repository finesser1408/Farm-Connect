from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import IntegrityError, models, transaction
from django.db.models import Q
from django.db.models.functions import Lower
from django.utils import timezone

from .tokens import (
    TOKEN_PURPOSE_CONFIRM,
    TOKEN_PURPOSE_UNSUBSCRIBE,
    hash_confirmation_token,
    hash_unsubscribe_token,
    is_confirmation_expired as _is_confirmation_expired,
    is_well_formed_raw_token,
    issue_confirmation_token,
    issue_unsubscribe_token,
    verify_newsletter_token,
)


ENQUIRY_STATUS_CHOICES = (
    ('new', 'New'),
    ('in_progress', 'In Progress'),
    ('resolved', 'Resolved'),
    ('archived', 'Archived'),
)

EMAIL_DELIVERY_STATUS_CHOICES = (
    ('pending', 'Pending'),
    ('sent', 'Sent'),
    ('failed', 'Failed'),
)

NEWSLETTER_STATUS_CHOICES = (
    ('pending', 'Pending Confirmation'),
    ('confirmed', 'Confirmed'),
    ('unsubscribed', 'Unsubscribed'),
)

UNSAFE_EMAIL_HEADER_CHARS = ('\r', '\n', '\x00')


def normalize_subscriber_email(email):
    """Normalize a newsletter subscriber email to trimmed lowercase and reject control chars."""
    if not isinstance(email, str):
        raise ValidationError('Please enter a valid email address.')
    if any(ch in email for ch in UNSAFE_EMAIL_HEADER_CHARS):
        raise ValidationError('Email contains invalid line-break or control characters.')
    return email.strip().lower()


class ContactEnquiry(models.Model):
    """Customer or visitor enquiry submitted via the public Contact Us form."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='contact_enquiries',
        help_text='Authenticated FarmConnect user who submitted the enquiry, if any.',
    )
    name = models.CharField(max_length=120)
    email = models.EmailField(max_length=254, db_index=True)
    subject = models.CharField(max_length=160)
    message = models.TextField(max_length=4000)

    status = models.CharField(
        max_length=20,
        choices=ENQUIRY_STATUS_CHOICES,
        default='new',
        db_index=True,
    )

    support_email_status = models.CharField(
        max_length=20,
        choices=EMAIL_DELIVERY_STATUS_CHOICES,
        default='pending',
        db_index=True,
    )
    support_notified_at = models.DateTimeField(null=True, blank=True)
    support_email_error = models.CharField(max_length=255, blank=True, default='')

    acknowledgement_email_status = models.CharField(
        max_length=20,
        choices=EMAIL_DELIVERY_STATUS_CHOICES,
        default='pending',
        db_index=True,
    )
    acknowledgement_sent_at = models.DateTimeField(null=True, blank=True)
    acknowledgement_email_error = models.CharField(max_length=255, blank=True, default='')

    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ('-created_at',)
        verbose_name = 'Contact Enquiry'
        verbose_name_plural = 'Contact Enquiries'

    def __str__(self):
        return f"Enquiry #{self.pk} - {self.subject} ({self.get_status_display()})"


class NewsletterSubscriber(models.Model):
    """
    Persistent double opt-in newsletter subscriber record (FC-032B).
    Stores only domain-separated SHA-256 token hashes; never persists raw tokens.
    """

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='newsletter_subscriptions',
        help_text='Authenticated FarmConnect user who subscribed, if any.',
    )
    email = models.EmailField(max_length=254, unique=True)
    status = models.CharField(
        max_length=20,
        choices=NEWSLETTER_STATUS_CHOICES,
        default='pending',
        db_index=True,
    )

    confirmation_token_hash = models.CharField(
        max_length=64,
        blank=True,
        default='',
    )
    confirmation_expires_at = models.DateTimeField(null=True, blank=True, db_index=True)
    confirmation_sent_at = models.DateTimeField(null=True, blank=True)
    confirmation_email_status = models.CharField(
        max_length=20,
        choices=EMAIL_DELIVERY_STATUS_CHOICES,
        default='pending',
        db_index=True,
    )
    confirmation_email_error = models.CharField(max_length=255, blank=True, default='')

    unsubscribe_token_hash = models.CharField(max_length=64, unique=True)

    confirmed_at = models.DateTimeField(null=True, blank=True)
    unsubscribed_at = models.DateTimeField(null=True, blank=True)
    source = models.CharField(max_length=50, blank=True, default='about_page')

    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ('-created_at',)
        verbose_name = 'Newsletter Subscriber'
        verbose_name_plural = 'Newsletter Subscribers'
        constraints = [
            models.UniqueConstraint(
                Lower('email'),
                name='uniq_newsletter_subscriber_lower_email',
            ),
            models.UniqueConstraint(
                fields=['confirmation_token_hash'],
                condition=~Q(confirmation_token_hash=''),
                name='uniq_newsletter_confirm_token_hash',
            ),
            models.CheckConstraint(
                condition=Q(status__in=('pending', 'confirmed', 'unsubscribed')),
                name='chk_newsletter_valid_status',
            ),
            models.CheckConstraint(
                condition=~Q(unsubscribe_token_hash=''),
                name='chk_newsletter_nonempty_unsub_token',
            ),
            models.CheckConstraint(
                condition=(
                    (Q(confirmation_token_hash='') & Q(confirmation_expires_at__isnull=True))
                    | (~Q(confirmation_token_hash='') & Q(confirmation_expires_at__isnull=False))
                ),
                name='chk_newsletter_confirm_token_expiry_pair',
            ),
            models.CheckConstraint(
                condition=(
                    Q(
                        status='confirmed',
                        confirmed_at__isnull=False,
                        unsubscribed_at__isnull=True,
                        confirmation_token_hash='',
                        confirmation_expires_at__isnull=True,
                    )
                    | ~Q(status='confirmed')
                ),
                name='chk_newsletter_confirmed_state',
            ),
            models.CheckConstraint(
                condition=(
                    Q(
                        status='unsubscribed',
                        unsubscribed_at__isnull=False,
                        confirmed_at__isnull=True,
                        confirmation_token_hash='',
                        confirmation_expires_at__isnull=True,
                    )
                    | ~Q(status='unsubscribed')
                ),
                name='chk_newsletter_unsubscribed_state',
            ),
            models.CheckConstraint(
                condition=(
                    Q(
                        status='pending',
                        confirmed_at__isnull=True,
                        unsubscribed_at__isnull=True,
                    )
                    | ~Q(status='pending')
                ),
                name='chk_newsletter_pending_state',
            ),
        ]

    def __str__(self):
        return f"Subscriber #{self.pk} - {self.email} ({self.get_status_display()})"

    def clean(self):
        super().clean()
        if self.email is not None:
            self.email = normalize_subscriber_email(self.email)

    def save(self, *args, **kwargs):
        if self.email is not None:
            self.email = normalize_subscriber_email(self.email)
        if not self.unsubscribe_token_hash:
            _, self.unsubscribe_token_hash = issue_unsubscribe_token()
        super().save(*args, **kwargs)

    @property
    def is_confirmed(self):
        return self.status == 'confirmed' and self.confirmed_at is not None

    def is_confirmation_expired(self, now=None):
        return _is_confirmation_expired(self.confirmation_expires_at, now=now)

    @classmethod
    def register_subscription(cls, email, *, user=None, source='about_page', now=None):
        """
        Authoritative, concurrency-safe double opt-in registration entry point.

        Returns (subscriber, raw_confirm_token, raw_unsubscribe_token, should_send_email).
        - New email: creates pending subscriber with 24h confirm token + unsub token;
          handles simultaneous creation races via nested savepoint + IntegrityError retry.
        - Existing confirmed subscriber: leaves row untouched and returns
          (subscriber, None, None, False) so confirmed subscribers are never downgraded.
        - Existing pending or unsubscribed subscriber: locks row and rotates confirmation
          (24h TTL) and unsubscribe tokens, returning (subscriber, raw_confirm, raw_unsub, True).
        """
        normalized_email = normalize_subscriber_email(email)
        current_time = now or timezone.now()

        with transaction.atomic():
            subscriber = (
                cls.objects.select_for_update()
                .filter(email=normalized_email)
                .first()
            )
            if subscriber is None:
                raw_confirm, confirm_hash, expires_at = issue_confirmation_token(now=current_time)
                raw_unsub, unsub_hash = issue_unsubscribe_token()
                try:
                    with transaction.atomic():
                        subscriber = cls.objects.create(
                            user=user,
                            email=normalized_email,
                            status='pending',
                            confirmation_token_hash=confirm_hash,
                            confirmation_expires_at=expires_at,
                            confirmation_email_status='pending',
                            confirmation_email_error='',
                            unsubscribe_token_hash=unsub_hash,
                            source=source,
                        )
                    return subscriber, raw_confirm, raw_unsub, True
                except IntegrityError:
                    subscriber = (
                        cls.objects.select_for_update()
                        .get(email=normalized_email)
                    )

            if subscriber.status == 'confirmed':
                return subscriber, None, None, False

            raw_confirm, raw_unsub = subscriber.prepare_pending_confirmation(
                user=user,
                now=current_time,
            )
            return subscriber, raw_confirm, raw_unsub, True

    @classmethod
    def create_pending(cls, email, *, user=None, source='about_page', now=None):
        """
        Create and persist a new pending subscriber with fresh confirmation (24h TTL)
        and unsubscribe tokens, returning (subscriber, raw_confirm_token, raw_unsubscribe_token).
        Raises IntegrityError if the email already exists; use register_subscription()
        for concurrency-safe idempotent registration.
        """
        normalized_email = normalize_subscriber_email(email)
        raw_confirm, confirm_hash, expires_at = issue_confirmation_token(now=now)
        raw_unsub, unsub_hash = issue_unsubscribe_token()
        subscriber = cls.objects.create(
            user=user,
            email=normalized_email,
            status='pending',
            confirmation_token_hash=confirm_hash,
            confirmation_expires_at=expires_at,
            confirmation_email_status='pending',
            confirmation_email_error='',
            unsubscribe_token_hash=unsub_hash,
            source=source,
        )
        return subscriber, raw_confirm, raw_unsub

    def prepare_pending_confirmation(self, *, user=None, now=None):
        """
        Atomically transition a pending (resend) or unsubscribed (fresh opt-in)
        subscriber into a fresh 24-hour confirmation cycle with rotated confirmation
        and unsubscribe tokens.

        Acquires a row lock and validates authoritative database state so a stale
        in-memory instance can never downgrade a confirmed subscriber.
        """
        current_time = now or timezone.now()
        raw_confirm, confirm_hash, expires_at = issue_confirmation_token(now=current_time)
        raw_unsub, unsub_hash = issue_unsubscribe_token()

        with transaction.atomic():
            locked = (
                type(self).objects.select_for_update()
                .filter(pk=self.pk)
                .first()
            )
            if locked is None:
                raise ValueError('Subscriber does not exist.')
            if locked.status == 'confirmed':
                self.refresh_from_db()
                raise ValueError('Confirmed subscribers cannot be reset to pending confirmation.')

            update_kwargs = {
                'status': 'pending',
                'confirmed_at': None,
                'unsubscribed_at': None,
                'confirmation_token_hash': confirm_hash,
                'confirmation_expires_at': expires_at,
                'confirmation_email_status': 'pending',
                'confirmation_email_error': '',
                'unsubscribe_token_hash': unsub_hash,
                'updated_at': current_time,
            }
            if user is not None and locked.user_id is None:
                update_kwargs['user'] = user

            updated = (
                type(self).objects.filter(pk=self.pk)
                .exclude(status='confirmed')
                .update(**update_kwargs)
            )
            if updated != 1:
                self.refresh_from_db()
                raise ValueError('Confirmed subscribers cannot be reset to pending confirmation.')

        self.refresh_from_db()
        return raw_confirm, raw_unsub

    @classmethod
    def confirm_by_token(cls, raw_token, now=None):
        """
        Authoritative, concurrency-safe confirmation entry point.
        Looks up the subscriber by domain-separated confirmation token hash under
        a row lock and returns (outcome, subscriber_or_none), where outcome is
        'confirmed', 'expired', or 'invalid'.
        """
        if not is_well_formed_raw_token(raw_token):
            return 'invalid', None

        expected_hash = hash_confirmation_token(raw_token)
        current_time = now or timezone.now()

        with transaction.atomic():
            subscriber = (
                cls.objects.select_for_update()
                .filter(confirmation_token_hash=expected_hash)
                .first()
            )
            if subscriber is None:
                return 'invalid', None

            if subscriber.status != 'pending':
                return 'invalid', subscriber

            if not verify_newsletter_token(
                subscriber.confirmation_token_hash,
                raw_token,
                TOKEN_PURPOSE_CONFIRM,
            ):
                return 'invalid', subscriber

            if subscriber.is_confirmation_expired(now=current_time):
                updated = cls.objects.filter(
                    pk=subscriber.pk,
                    status='pending',
                    confirmation_token_hash=expected_hash,
                    confirmation_expires_at__lte=current_time,
                ).update(
                    confirmation_token_hash='',
                    confirmation_expires_at=None,
                    updated_at=current_time,
                )
                if updated == 1:
                    subscriber.refresh_from_db()
                    return 'expired', subscriber
                return 'invalid', subscriber

            updated = cls.objects.filter(
                pk=subscriber.pk,
                status='pending',
                confirmation_token_hash=expected_hash,
                confirmation_expires_at__gt=current_time,
            ).update(
                status='confirmed',
                confirmed_at=current_time,
                unsubscribed_at=None,
                confirmation_token_hash='',
                confirmation_expires_at=None,
                updated_at=current_time,
            )
            if updated != 1:
                return 'invalid', subscriber

            subscriber.refresh_from_db()
            return 'confirmed', subscriber

    def confirm_with_token(self, raw_token, now=None):
        """
        Concurrency-safe single-use confirmation on an existing subscriber instance.
        Always locks and validates against authoritative database state so stale
        in-memory instances can never clear a newer rotated token or confirm an
        unsubscribed/already-confirmed row.
        Returns 'confirmed', 'expired', or 'invalid'.
        """
        if not is_well_formed_raw_token(raw_token):
            return 'invalid'

        expected_hash = hash_confirmation_token(raw_token)
        current_time = now or timezone.now()

        with transaction.atomic():
            locked = (
                type(self).objects.select_for_update()
                .filter(pk=self.pk)
                .first()
            )
            if locked is None or locked.status != 'pending' or not locked.confirmation_token_hash:
                if locked is not None:
                    self.refresh_from_db()
                return 'invalid'

            if not verify_newsletter_token(
                locked.confirmation_token_hash,
                raw_token,
                TOKEN_PURPOSE_CONFIRM,
            ):
                self.refresh_from_db()
                return 'invalid'

            if locked.is_confirmation_expired(now=current_time):
                updated = type(self).objects.filter(
                    pk=self.pk,
                    status='pending',
                    confirmation_token_hash=expected_hash,
                    confirmation_expires_at__lte=current_time,
                ).update(
                    confirmation_token_hash='',
                    confirmation_expires_at=None,
                    updated_at=current_time,
                )
                self.refresh_from_db()
                return 'expired' if updated == 1 else 'invalid'

            updated = type(self).objects.filter(
                pk=self.pk,
                status='pending',
                confirmation_token_hash=expected_hash,
                confirmation_expires_at__gt=current_time,
            ).update(
                status='confirmed',
                confirmed_at=current_time,
                unsubscribed_at=None,
                confirmation_token_hash='',
                confirmation_expires_at=None,
                updated_at=current_time,
            )
            self.refresh_from_db()
            return 'confirmed' if updated == 1 else 'invalid'

    @classmethod
    def unsubscribe_by_token(cls, raw_token, now=None):
        """
        Authoritative, concurrency-safe unsubscribe entry point.
        Looks up the subscriber by domain-separated unsubscribe token hash under
        a row lock and returns (outcome, subscriber_or_none), where outcome is
        'unsubscribed' or 'invalid'.
        """
        if not is_well_formed_raw_token(raw_token):
            return 'invalid', None

        expected_hash = hash_unsubscribe_token(raw_token)
        current_time = now or timezone.now()

        with transaction.atomic():
            subscriber = (
                cls.objects.select_for_update()
                .filter(unsubscribe_token_hash=expected_hash)
                .first()
            )
            if subscriber is None:
                return 'invalid', None

            if not verify_newsletter_token(
                subscriber.unsubscribe_token_hash,
                raw_token,
                TOKEN_PURPOSE_UNSUBSCRIBE,
            ):
                return 'invalid', subscriber

            if subscriber.status == 'unsubscribed':
                return 'unsubscribed', subscriber

            updated = cls.objects.filter(
                pk=subscriber.pk,
                unsubscribe_token_hash=expected_hash,
            ).update(
                status='unsubscribed',
                unsubscribed_at=current_time,
                confirmed_at=None,
                confirmation_token_hash='',
                confirmation_expires_at=None,
                updated_at=current_time,
            )
            if updated != 1:
                return 'invalid', subscriber

            subscriber.refresh_from_db()
            return 'unsubscribed', subscriber

    def unsubscribe_with_token(self, raw_token, now=None):
        """
        Concurrency-safe unsubscribe on an existing subscriber instance.
        Always locks and validates against authoritative database state so a stale
        unsubscribe token can never cancel a newer re-subscription cycle.
        Idempotent for already-unsubscribed rows with the active token.
        Returns 'unsubscribed' or 'invalid'.
        """
        if not is_well_formed_raw_token(raw_token):
            return 'invalid'

        expected_hash = hash_unsubscribe_token(raw_token)
        current_time = now or timezone.now()

        with transaction.atomic():
            locked = (
                type(self).objects.select_for_update()
                .filter(pk=self.pk)
                .first()
            )
            if locked is None:
                return 'invalid'

            if not verify_newsletter_token(
                locked.unsubscribe_token_hash,
                raw_token,
                TOKEN_PURPOSE_UNSUBSCRIBE,
            ):
                self.refresh_from_db()
                return 'invalid'

            if locked.status == 'unsubscribed':
                self.refresh_from_db()
                return 'unsubscribed'

            updated = type(self).objects.filter(
                pk=self.pk,
                unsubscribe_token_hash=expected_hash,
            ).update(
                status='unsubscribed',
                unsubscribed_at=current_time,
                confirmed_at=None,
                confirmation_token_hash='',
                confirmation_expires_at=None,
                updated_at=current_time,
            )
            self.refresh_from_db()
            return 'unsubscribed' if updated == 1 else 'invalid'
