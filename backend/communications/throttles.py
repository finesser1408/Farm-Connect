import hashlib

from rest_framework.settings import api_settings
from rest_framework.throttling import SimpleRateThrottle


UNSAFE_EMAIL_KEY_CHARS = ('\r', '\n', '\x00', ' ', '\t')


def normalize_guest_email(email):
    """
    Normalise a validated guest email address for deterministic throttling.
    Returns an empty string if the input is empty or contains unsafe characters.
    """
    if not isinstance(email, str):
        return ''
    cleaned = email.strip().lower()
    if not cleaned or any(ch in cleaned for ch in UNSAFE_EMAIL_KEY_CHARS):
        return ''
    return cleaned


class TrustedProxyIPRateThrottle(SimpleRateThrottle):
    """
    Base IP throttle that extracts the real client IP safely when
    REST_FRAMEWORK['NUM_PROXIES'] is configured (ignoring client-prepended
    X-Forwarded-For entries and empty segments).
    """

    def get_ident(self, request):
        """
        Extract client IP safely when REST_FRAMEWORK['NUM_PROXIES'] is configured
        (ignoring client-prepended X-Forwarded-For entries and empty segments).
        When NUM_PROXIES is None (unconfigured), fall back to DRF's default behavior
        rather than guessing a proxy hop count.
        """
        num_proxies = api_settings.NUM_PROXIES
        remote_addr = request.META.get('REMOTE_ADDR')
        xff = request.headers.get('x-forwarded-for')

        if num_proxies is not None:
            if num_proxies == 0 or not xff:
                return remote_addr
            addrs = [addr.strip() for addr in xff.split(',') if addr.strip()]
            if not addrs:
                return remote_addr
            return addrs[-min(num_proxies, len(addrs))]

        return super().get_ident(request)

    def get_cache_key(self, request, view):
        ident = self.get_ident(request)
        if not ident:
            return None
        return self.cache_format % {
            'scope': self.scope,
            'ident': ident,
        }


class ContactEnquiryIPRateThrottle(TrustedProxyIPRateThrottle):
    """
    Applies a 30/hour request ceiling per actual client IP across all Contact Us
    POST requests (both valid and invalid).
    """

    scope = 'contact_enquiry_ip'


class ContactEnquiryAccountRateThrottle(SimpleRateThrottle):
    """
    Applies a 5/hour validated-enquiry limit per authenticated user account
    (keyed by database user PK, independent of shared NAT IP).
    """

    scope = 'contact_enquiry_account'

    def get_cache_key(self, request, view):
        user = getattr(request, 'user', None)
        if not user or not getattr(user, 'is_authenticated', False) or user.pk is None:
            return None
        return self.cache_format % {
            'scope': self.scope,
            'ident': f'user_{user.pk}',
        }


class ContactEnquiryGuestEmailRateThrottle(SimpleRateThrottle):
    """
    Applies a 5/hour validated-enquiry limit per normalised guest email address.
    Uses a SHA-256 digest of the validated, trimmed, lowercased email so cache keys
    never contain raw user input or PII.
    """

    scope = 'contact_enquiry_guest_email'

    def __init__(self, validated_email=''):
        super().__init__()
        self.validated_email = validated_email

    def get_cache_key(self, request, view):
        normalized_email = normalize_guest_email(self.validated_email)
        if not normalized_email:
            return None
        email_digest = hashlib.sha256(normalized_email.encode('utf-8')).hexdigest()
        return self.cache_format % {
            'scope': self.scope,
            'ident': f'email_{email_digest}',
        }


# Backward-compatible alias for the view-level IP throttle
ContactEnquiryRateThrottle = ContactEnquiryIPRateThrottle


class NewsletterSubscribeIPRateThrottle(TrustedProxyIPRateThrottle):
    """
    Applies a 30/hour request ceiling per actual client IP across all
    POST /newsletter/subscribe/ requests (valid and invalid).
    """

    scope = 'newsletter_subscribe_ip'


class NewsletterSubscribeEmailRateThrottle(SimpleRateThrottle):
    """
    Applies a 3/hour limit per SHA-256 normalized subscriber email address,
    enforced strictly after serializer validation and prior to DB writes.
    """

    scope = 'newsletter_subscribe_email'

    def __init__(self, validated_email=''):
        super().__init__()
        self.validated_email = validated_email

    def get_cache_key(self, request, view):
        normalized_email = normalize_guest_email(self.validated_email)
        if not normalized_email:
            return None
        email_digest = hashlib.sha256(normalized_email.encode('utf-8')).hexdigest()
        return self.cache_format % {
            'scope': self.scope,
            'ident': f'email_{email_digest}',
        }


class NewsletterActionIPRateThrottle(TrustedProxyIPRateThrottle):
    """
    Applies a 30/hour request ceiling per actual client IP on
    POST /newsletter/confirm/ and POST /newsletter/unsubscribe/.
    """

    scope = 'newsletter_action_ip'
