import logging
from urllib.parse import quote

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from rest_framework import permissions, status
from rest_framework.decorators import (
    api_view,
    authentication_classes,
    permission_classes,
    throttle_classes,
)
from rest_framework.exceptions import Throttled
from rest_framework.response import Response

from backend.email_service import email_service
from .authentication import OptionalJWTAuthentication
from .models import NewsletterSubscriber
from .serializers import (
    ContactEnquiryCreateSerializer,
    NewsletterSubscribeSerializer,
    NewsletterTokenSerializer,
)
from .throttles import (
    ContactEnquiryAccountRateThrottle,
    ContactEnquiryGuestEmailRateThrottle,
    ContactEnquiryIPRateThrottle,
    NewsletterActionIPRateThrottle,
    NewsletterSubscribeEmailRateThrottle,
    NewsletterSubscribeIPRateThrottle,
)

logger = logging.getLogger(__name__)


def _sanitize_delivery_error(raw_message):
    """Map provider failures to a bounded, non-sensitive summary string."""
    text = (raw_message or '').strip()
    lowered = text.lower()
    if not text:
        return 'Email delivery failed.'
    if (
        'incomplete' in lowered
        or 'not configured' in lowered
        or 'encryption' in lowered
        or 'conflicting' in lowered
        or 'invalid' in lowered
    ):
        return 'Email provider configuration is incomplete.'
    if 'timeout' in lowered or 'timed out' in lowered:
        return 'Email delivery timed out.'
    if 'resend' in lowered:
        return 'Email provider request failed.'
    if 'smtp' in lowered or 'django' in lowered:
        return 'SMTP email delivery failed.'
    return 'Email delivery failed.'


@api_view(['POST'])
@authentication_classes([OptionalJWTAuthentication])
@permission_classes([permissions.AllowAny])
@throttle_classes([ContactEnquiryIPRateThrottle])
def create_contact_enquiry(request):
    """
    Public endpoint to submit a Contact Us enquiry.
    Applies IP-level throttling (30/hour) to all requests via view throttling,
    then applies account (5/hour per authenticated user ID) or guest-email
    (5/hour per normalised validated email) throttling strictly after validation
    and immediately before persisting the enquiry to PostgreSQL.
    """
    serializer = ContactEnquiryCreateSerializer(data=request.data)
    if not serializer.is_valid():
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    authenticated_user = (
        request.user
        if getattr(request, 'user', None) and request.user.is_authenticated
        else None
    )

    if authenticated_user is not None:
        enquiry_throttle = ContactEnquiryAccountRateThrottle()
    else:
        enquiry_throttle = ContactEnquiryGuestEmailRateThrottle(
            validated_email=serializer.validated_data['email'],
        )

    if not enquiry_throttle.allow_request(request, None):
        raise Throttled(wait=enquiry_throttle.wait())

    with transaction.atomic():
        enquiry = serializer.save(user=authenticated_user)

    recipient_email = (
        getattr(settings, 'CONTACT_FORM_NOTIFICATION_EMAIL', None)
        or getattr(settings, 'CONTACT_NOTIFICATION_EMAIL', None)
        or 'farmconnect@hpc.ac.zw'
    )

    # 1. Internal notification to FarmConnect team
    try:
        try:
            support_result = email_service.send_contact_enquiry_notification(
                enquiry=enquiry,
                recipient_email=recipient_email,
            )
            if support_result.get('success'):
                enquiry.support_email_status = 'sent'
                enquiry.support_notified_at = timezone.now()
                enquiry.support_email_error = ''
            else:
                enquiry.support_email_status = 'failed'
                enquiry.support_email_error = _sanitize_delivery_error(
                    support_result.get('message')
                )
                logger.error(
                    'Contact enquiry #%s support notification failed',
                    enquiry.pk,
                )
        except Exception:
            enquiry.support_email_status = 'failed'
            enquiry.support_email_error = 'Unexpected error while sending support notification.'
            logger.error(
                'Contact enquiry #%s support notification raised an unexpected error',
                enquiry.pk,
            )

        # 2. Customer acknowledgement email
        try:
            ack_result = email_service.send_contact_enquiry_acknowledgement(
                enquiry=enquiry,
            )
            if ack_result.get('success'):
                enquiry.acknowledgement_email_status = 'sent'
                enquiry.acknowledgement_sent_at = timezone.now()
                enquiry.acknowledgement_email_error = ''
            else:
                enquiry.acknowledgement_email_status = 'failed'
                enquiry.acknowledgement_email_error = _sanitize_delivery_error(
                    ack_result.get('message')
                )
                logger.error(
                    'Contact enquiry #%s customer acknowledgement email failed',
                    enquiry.pk,
                )
        except Exception:
            enquiry.acknowledgement_email_status = 'failed'
            enquiry.acknowledgement_email_error = (
                'Unexpected error while sending customer acknowledgement.'
            )
            logger.error(
                'Contact enquiry #%s customer acknowledgement raised an unexpected error',
                enquiry.pk,
            )
    finally:
        enquiry.save(
            update_fields=[
                'support_email_status',
                'support_notified_at',
                'support_email_error',
                'acknowledgement_email_status',
                'acknowledgement_sent_at',
                'acknowledgement_email_error',
                'updated_at',
            ]
        )

    ack_sent = enquiry.acknowledgement_email_status == 'sent'
    response_message = (
        'Thank you for contacting FarmConnect. Your enquiry has been received, '
        'and a confirmation email has been sent to your email address.'
        if ack_sent
        else (
            'Thank you for contacting FarmConnect. Your enquiry has been received '
            'and saved, though we could not send a confirmation email right now.'
        )
    )

    return Response(
        {
            'id': enquiry.pk,
            'status': enquiry.status,
            'created_at': enquiry.created_at.isoformat(),
            'acknowledgement_email_sent': ack_sent,
            'message': response_message,
        },
        status=status.HTTP_201_CREATED,
    )


NEWSLETTER_NEUTRAL_SUBSCRIBE_MESSAGE = (
    'If this email address is eligible to subscribe, a confirmation link has been '
    'sent to your inbox. Please check your email within 24 hours to confirm your '
    'subscription.'
)


def _newsletter_neutral_subscribe_response():
    return Response(
        {
            'status': 'pending_confirmation',
            'message': NEWSLETTER_NEUTRAL_SUBSCRIBE_MESSAGE,
        },
        status=status.HTTP_200_OK,
    )


def _build_newsletter_frontend_urls(raw_confirm_token, raw_unsubscribe_token):
    frontend_url = getattr(
        settings,
        'FRONTEND_URL',
        'https://farmconnect.hpc.ac.zw',
    ).rstrip('/')
    confirm_url = f"{frontend_url}/newsletter/confirm?token={quote(raw_confirm_token, safe='')}"
    unsubscribe_url = (
        f"{frontend_url}/newsletter/unsubscribe?token={quote(raw_unsubscribe_token, safe='')}"
    )
    return confirm_url, unsubscribe_url


@api_view(['POST'])
@authentication_classes([OptionalJWTAuthentication])
@permission_classes([permissions.AllowAny])
@throttle_classes([NewsletterSubscribeIPRateThrottle])
def subscribe_newsletter(request):
    """
    Public endpoint to initiate or resend a double opt-in newsletter subscription.
    Delegates subscriber creation/token rotation to NewsletterSubscriber.register_subscription(),
    persists before sending confirmation email, records internal delivery status scoped to
    the exact pending token cycle, and returns one uniform privacy-preserving neutral
    response regardless of subscriber state or SMTP outcome.
    """
    serializer = NewsletterSubscribeSerializer(data=request.data)
    if not serializer.is_valid():
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    validated_email = serializer.validated_data['email']

    email_throttle = NewsletterSubscribeEmailRateThrottle(validated_email=validated_email)
    if not email_throttle.allow_request(request, None):
        raise Throttled(wait=email_throttle.wait())

    authenticated_user = (
        request.user
        if getattr(request, 'user', None) and request.user.is_authenticated
        else None
    )

    subscriber, raw_confirm_token, raw_unsubscribe_token, should_send_email = (
        NewsletterSubscriber.register_subscription(
            email=validated_email,
            user=authenticated_user,
            source='about_page',
        )
    )

    if not should_send_email:
        return _newsletter_neutral_subscribe_response()

    confirm_url, unsubscribe_url = _build_newsletter_frontend_urls(
        raw_confirm_token,
        raw_unsubscribe_token,
    )

    delivery_status = 'failed'
    sent_at = None
    delivery_error = ''

    try:
        send_result = email_service.send_newsletter_confirmation(
            subscriber=subscriber,
            confirm_url=confirm_url,
            unsubscribe_url=unsubscribe_url,
        )
        if send_result.get('success'):
            delivery_status = 'sent'
            sent_at = timezone.now()
            delivery_error = ''
        else:
            delivery_status = 'failed'
            delivery_error = _sanitize_delivery_error(send_result.get('message'))
            logger.error(
                'Newsletter subscriber #%s confirmation email failed',
                subscriber.pk,
            )
    except Exception:
        delivery_status = 'failed'
        delivery_error = 'Unexpected error while sending confirmation email.'
        logger.error(
            'Newsletter subscriber #%s confirmation email raised an unexpected error',
            subscriber.pk,
        )
    finally:
        update_kwargs = {
            'confirmation_email_status': delivery_status,
            'confirmation_email_error': delivery_error,
            'updated_at': timezone.now(),
        }
        if sent_at is not None:
            update_kwargs['confirmation_sent_at'] = sent_at
        try:
            NewsletterSubscriber.objects.filter(
                pk=subscriber.pk,
                status='pending',
                confirmation_token_hash=subscriber.confirmation_token_hash,
            ).update(**update_kwargs)
        except Exception:
            logger.error(
                'Failed to persist confirmation delivery status for newsletter subscriber #%s',
                subscriber.pk,
            )

    return _newsletter_neutral_subscribe_response()


@api_view(['POST'])
@authentication_classes([])
@permission_classes([permissions.AllowAny])
@throttle_classes([NewsletterActionIPRateThrottle])
def confirm_newsletter_subscription(request):
    """
    Explicit POST endpoint to consume a single-use 24-hour confirmation token.
    GET requests are rejected with 405 Method Not Allowed to prevent scanner prefetching.
    """
    serializer = NewsletterTokenSerializer(data=request.data)
    if not serializer.is_valid():
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    outcome, _ = NewsletterSubscriber.confirm_by_token(
        serializer.validated_data['token'],
    )

    if outcome == 'confirmed':
        return Response(
            {
                'status': 'confirmed',
                'message': (
                    'Your FarmConnect newsletter subscription is now confirmed. '
                    'Thank you for subscribing!'
                ),
            },
            status=status.HTTP_200_OK,
        )

    if outcome == 'expired':
        return Response(
            {
                'code': 'token_expired',
                'message': (
                    'This confirmation link has expired. Confirmation links are valid '
                    'for 24 hours. Please enter your email address again to request a '
                    'new confirmation link.'
                ),
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    return Response(
        {
            'code': 'token_invalid',
            'message': 'This confirmation link is invalid or has already been used.',
        },
        status=status.HTTP_400_BAD_REQUEST,
    )


@api_view(['POST'])
@authentication_classes([])
@permission_classes([permissions.AllowAny])
@throttle_classes([NewsletterActionIPRateThrottle])
def unsubscribe_newsletter(request):
    """
    Explicit POST endpoint to unsubscribe using a dedicated unsubscribe token.
    GET requests are rejected with 405 Method Not Allowed to prevent scanner prefetching.
    """
    serializer = NewsletterTokenSerializer(data=request.data)
    if not serializer.is_valid():
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    outcome, _ = NewsletterSubscriber.unsubscribe_by_token(
        serializer.validated_data['token'],
    )

    if outcome == 'unsubscribed':
        return Response(
            {
                'status': 'unsubscribed',
                'message': 'You have been unsubscribed from FarmConnect newsletter updates.',
            },
            status=status.HTTP_200_OK,
        )

    return Response(
        {
            'code': 'token_invalid',
            'message': 'This unsubscribe link is invalid.',
        },
        status=status.HTTP_400_BAD_REQUEST,
    )
