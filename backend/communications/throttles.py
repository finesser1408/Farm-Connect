from rest_framework.settings import api_settings
from rest_framework.throttling import SimpleRateThrottle


class ContactEnquiryRateThrottle(SimpleRateThrottle):
    scope = 'contact_enquiry'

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
        return self.cache_format % {
            'scope': self.scope,
            'ident': self.get_ident(request),
        }
