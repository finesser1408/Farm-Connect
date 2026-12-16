from datetime import datetime, timedelta, timezone as dt_timezone
from email import message_from_string
from email.header import decode_header
import socket
from unittest.mock import patch

from django.conf import settings
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import override_settings
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import AccessToken

from backend.email_service import EmailService
from .admin import ContactEnquiryAdmin
from .models import ContactEnquiry
from .throttles import (
    ContactEnquiryGuestEmailRateThrottle,
    normalize_guest_email,
)

User = get_user_model()


class ContactEnquiryAPITests(APITestCase):
    def setUp(self):
        cache.clear()
        self.url = reverse('contact-enquiry-create')
        self.valid_payload = {
            'name': 'Tariro Moyo',
            'email': 'Tariro.Moyo@Example.com',
            'subject': 'Bulk produce enquiry',
            'message': 'Hello FarmConnect team, I would like to ask about ordering fresh vegetables in bulk.',
        }

    def tearDown(self):
        cache.clear()

    @patch('communications.api_views.email_service.send_contact_enquiry_acknowledgement')
    @patch('communications.api_views.email_service.send_contact_enquiry_notification')
    def test_valid_public_submission_persists_and_records_sent_statuses(
        self,
        mock_notify,
        mock_ack,
    ):
        mock_notify.return_value = {'success': True, 'message': 'Email sent successfully'}
        mock_ack.return_value = {'success': True, 'message': 'Email sent successfully'}

        response = self.client.post(self.url, self.valid_payload, format='json')

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(ContactEnquiry.objects.count(), 1)
        enquiry = ContactEnquiry.objects.first()
        self.assertIsNone(enquiry.user)
        self.assertEqual(enquiry.name, 'Tariro Moyo')
        self.assertEqual(enquiry.email, 'tariro.moyo@example.com')
        self.assertEqual(enquiry.subject, 'Bulk produce enquiry')
        self.assertEqual(enquiry.status, 'new')
        self.assertEqual(enquiry.support_email_status, 'sent')
        self.assertIsNotNone(enquiry.support_notified_at)
        self.assertEqual(enquiry.support_email_error, '')
        self.assertEqual(enquiry.acknowledgement_email_status, 'sent')
        self.assertIsNotNone(enquiry.acknowledgement_sent_at)
        self.assertEqual(enquiry.acknowledgement_email_error, '')

        self.assertEqual(response.data['id'], enquiry.pk)
        self.assertEqual(response.data['status'], 'new')
        self.assertTrue(response.data['acknowledgement_email_sent'])
        self.assertNotIn('24 hours', response.data['message'].lower())

        mock_notify.assert_called_once()
        mock_ack.assert_called_once()

    @patch('communications.api_views.email_service.send_contact_enquiry_acknowledgement')
    @patch('communications.api_views.email_service.send_contact_enquiry_notification')
    def test_authenticated_submission_links_user_with_set_null(
        self,
        mock_notify,
        mock_ack,
    ):
        mock_notify.return_value = {'success': True, 'message': 'sent'}
        mock_ack.return_value = {'success': True, 'message': 'sent'}

        user = User.objects.create_user(
            username='contact_customer',
            email='customer@example.com',
            password='StrongPassword123!',
            user_type='customer',
        )
        token = str(AccessToken.for_user(user))
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')

        response = self.client.post(self.url, self.valid_payload, format='json')

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        enquiry = ContactEnquiry.objects.get(pk=response.data['id'])
        self.assertEqual(enquiry.user, user)

        # Verify SET_NULL preserves enquiry if user record is removed
        user.delete()
        enquiry.refresh_from_db()
        self.assertIsNone(enquiry.user)

    @patch('communications.api_views.email_service.send_contact_enquiry_acknowledgement')
    @patch('communications.api_views.email_service.send_contact_enquiry_notification')
    def test_logged_out_registered_user_can_submit_without_authentication(
        self,
        mock_notify,
        mock_ack,
    ):
        mock_notify.return_value = {'success': True, 'message': 'sent'}
        mock_ack.return_value = {'success': True, 'message': 'sent'}

        User.objects.create_user(
            username='registered_logged_out',
            email='registered@example.com',
            password='StrongPassword123!',
            user_type='customer',
        )

        # Submit without any Authorization header using the registered user's email
        self.client.credentials()
        payload = {
            **self.valid_payload,
            'email': 'registered@example.com',
        }
        response = self.client.post(self.url, payload, format='json')

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertIn('id', response.data)
        self.assertTrue(response.data['acknowledgement_email_sent'])
        enquiry = ContactEnquiry.objects.get(pk=response.data['id'])
        self.assertIsNone(enquiry.user)
        self.assertEqual(enquiry.email, 'registered@example.com')
        mock_notify.assert_called_once()
        mock_ack.assert_called_once()

    @patch('communications.api_views.email_service.send_contact_enquiry_acknowledgement')
    @patch('communications.api_views.email_service.send_contact_enquiry_notification')
    def test_expired_and_malformed_jwt_do_not_block_public_submission(
        self,
        mock_notify,
        mock_ack,
    ):
        mock_notify.return_value = {'success': True, 'message': 'sent'}
        mock_ack.return_value = {'success': True, 'message': 'sent'}

        user = User.objects.create_user(
            username='expired_jwt_user',
            email='expired@example.com',
            password='StrongPassword123!',
            user_type='customer',
        )
        expired_token = AccessToken.for_user(user)
        expired_token.set_exp(lifetime=-timedelta(minutes=5))
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {str(expired_token)}')

        expired_response = self.client.post(self.url, self.valid_payload, format='json')
        self.assertEqual(expired_response.status_code, status.HTTP_201_CREATED)
        expired_enquiry = ContactEnquiry.objects.get(pk=expired_response.data['id'])
        self.assertIsNone(expired_enquiry.user)

        self.client.credentials(HTTP_AUTHORIZATION='Bearer not-a-valid-jwt-token')
        malformed_response = self.client.post(self.url, self.valid_payload, format='json')
        self.assertEqual(malformed_response.status_code, status.HTTP_201_CREATED)
        malformed_enquiry = ContactEnquiry.objects.get(pk=malformed_response.data['id'])
        self.assertIsNone(malformed_enquiry.user)

    def test_missing_required_fields_rejected(self):
        response = self.client.post(self.url, {}, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        for field in ('name', 'email', 'subject', 'message'):
            self.assertIn(field, response.data)
        self.assertEqual(ContactEnquiry.objects.count(), 0)

    def test_invalid_email_rejected(self):
        payload = {**self.valid_payload, 'email': 'not-an-email'}
        response = self.client.post(self.url, payload, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('email', response.data)
        self.assertEqual(ContactEnquiry.objects.count(), 0)

    def test_excessive_field_lengths_rejected(self):
        payload = {
            'name': 'A' * 121,
            'email': 'valid@example.com',
            'subject': 'S' * 161,
            'message': 'M' * 4001,
        }
        response = self.client.post(self.url, payload, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('name', response.data)
        self.assertIn('subject', response.data)
        self.assertIn('message', response.data)
        self.assertEqual(ContactEnquiry.objects.count(), 0)

    def test_header_injection_attempts_rejected(self):
        for field, bad_value in (
            ('name', 'Attacker\r\nBcc: victim@example.com'),
            ('email', 'attacker@example.com\nBcc: victim@example.com'),
            ('subject', 'Hello\r\nContent-Type: text/html'),
            ('message', 'Valid text with null\x00byte inside'),
        ):
            payload = {**self.valid_payload, field: bad_value}
            response = self.client.post(self.url, payload, format='json')
            self.assertEqual(
                response.status_code,
                status.HTTP_400_BAD_REQUEST,
                f'Expected 400 for header injection in {field}',
            )
            self.assertIn(field, response.data)

        self.assertEqual(ContactEnquiry.objects.count(), 0)

    @patch('communications.api_views.email_service.send_contact_enquiry_acknowledgement')
    @patch('communications.api_views.email_service.send_contact_enquiry_notification')
    def test_email_failures_preserve_saved_enquiry_and_record_sanitized_errors(
        self,
        mock_notify,
        mock_ack,
    ):
        mock_notify.return_value = {
            'success': False,
            'message': 'SMTP auth failed with secret-password-123 at 10.0.0.1',
        }
        mock_ack.side_effect = RuntimeError('smtp.internal password=supersecret')

        response = self.client.post(self.url, self.valid_payload, format='json')

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(ContactEnquiry.objects.count(), 1)
        enquiry = ContactEnquiry.objects.first()

        self.assertEqual(enquiry.support_email_status, 'failed')
        self.assertIsNone(enquiry.support_notified_at)
        self.assertEqual(enquiry.support_email_error, 'SMTP email delivery failed.')
        self.assertNotIn('secret-password-123', enquiry.support_email_error)

        self.assertEqual(enquiry.acknowledgement_email_status, 'failed')
        self.assertIsNone(enquiry.acknowledgement_sent_at)
        self.assertNotIn('supersecret', enquiry.acknowledgement_email_error)

        self.assertFalse(response.data['acknowledgement_email_sent'])
        self.assertNotIn('secret-password-123', str(response.data))
        self.assertNotIn('supersecret', str(response.data))

    @patch('communications.api_views.email_service.send_contact_enquiry_acknowledgement')
    @patch('communications.api_views.email_service.send_contact_enquiry_notification')
    def test_contact_submission_throttling(self, mock_notify, mock_ack):
        mock_notify.return_value = {'success': True, 'message': 'sent'}
        mock_ack.return_value = {'success': True, 'message': 'sent'}

        responses = [
            self.client.post(self.url, self.valid_payload, format='json')
            for _ in range(6)
        ]

        self.assertTrue(
            all(r.status_code == status.HTTP_201_CREATED for r in responses[:5])
        )
        self.assertEqual(responses[5].status_code, status.HTTP_429_TOO_MANY_REQUESTS)
        self.assertEqual(ContactEnquiry.objects.count(), 5)

    @patch('communications.api_views.email_service.send_contact_enquiry_acknowledgement')
    @patch('communications.api_views.email_service.send_contact_enquiry_notification')
    def test_guest_email_quota_is_normalised_and_isolated_behind_shared_nat(
        self,
        mock_notify,
        mock_ack,
    ):
        mock_notify.return_value = {'success': True, 'message': 'sent'}
        mock_ack.return_value = {'success': True, 'message': 'sent'}

        drf_settings = {**settings.REST_FRAMEWORK, 'NUM_PROXIES': 2}
        shared_nat_xff = '192.168.50.1, 192.168.50.119'
        with override_settings(REST_FRAMEWORK=drf_settings):
            guest_a_variants = [
                'Guest.A@Example.com',
                '  guest.a@example.com  ',
                'GUEST.A@EXAMPLE.COM',
                'guest.a@example.com',
                ' Guest.A@example.COM ',
                'guest.a@example.com',
            ]
            guest_a_responses = [
                self.client.post(
                    self.url,
                    {**self.valid_payload, 'email': email_variant},
                    format='json',
                    HTTP_X_FORWARDED_FOR=shared_nat_xff,
                )
                for email_variant in guest_a_variants
            ]
            self.assertTrue(
                all(r.status_code == status.HTTP_201_CREATED for r in guest_a_responses[:5])
            )
            self.assertEqual(guest_a_responses[5].status_code, status.HTTP_429_TOO_MANY_REQUESTS)

            # Guest B behind the exact same shared NAT IP retains a full independent 5/hour allowance
            guest_b_responses = [
                self.client.post(
                    self.url,
                    {**self.valid_payload, 'email': 'guest.b@example.com'},
                    format='json',
                    HTTP_X_FORWARDED_FOR=shared_nat_xff,
                )
                for _ in range(6)
            ]
            self.assertTrue(
                all(r.status_code == status.HTTP_201_CREATED for r in guest_b_responses[:5])
            )
            self.assertEqual(guest_b_responses[5].status_code, status.HTTP_429_TOO_MANY_REQUESTS)
            self.assertEqual(ContactEnquiry.objects.count(), 10)

    @patch('communications.api_views.email_service.send_contact_enquiry_acknowledgement')
    @patch('communications.api_views.email_service.send_contact_enquiry_notification')
    def test_shared_nat_ip_ceiling_blocks_excessive_requests_after_30(
        self,
        mock_notify,
        mock_ack,
    ):
        mock_notify.return_value = {'success': True, 'message': 'sent'}
        mock_ack.return_value = {'success': True, 'message': 'sent'}

        drf_settings = {**settings.REST_FRAMEWORK, 'NUM_PROXIES': 2}
        shared_nat_xff = '192.168.50.1, 192.168.50.119'
        with override_settings(REST_FRAMEWORK=drf_settings):
            # 6 distinct guests * 5 enquiries each = 30 valid enquiries behind one shared NAT IP
            responses = [
                self.client.post(
                    self.url,
                    {**self.valid_payload, 'email': f'guest{idx // 5}@example.com'},
                    format='json',
                    HTTP_X_FORWARDED_FOR=shared_nat_xff,
                )
                for idx in range(30)
            ]
            self.assertTrue(
                all(r.status_code == status.HTTP_201_CREATED for r in responses)
            )

            # Request #31 from the same shared IP is blocked by the 30/hour IP ceiling
            blocked_response = self.client.post(
                self.url,
                {**self.valid_payload, 'email': 'guest_fresh@example.com'},
                format='json',
                HTTP_X_FORWARDED_FOR=shared_nat_xff,
            )
            self.assertEqual(blocked_response.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

            # A visitor from a different real client IP behind the same 2 proxies is unaffected
            other_ip_response = self.client.post(
                self.url,
                {**self.valid_payload, 'email': 'external_visitor@example.com'},
                format='json',
                HTTP_X_FORWARDED_FOR='203.0.113.99, 192.168.50.119',
            )
            self.assertEqual(other_ip_response.status_code, status.HTTP_201_CREATED)

    @patch('communications.api_views.email_service.send_contact_enquiry_acknowledgement')
    @patch('communications.api_views.email_service.send_contact_enquiry_notification')
    def test_authenticated_account_quotas_are_independent_behind_shared_nat(
        self,
        mock_notify,
        mock_ack,
    ):
        mock_notify.return_value = {'success': True, 'message': 'sent'}
        mock_ack.return_value = {'success': True, 'message': 'sent'}

        user_1 = User.objects.create_user(
            username='nat_user_1',
            email='nat1@example.com',
            password='StrongPassword123!',
            user_type='customer',
        )
        user_2 = User.objects.create_user(
            username='nat_user_2',
            email='nat2@example.com',
            password='StrongPassword123!',
            user_type='customer',
        )

        drf_settings = {**settings.REST_FRAMEWORK, 'NUM_PROXIES': 2}
        shared_nat_xff = '192.168.50.1, 192.168.50.119'
        with override_settings(REST_FRAMEWORK=drf_settings):
            # User 1 varies submitted form email but is still capped at 5/hour by account ID
            self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {str(AccessToken.for_user(user_1))}')
            user_1_responses = [
                self.client.post(
                    self.url,
                    {**self.valid_payload, 'email': f'user1_alias{idx}@example.com'},
                    format='json',
                    HTTP_X_FORWARDED_FOR=shared_nat_xff,
                )
                for idx in range(6)
            ]
            self.assertTrue(
                all(r.status_code == status.HTTP_201_CREATED for r in user_1_responses[:5])
            )
            self.assertEqual(user_1_responses[5].status_code, status.HTTP_429_TOO_MANY_REQUESTS)

            # User 2 on the same shared NAT IP has an independent 5/hour account quota
            self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {str(AccessToken.for_user(user_2))}')
            user_2_responses = [
                self.client.post(
                    self.url,
                    {**self.valid_payload, 'email': 'nat2@example.com'},
                    format='json',
                    HTTP_X_FORWARDED_FOR=shared_nat_xff,
                )
                for _ in range(6)
            ]
            self.assertTrue(
                all(r.status_code == status.HTTP_201_CREATED for r in user_2_responses[:5])
            )
            self.assertEqual(user_2_responses[5].status_code, status.HTTP_429_TOO_MANY_REQUESTS)

    @patch('communications.api_views.email_service.send_contact_enquiry_acknowledgement')
    @patch('communications.api_views.email_service.send_contact_enquiry_notification')
    def test_authenticated_and_guest_quotas_are_independent(
        self,
        mock_notify,
        mock_ack,
    ):
        mock_notify.return_value = {'success': True, 'message': 'sent'}
        mock_ack.return_value = {'success': True, 'message': 'sent'}

        user = User.objects.create_user(
            username='shared_email_user',
            email='shared@example.com',
            password='StrongPassword123!',
            user_type='customer',
        )

        drf_settings = {**settings.REST_FRAMEWORK, 'NUM_PROXIES': 2}
        shared_nat_xff = '192.168.50.1, 192.168.50.119'
        with override_settings(REST_FRAMEWORK=drf_settings):
            # Guest exhausts 5/hour email quota for shared@example.com
            self.client.credentials()
            guest_responses = [
                self.client.post(
                    self.url,
                    {**self.valid_payload, 'email': 'shared@example.com'},
                    format='json',
                    HTTP_X_FORWARDED_FOR=shared_nat_xff,
                )
                for _ in range(6)
            ]
            self.assertTrue(
                all(r.status_code == status.HTTP_201_CREATED for r in guest_responses[:5])
            )
            self.assertEqual(guest_responses[5].status_code, status.HTTP_429_TOO_MANY_REQUESTS)

            # Authenticated user on the same IP retains an independent 5/hour account quota
            self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {str(AccessToken.for_user(user))}')
            auth_responses = [
                self.client.post(
                    self.url,
                    {**self.valid_payload, 'email': 'shared@example.com'},
                    format='json',
                    HTTP_X_FORWARDED_FOR=shared_nat_xff,
                )
                for _ in range(6)
            ]
            self.assertTrue(
                all(r.status_code == status.HTTP_201_CREATED for r in auth_responses[:5])
            )
            self.assertEqual(auth_responses[5].status_code, status.HTTP_429_TOO_MANY_REQUESTS)

    @patch('communications.api_views.email_service.send_contact_enquiry_acknowledgement')
    @patch('communications.api_views.email_service.send_contact_enquiry_notification')
    def test_invalid_submissions_do_not_consume_enquiry_quota_but_consume_ip_quota(
        self,
        mock_notify,
        mock_ack,
    ):
        mock_notify.return_value = {'success': True, 'message': 'sent'}
        mock_ack.return_value = {'success': True, 'message': 'sent'}

        drf_settings = {**settings.REST_FRAMEWORK, 'NUM_PROXIES': 2}
        invalid_payload = {
            'name': 'T',
            'email': 'not-an-email',
            'subject': 'Hi',
            'message': 'Too short',
        }
        user = User.objects.create_user(
            username='invalid_quota_user',
            email='valid_user@example.com',
            password='StrongPassword123!',
            user_type='customer',
        )

        with override_settings(REST_FRAMEWORK=drf_settings):
            # 1. Guest: 10 invalid 400s do not consume the 5/hour guest-email quota
            guest_xff = '203.0.113.10, 192.168.50.119'
            for _ in range(10):
                bad_res = self.client.post(
                    self.url,
                    {**invalid_payload, 'email': 'guest.valid@example.com'},
                    format='json',
                    HTTP_X_FORWARDED_FOR=guest_xff,
                )
                self.assertEqual(bad_res.status_code, status.HTTP_400_BAD_REQUEST)

            guest_valid_responses = [
                self.client.post(
                    self.url,
                    {**self.valid_payload, 'email': 'guest.valid@example.com'},
                    format='json',
                    HTTP_X_FORWARDED_FOR=guest_xff,
                )
                for _ in range(6)
            ]
            self.assertTrue(
                all(r.status_code == status.HTTP_201_CREATED for r in guest_valid_responses[:5])
            )
            self.assertEqual(guest_valid_responses[5].status_code, status.HTTP_429_TOO_MANY_REQUESTS)

            # 2. Authenticated user: 10 invalid 400s do not consume the 5/hour account quota
            auth_xff = '203.0.113.11, 192.168.50.119'
            self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {str(AccessToken.for_user(user))}')
            for _ in range(10):
                bad_res = self.client.post(
                    self.url,
                    invalid_payload,
                    format='json',
                    HTTP_X_FORWARDED_FOR=auth_xff,
                )
                self.assertEqual(bad_res.status_code, status.HTTP_400_BAD_REQUEST)

            auth_valid_responses = [
                self.client.post(
                    self.url,
                    {**self.valid_payload, 'email': 'valid_user@example.com'},
                    format='json',
                    HTTP_X_FORWARDED_FOR=auth_xff,
                )
                for _ in range(6)
            ]
            self.assertTrue(
                all(r.status_code == status.HTTP_201_CREATED for r in auth_valid_responses[:5])
            )
            self.assertEqual(auth_valid_responses[5].status_code, status.HTTP_429_TOO_MANY_REQUESTS)

            # 3. IP ceiling: 30 invalid 400s exhaust the 30/hour IP quota and block request #31
            self.client.credentials()
            flood_xff = '203.0.113.12, 192.168.50.119'
            for _ in range(30):
                bad_res = self.client.post(
                    self.url,
                    invalid_payload,
                    format='json',
                    HTTP_X_FORWARDED_FOR=flood_xff,
                )
                self.assertEqual(bad_res.status_code, status.HTTP_400_BAD_REQUEST)

            blocked_after_invalid_flood = self.client.post(
                self.url,
                {**self.valid_payload, 'email': 'fresh_after_flood@example.com'},
                format='json',
                HTTP_X_FORWARDED_FOR=flood_xff,
            )
            self.assertEqual(
                blocked_after_invalid_flood.status_code,
                status.HTTP_429_TOO_MANY_REQUESTS,
            )

    @patch('communications.api_views.email_service.send_contact_enquiry_acknowledgement')
    @patch('communications.api_views.email_service.send_contact_enquiry_notification')
    def test_trusted_proxy_num_proxies_prevents_xff_spoofing_bypass(
        self,
        mock_notify,
        mock_ack,
    ):
        mock_notify.return_value = {'success': True, 'message': 'sent'}
        mock_ack.return_value = {'success': True, 'message': 'sent'}

        drf_settings = {**settings.REST_FRAMEWORK, 'NUM_PROXIES': 2}
        with override_settings(REST_FRAMEWORK=drf_settings):
            # Attacker varies both client-prepended X-Forwarded-For and guest email on every request,
            # while the two trusted proxies (CloudPanel + farmconnect-nginx) append
            # the real client IP (203.0.113.50) and proxy IP (192.168.50.119).
            responses = [
                self.client.post(
                    self.url,
                    {**self.valid_payload, 'email': f'spoof{idx}@example.com'},
                    format='json',
                    HTTP_X_FORWARDED_FOR=f'198.51.100.{idx}, , 203.0.113.50, 192.168.50.119',
                )
                for idx in range(31)
            ]
            self.assertTrue(
                all(r.status_code == status.HTTP_201_CREATED for r in responses[:30])
            )
            self.assertEqual(responses[30].status_code, status.HTTP_429_TOO_MANY_REQUESTS)

            # A different real client IP behind the same trusted proxies is not blocked
            other_client_response = self.client.post(
                self.url,
                {**self.valid_payload, 'email': 'other_client@example.com'},
                format='json',
                HTTP_X_FORWARDED_FOR='203.0.113.99, 192.168.50.119',
            )
            self.assertEqual(other_client_response.status_code, status.HTTP_201_CREATED)

    @patch('communications.api_views.email_service.send_contact_enquiry_acknowledgement')
    @patch('communications.api_views.email_service.send_contact_enquiry_notification')
    def test_num_proxies_zero_ignores_xff_header(self, mock_notify, mock_ack):
        mock_notify.return_value = {'success': True, 'message': 'sent'}
        mock_ack.return_value = {'success': True, 'message': 'sent'}

        drf_settings = {**settings.REST_FRAMEWORK, 'NUM_PROXIES': 0}
        with override_settings(REST_FRAMEWORK=drf_settings):
            responses = [
                self.client.post(
                    self.url,
                    {**self.valid_payload, 'email': f'direct{idx}@example.com'},
                    format='json',
                    REMOTE_ADDR='203.0.113.77',
                    HTTP_X_FORWARDED_FOR=f'10.0.0.{idx}',
                )
                for idx in range(31)
            ]
            self.assertTrue(
                all(r.status_code == status.HTTP_201_CREATED for r in responses[:30])
            )
            self.assertEqual(responses[30].status_code, status.HTTP_429_TOO_MANY_REQUESTS)

    def test_guest_email_throttle_key_normalises_and_rejects_unsafe_inputs(self):
        self.assertEqual(normalize_guest_email('  User.Name@Example.COM  '), 'user.name@example.com')
        self.assertEqual(normalize_guest_email(''), '')
        self.assertEqual(normalize_guest_email('   '), '')
        self.assertEqual(normalize_guest_email('bad\r\n@example.com'), '')
        self.assertEqual(normalize_guest_email('bad @example.com'), '')
        self.assertEqual(normalize_guest_email(None), '')

        throttle_upper = ContactEnquiryGuestEmailRateThrottle('  User@Example.COM ')
        throttle_lower = ContactEnquiryGuestEmailRateThrottle('user@example.com')
        key_upper = throttle_upper.get_cache_key(None, None)
        key_lower = throttle_lower.get_cache_key(None, None)
        self.assertEqual(key_upper, key_lower)
        self.assertNotIn('user@example.com', key_upper)

        unsafe_throttle = ContactEnquiryGuestEmailRateThrottle('evil\nheader@example.com')
        self.assertIsNone(unsafe_throttle.get_cache_key(None, None))

    @override_settings(
        DEBUG=False,
        PASSWORD_RESET_EMAIL_PROVIDER='smtp',
        CONTACT_FORM_EMAIL_PROVIDER='',
        EMAIL_HOST='mails.hpc.ac.zw',
        EMAIL_PORT=465,
        EMAIL_USE_TLS=False,
        EMAIL_USE_SSL=True,
        EMAIL_HOST_USER='farmconnect@hpc.ac.zw',
        EMAIL_HOST_PASSWORD='test-smtp-password',
        DEFAULT_FROM_EMAIL='farmconnect@hpc.ac.zw',
        CONTACT_FORM_DEFAULT_FROM_EMAIL='',
        CONTACT_FORM_NOTIFICATION_EMAIL='farmconnect@hpc.ac.zw',
        CONTACT_NOTIFICATION_EMAIL='farmconnect@hpc.ac.zw',
        EMAIL_TIMEOUT=15,
        CONTACT_FORM_EMAIL_TIMEOUT=8,
        CONTACT_EMAIL_TIMEOUT=8,
    )
    @patch('backend.email_service.smtplib.SMTP_SSL')
    def test_smtp_timeout_on_one_email_preserves_enquiry_classifies_timeout_and_sends_second(
        self,
        mock_smtp_ssl,
    ):
        server = mock_smtp_ssl.return_value.__enter__.return_value
        # First SMTP attempt (support notification) times out; second (customer ack) succeeds
        mock_smtp_ssl.side_effect = [
            socket.timeout('timed out'),
            mock_smtp_ssl.return_value,
        ]

        response = self.client.post(self.url, self.valid_payload, format='json')

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(ContactEnquiry.objects.count(), 1)
        enquiry = ContactEnquiry.objects.first()

        self.assertEqual(enquiry.support_email_status, 'failed')
        self.assertEqual(enquiry.support_email_error, 'Email delivery timed out.')
        self.assertIsNone(enquiry.support_notified_at)

        self.assertEqual(enquiry.acknowledgement_email_status, 'sent')
        self.assertIsNotNone(enquiry.acknowledgement_sent_at)
        self.assertEqual(enquiry.acknowledgement_email_error, '')
        self.assertTrue(response.data['acknowledgement_email_sent'])
        server.sendmail.assert_called_once()

    @override_settings(
        DEBUG=False,
        PASSWORD_RESET_EMAIL_PROVIDER='smtp',
        CONTACT_FORM_EMAIL_PROVIDER='',
        EMAIL_HOST='mails.hpc.ac.zw',
        EMAIL_PORT=465,
        EMAIL_USE_TLS=False,
        EMAIL_USE_SSL=True,
        EMAIL_HOST_USER='farmconnect@hpc.ac.zw',
        EMAIL_HOST_PASSWORD='test-smtp-password',
        DEFAULT_FROM_EMAIL='farmconnect@hpc.ac.zw',
        CONTACT_FORM_DEFAULT_FROM_EMAIL='',
        CONTACT_FORM_NOTIFICATION_EMAIL='farmconnect@hpc.ac.zw',
        CONTACT_NOTIFICATION_EMAIL='farmconnect@hpc.ac.zw',
        CONTACT_FORM_EMAIL_TIMEOUT=8,
        CONTACT_EMAIL_TIMEOUT=8,
    )
    @patch('backend.email_service.smtplib.SMTP_SSL')
    def test_acknowledgement_timeout_returns_partial_success_with_accurate_status(
        self,
        mock_smtp_ssl,
    ):
        # First SMTP attempt (support notification) succeeds; second (customer ack) times out
        mock_smtp_ssl.side_effect = [
            mock_smtp_ssl.return_value,
            TimeoutError('connection timed out'),
        ]

        response = self.client.post(self.url, self.valid_payload, format='json')

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        enquiry = ContactEnquiry.objects.get(pk=response.data['id'])
        self.assertEqual(enquiry.support_email_status, 'sent')
        self.assertEqual(enquiry.acknowledgement_email_status, 'failed')
        self.assertEqual(enquiry.acknowledgement_email_error, 'Email delivery timed out.')
        self.assertFalse(response.data['acknowledgement_email_sent'])
        self.assertIn('could not send a confirmation email', response.data['message'].lower())

    def test_contact_enquiry_registered_in_django_admin_without_hard_delete_block(self):
        self.assertIn(ContactEnquiry, admin.site._registry)
        model_admin = admin.site._registry[ContactEnquiry]
        self.assertIsInstance(model_admin, ContactEnquiryAdmin)

        superuser = User.objects.create_superuser(
            username='comm_admin',
            email='comm-admin@example.com',
            password='StrongPassword123!',
        )

        class DummyRequest:
            user = superuser

        self.assertTrue(model_admin.has_delete_permission(DummyRequest()))


class ContactEmailServiceTests(APITestCase):
    def setUp(self):
        self.email_service = EmailService()
        self.enquiry = ContactEnquiry.objects.create(
            name='Rudo <script>alert(1)</script> Chipo',
            email='rudo@example.com',
            subject='Question & <b>Pricing</b>',
            message='Hello <b>Team</b>,\nCan I enquire about tomatoes & onions?',
        )

    @override_settings(
        DEBUG=False,
        PASSWORD_RESET_EMAIL_PROVIDER='smtp',
        CONTACT_FORM_EMAIL_PROVIDER='',
        EMAIL_HOST='mails.hpc.ac.zw',
        EMAIL_PORT=465,
        EMAIL_USE_TLS=False,
        EMAIL_USE_SSL=True,
        EMAIL_HOST_USER='farmconnect@hpc.ac.zw',
        EMAIL_HOST_PASSWORD='test-smtp-password',
        DEFAULT_FROM_EMAIL='farmconnect@hpc.ac.zw',
        CONTACT_FORM_DEFAULT_FROM_EMAIL='',
        CONTACT_FORM_NOTIFICATION_EMAIL='farmconnect@hpc.ac.zw',
        CONTACT_NOTIFICATION_EMAIL='farmconnect@hpc.ac.zw',
        EMAIL_TIMEOUT=15,
        CONTACT_FORM_EMAIL_TIMEOUT=8,
        CONTACT_EMAIL_TIMEOUT=8,
    )
    @patch('backend.email_service.smtplib.SMTP_SSL')
    def test_internal_notification_uses_smtp_reply_to_and_escapes_html(self, mock_smtp_ssl):
        server = mock_smtp_ssl.return_value.__enter__.return_value

        result = self.email_service.send_contact_enquiry_notification(self.enquiry)

        self.assertTrue(result['success'])
        mock_smtp_ssl.assert_called_once()
        args, kwargs = mock_smtp_ssl.call_args
        self.assertEqual(args, ('mails.hpc.ac.zw', 465))
        self.assertEqual(kwargs['timeout'], 8)
        server.login.assert_called_once_with('farmconnect@hpc.ac.zw', 'test-smtp-password')

        from_addr, to_addrs, raw_message = server.sendmail.call_args[0]
        self.assertEqual(from_addr, 'farmconnect@hpc.ac.zw')
        self.assertEqual(to_addrs, ['farmconnect@hpc.ac.zw'])
        self.assertIn('Reply-To: rudo@example.com', raw_message)
        self.assertIn('Subject: [FarmConnect Contact] Question & <b>Pricing</b>', raw_message)

    @override_settings(
        DEBUG=False,
        PASSWORD_RESET_EMAIL_PROVIDER='smtp',
        CONTACT_FORM_EMAIL_PROVIDER='',
        EMAIL_HOST='mails.hpc.ac.zw',
        EMAIL_PORT=465,
        EMAIL_USE_TLS=False,
        EMAIL_USE_SSL=True,
        EMAIL_HOST_USER='farmconnect@hpc.ac.zw',
        EMAIL_HOST_PASSWORD='test-smtp-password',
        DEFAULT_FROM_EMAIL='farmconnect@hpc.ac.zw',
        CONTACT_FORM_DEFAULT_FROM_EMAIL='',
        CONTACT_FORM_NOTIFICATION_EMAIL='farmconnect@hpc.ac.zw',
        CONTACT_NOTIFICATION_EMAIL='farmconnect@hpc.ac.zw',
        EMAIL_TIMEOUT=15,
        CONTACT_FORM_EMAIL_TIMEOUT=8,
        CONTACT_EMAIL_TIMEOUT=8,
    )
    @patch('backend.email_service.smtplib.SMTP_SSL')
    def test_non_ascii_utf8_subject_is_rfc2047_encoded_and_password_reset_keeps_default_timeout(
        self,
        mock_smtp_ssl,
    ):
        server = mock_smtp_ssl.return_value.__enter__.return_value
        utf8_enquiry = ContactEnquiry.objects.create(
            name='Tendai M.',
            email='tendai@example.com',
            subject='Produce — Café & Ñoño Inquiry',
            message='Testing UTF-8 characters in email subject headers.',
        )

        result = self.email_service.send_contact_enquiry_notification(utf8_enquiry)
        self.assertTrue(result['success'])
        self.assertEqual(mock_smtp_ssl.call_args.kwargs['timeout'], 8)

        raw_message = server.sendmail.call_args[0][2]
        parsed = message_from_string(raw_message)
        self.assertEqual(parsed['Reply-To'], 'tendai@example.com')
        self.assertIn('=?utf-8?', parsed['Subject'].lower())

        decoded_parts = decode_header(parsed['Subject'])
        decoded_subject = ''.join(
            part.decode(charset or 'ascii') if isinstance(part, bytes) else part
            for part, charset in decoded_parts
        )
        self.assertEqual(
            decoded_subject,
            '[FarmConnect Contact] Produce — Café & Ñoño Inquiry',
        )

        # Verify password reset preserves EMAIL_TIMEOUT (15s), not CONTACT_EMAIL_TIMEOUT (8s)
        reset_result = self.email_service.send_password_reset(
            'tendai@example.com',
            'Tendai',
            'https://farmconnect.hpc.ac.zw/password-reset/confirm/uid/token/',
        )
        self.assertTrue(reset_result['success'])
        self.assertEqual(mock_smtp_ssl.call_args.kwargs['timeout'], 15)

    @override_settings(
        DEBUG=True,
        TIME_ZONE='Africa/Harare',
        PASSWORD_RESET_EMAIL_PROVIDER='django',
        CONTACT_FORM_EMAIL_PROVIDER='',
        DEFAULT_FROM_EMAIL='dev@example.com',
        CONTACT_FORM_DEFAULT_FROM_EMAIL='',
        CONTACT_FORM_NOTIFICATION_EMAIL='farmconnect@hpc.ac.zw',
        CONTACT_NOTIFICATION_EMAIL='farmconnect@hpc.ac.zw',
        CONTACT_FORM_EMAIL_TIMEOUT=8,
        CONTACT_EMAIL_TIMEOUT=8,
    )
    def test_timestamp_formatting_matches_configured_timezone_without_hardcoded_utc(self):
        fixed_utc = datetime(2026, 12, 14, 13, 15, tzinfo=dt_timezone.utc)
        ContactEnquiry.objects.filter(pk=self.enquiry.pk).update(created_at=fixed_utc)
        self.enquiry.refresh_from_db()

        with patch('backend.email_service.get_connection') as mock_conn, patch(
            'backend.email_service.EmailMultiAlternatives'
        ) as mock_cls:
            instance = mock_cls.return_value
            instance.send.return_value = 1

            notify_result = self.email_service.send_contact_enquiry_notification(self.enquiry)
            self.assertTrue(notify_result['success'])
            mock_conn.assert_called_once_with(timeout=8, fail_silently=False)

            notify_body = mock_cls.call_args.kwargs['body']
            self.assertIn('2026-12-14 15:15 CAT', notify_body)
            self.assertNotIn('15:15 UTC', notify_body)

            ack_result = self.email_service.send_contact_enquiry_acknowledgement(self.enquiry)
            self.assertTrue(ack_result['success'])
            ack_body = mock_cls.call_args.kwargs['body']
            self.assertIn('2026-12-14 15:15 CAT', ack_body)
            self.assertNotIn('15:15 UTC', ack_body)

    @override_settings(
        DEBUG=True,
        PASSWORD_RESET_EMAIL_PROVIDER='django',
        CONTACT_FORM_EMAIL_PROVIDER='',
        DEFAULT_FROM_EMAIL='dev@example.com',
        CONTACT_FORM_DEFAULT_FROM_EMAIL='',
        CONTACT_FORM_NOTIFICATION_EMAIL='farmconnect@hpc.ac.zw',
        CONTACT_NOTIFICATION_EMAIL='farmconnect@hpc.ac.zw',
    )
    @patch('backend.email_service.EmailMultiAlternatives.send', return_value=1)
    def test_development_django_provider_routes_notification_and_acknowledgement(self, mock_send):
        with patch('backend.email_service.EmailMultiAlternatives') as mock_cls:
            instance = mock_cls.return_value
            instance.send.return_value = 1

            notify_result = self.email_service.send_contact_enquiry_notification(self.enquiry)
            self.assertTrue(notify_result['success'])

            notify_kwargs = mock_cls.call_args.kwargs
            self.assertEqual(notify_kwargs['to'], ['farmconnect@hpc.ac.zw'])
            self.assertEqual(notify_kwargs['reply_to'], ['rudo@example.com'])
            self.assertIn('Rudo <script>alert(1)</script> Chipo', notify_kwargs['body'])
            self.assertIn('tomatoes & onions?', notify_kwargs['body'])

            html_alternative = instance.attach_alternative.call_args[0][0]
            self.assertNotIn('<script>alert(1)</script>', html_alternative)
            self.assertIn('&lt;script&gt;alert(1)&lt;/script&gt;', html_alternative)
            self.assertIn('&lt;b&gt;Team&lt;/b&gt;', html_alternative)

            ack_result = self.email_service.send_contact_enquiry_acknowledgement(self.enquiry)
            self.assertTrue(ack_result['success'])

            ack_kwargs = mock_cls.call_args.kwargs
            self.assertEqual(ack_kwargs['to'], ['rudo@example.com'])
            self.assertEqual(ack_kwargs['reply_to'], ['farmconnect@hpc.ac.zw'])
            self.assertIn(f'#{self.enquiry.pk}', ack_kwargs['body'])
            self.assertNotIn('24 hours', ack_kwargs['body'].lower())
            self.assertNotIn('48 hours', ack_kwargs['body'].lower())
            self.assertNotIn('business day', ack_kwargs['body'].lower())

            ack_html = instance.attach_alternative.call_args[0][0]
            self.assertNotIn('<script>alert(1)</script>', ack_html)
            self.assertIn('&lt;script&gt;alert(1)&lt;/script&gt;', ack_html)


class DedicatedContactSMTPConfigTests(APITestCase):
    """FC-032A4A: Dedicated Contact Us SMTP isolation & production fallback tests."""

    def setUp(self):
        cache.clear()
        self.email_service = EmailService()
        self.url = reverse('contact-enquiry-create')
        self.enquiry = ContactEnquiry.objects.create(
            name='Chipo Moyo',
            email='chipo.moyo@example.com',
            subject='Wholesale produce question',
            message='Hello FarmConnect team, please advise on seasonal produce listings.',
        )

    def tearDown(self):
        cache.clear()

    @override_settings(
        DEBUG=True,
        # Existing dev Gmail SMTP for password resets (must remain untouched)
        PASSWORD_RESET_EMAIL_PROVIDER='django',
        EMAIL_HOST='smtp.gmail.com',
        EMAIL_PORT=587,
        EMAIL_USE_TLS=True,
        EMAIL_USE_SSL=False,
        EMAIL_HOST_USER='dev-gmail-user@gmail.com',
        EMAIL_HOST_PASSWORD='dev-gmail-app-password',
        DEFAULT_FROM_EMAIL='dev-gmail-user@gmail.com',
        EMAIL_TIMEOUT=15,
        # Dedicated Contact Us organizational STARTTLS SMTP in development
        CONTACT_FORM_EMAIL_PROVIDER='smtp',
        CONTACT_FORM_EMAIL_HOST='relay.hpc.ac.zw',
        CONTACT_FORM_EMAIL_PORT=587,
        CONTACT_FORM_EMAIL_USE_TLS=True,
        CONTACT_FORM_EMAIL_USE_SSL=False,
        CONTACT_FORM_EMAIL_HOST_USER='dedicated-relay-user',
        CONTACT_FORM_EMAIL_HOST_PASSWORD='dedicated-relay-secret',
        CONTACT_FORM_DEFAULT_FROM_EMAIL='farmconnect@hpc.ac.zw',
        CONTACT_FORM_NOTIFICATION_EMAIL='farmconnect@hpc.ac.zw',
        CONTACT_FORM_EMAIL_TIMEOUT=8,
    )
    @patch('backend.email_service.send_mail', return_value=1)
    @patch('backend.email_service.smtplib.SMTP_SSL')
    @patch('backend.email_service.smtplib.SMTP')
    def test_contact_uses_dedicated_starttls_smtp_while_password_reset_keeps_dev_gmail(
        self,
        mock_smtp,
        mock_smtp_ssl,
        mock_send_mail,
    ):
        server = mock_smtp.return_value.__enter__.return_value

        # 1. Internal notification uses dedicated STARTTLS relay, distinct auth user,
        #    approved sender, approved internal recipient, customer Reply-To, and 8s timeout.
        notify_result = self.email_service.send_contact_enquiry_notification(self.enquiry)
        self.assertTrue(notify_result['success'])
        mock_smtp_ssl.assert_not_called()
        mock_send_mail.assert_not_called()

        self.assertEqual(mock_smtp.call_args.args, ('relay.hpc.ac.zw', 587))
        self.assertEqual(mock_smtp.call_args.kwargs['timeout'], 8)
        server.starttls.assert_called_once()
        server.login.assert_called_once_with('dedicated-relay-user', 'dedicated-relay-secret')

        from_addr, to_addrs, raw_notify = server.sendmail.call_args[0]
        self.assertEqual(from_addr, 'farmconnect@hpc.ac.zw')
        self.assertEqual(to_addrs, ['farmconnect@hpc.ac.zw'])
        parsed_notify = message_from_string(raw_notify)
        self.assertEqual(parsed_notify['From'], 'farmconnect@hpc.ac.zw')
        self.assertEqual(parsed_notify['To'], 'farmconnect@hpc.ac.zw')
        self.assertEqual(parsed_notify['Reply-To'], 'chipo.moyo@example.com')

        # 2. Customer acknowledgement uses dedicated STARTTLS relay, approved sender,
        #    submitted customer email as recipient, support Reply-To, and 8s timeout.
        ack_result = self.email_service.send_contact_enquiry_acknowledgement(self.enquiry)
        self.assertTrue(ack_result['success'])
        mock_smtp_ssl.assert_not_called()
        self.assertEqual(mock_smtp.call_count, 2)
        self.assertEqual(mock_smtp.call_args.kwargs['timeout'], 8)

        ack_from, ack_to, raw_ack = server.sendmail.call_args[0]
        self.assertEqual(ack_from, 'farmconnect@hpc.ac.zw')
        self.assertEqual(ack_to, ['chipo.moyo@example.com'])
        parsed_ack = message_from_string(raw_ack)
        self.assertEqual(parsed_ack['From'], 'farmconnect@hpc.ac.zw')
        self.assertEqual(parsed_ack['To'], 'chipo.moyo@example.com')
        self.assertEqual(parsed_ack['Reply-To'], 'farmconnect@hpc.ac.zw')

        # 3. Password reset continues using dev Gmail via Django send_mail untouched.
        reset_result = self.email_service.send_password_reset(
            'chipo.moyo@example.com',
            'Chipo',
            'http://localhost:18080/password-reset/confirm/uid/token/',
        )
        self.assertTrue(reset_result['success'])
        mock_send_mail.assert_called_once()
        self.assertEqual(mock_send_mail.call_args.args[2], 'dev-gmail-user@gmail.com')
        self.assertEqual(mock_smtp.call_count, 2)

    @override_settings(
        DEBUG=False,
        PASSWORD_RESET_EMAIL_PROVIDER='smtp',
        EMAIL_HOST='mails.hpc.ac.zw',
        EMAIL_PORT=465,
        EMAIL_USE_TLS=False,
        EMAIL_USE_SSL=True,
        EMAIL_HOST_USER='farmconnect@hpc.ac.zw',
        EMAIL_HOST_PASSWORD='prod-smtp-password',
        DEFAULT_FROM_EMAIL='farmconnect@hpc.ac.zw',
        EMAIL_TIMEOUT=15,
        # No dedicated CONTACT_FORM_* override set in production
        CONTACT_FORM_EMAIL_PROVIDER='',
        CONTACT_FORM_EMAIL_HOST='',
        CONTACT_FORM_EMAIL_PORT=None,
        CONTACT_FORM_EMAIL_USE_TLS=False,
        CONTACT_FORM_EMAIL_USE_SSL=False,
        CONTACT_FORM_EMAIL_HOST_USER='',
        CONTACT_FORM_EMAIL_HOST_PASSWORD='',
        CONTACT_FORM_DEFAULT_FROM_EMAIL='',
        CONTACT_FORM_NOTIFICATION_EMAIL='farmconnect@hpc.ac.zw',
        CONTACT_FORM_EMAIL_TIMEOUT=8,
    )
    @patch('backend.email_service.smtplib.SMTP')
    @patch('backend.email_service.smtplib.SMTP_SSL')
    def test_production_fallback_uses_standard_org_smtp_and_keeps_distinct_timeouts(
        self,
        mock_smtp_ssl,
        mock_smtp,
    ):
        server = mock_smtp_ssl.return_value.__enter__.return_value

        notify_result = self.email_service.send_contact_enquiry_notification(self.enquiry)
        self.assertTrue(notify_result['success'])
        mock_smtp.assert_not_called()
        self.assertEqual(mock_smtp_ssl.call_args.args, ('mails.hpc.ac.zw', 465))
        self.assertEqual(mock_smtp_ssl.call_args.kwargs['timeout'], 8)
        server.login.assert_called_once_with('farmconnect@hpc.ac.zw', 'prod-smtp-password')

        # Password reset continues using standard EMAIL_TIMEOUT (15s)
        reset_result = self.email_service.send_password_reset(
            'chipo.moyo@example.com',
            'Chipo',
            'https://farmconnect.hpc.ac.zw/password-reset/confirm/uid/token/',
        )
        self.assertTrue(reset_result['success'])
        self.assertEqual(mock_smtp_ssl.call_args.kwargs['timeout'], 15)

    @override_settings(
        DEBUG=True,
        PASSWORD_RESET_EMAIL_PROVIDER='django',
        EMAIL_HOST='smtp.gmail.com',
        EMAIL_PORT=587,
        EMAIL_USE_TLS=True,
        EMAIL_HOST_USER='dev-gmail-user@gmail.com',
        EMAIL_HOST_PASSWORD='dev-gmail-app-password',
        DEFAULT_FROM_EMAIL='dev-gmail-user@gmail.com',
        # Dedicated SMTP enabled but incomplete/invalid (must NOT fall back to Gmail!)
        CONTACT_FORM_EMAIL_PROVIDER='smtp',
        CONTACT_FORM_EMAIL_HOST='',
        CONTACT_FORM_EMAIL_PORT=587,
        CONTACT_FORM_EMAIL_USE_TLS=True,
        CONTACT_FORM_EMAIL_USE_SSL=False,
        CONTACT_FORM_EMAIL_HOST_USER='dedicated-relay-user',
        CONTACT_FORM_EMAIL_HOST_PASSWORD='secret-must-not-leak',
        CONTACT_FORM_DEFAULT_FROM_EMAIL='farmconnect@hpc.ac.zw',
        CONTACT_FORM_NOTIFICATION_EMAIL='farmconnect@hpc.ac.zw',
        CONTACT_FORM_EMAIL_TIMEOUT=8,
    )
    @patch('backend.email_service.EmailMultiAlternatives.send')
    @patch('backend.email_service.smtplib.SMTP')
    def test_missing_or_invalid_dedicated_config_fails_safely_without_gmail_fallback(
        self,
        mock_smtp,
        mock_django_send,
    ):
        # 1. Missing dedicated host fails safely and never falls back to Gmail
        payload = {
            'name': 'Tinashe Dube',
            'email': 'tinashe@example.com',
            'subject': 'Configuration resilience test',
            'message': 'Confirming missing dedicated SMTP settings do not discard enquiries.',
        }
        response = self.client.post(self.url, payload, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        mock_smtp.assert_not_called()
        mock_django_send.assert_not_called()

        saved = ContactEnquiry.objects.get(pk=response.data['id'])
        self.assertEqual(saved.support_email_status, 'failed')
        self.assertEqual(saved.support_email_error, 'Email provider configuration is incomplete.')
        self.assertEqual(saved.acknowledgement_email_status, 'failed')
        self.assertEqual(saved.acknowledgement_email_error, 'Email provider configuration is incomplete.')
        self.assertNotIn('secret-must-not-leak', saved.support_email_error)
        self.assertNotIn('secret-must-not-leak', str(response.data))

        # 2. Invalid port (out of range) fails safely
        with override_settings(
            CONTACT_FORM_EMAIL_HOST='relay.hpc.ac.zw',
            CONTACT_FORM_EMAIL_PORT=70000,
        ):
            res_port = self.email_service.send_contact_enquiry_notification(self.enquiry)
            self.assertFalse(res_port['success'])

        # 3. Conflicting TLS + SSL both True fails safely
        with override_settings(
            CONTACT_FORM_EMAIL_HOST='relay.hpc.ac.zw',
            CONTACT_FORM_EMAIL_PORT=587,
            CONTACT_FORM_EMAIL_USE_TLS=True,
            CONTACT_FORM_EMAIL_USE_SSL=True,
        ):
            res_tls_ssl = self.email_service.send_contact_enquiry_notification(self.enquiry)
            self.assertFalse(res_tls_ssl['success'])

        # 4. Neither TLS nor SSL enabled fails safely
        with override_settings(
            CONTACT_FORM_EMAIL_HOST='relay.hpc.ac.zw',
            CONTACT_FORM_EMAIL_PORT=587,
            CONTACT_FORM_EMAIL_USE_TLS=False,
            CONTACT_FORM_EMAIL_USE_SSL=False,
        ):
            res_no_enc = self.email_service.send_contact_enquiry_notification(self.enquiry)
            self.assertFalse(res_no_enc['success'])

        # 5. Missing dedicated sender fails safely
        with override_settings(
            CONTACT_FORM_EMAIL_HOST='relay.hpc.ac.zw',
            CONTACT_FORM_EMAIL_PORT=587,
            CONTACT_FORM_EMAIL_USE_TLS=True,
            CONTACT_FORM_EMAIL_USE_SSL=False,
            CONTACT_FORM_DEFAULT_FROM_EMAIL='',
        ):
            res_no_from = self.email_service.send_contact_enquiry_notification(self.enquiry)
            self.assertFalse(res_no_from['success'])

        # 6. Unknown provider fails safely
        with override_settings(CONTACT_FORM_EMAIL_PROVIDER='invalid_provider'):
            res_unknown = self.email_service.send_contact_enquiry_notification(self.enquiry)
            self.assertFalse(res_unknown['success'])

        mock_smtp.assert_not_called()
        mock_django_send.assert_not_called()
