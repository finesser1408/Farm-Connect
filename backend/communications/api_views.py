import logging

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
from .serializers import ContactEnquiryCreateSerializer
from .throttles import (
    ContactEnquiryAccountRateThrottle,
    ContactEnquiryGuestEmailRateThrottle,
    ContactEnquiryIPRateThrottle,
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
