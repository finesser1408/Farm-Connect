from datetime import datetime, timedelta, timezone as dt_timezone
from email import message_from_string
from email.header import decode_header
import socket
from unittest.mock import patch

from django.conf import settings
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase, TransactionTestCase, override_settings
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


class NewsletterTokenUtilityTests(TestCase):
    """FC-032B2: Cryptographic newsletter token generation, hashing, and expiry tests."""

    def test_tokens_are_high_entropy_domain_separated_and_never_plaintext(self):
        from .tokens import (
            TOKEN_PURPOSE_CONFIRM,
            TOKEN_PURPOSE_UNSUBSCRIBE,
            generate_raw_token,
            hash_confirmation_token,
            hash_unsubscribe_token,
            verify_newsletter_token,
        )

        token_a = generate_raw_token()
        token_b = generate_raw_token()
        self.assertNotEqual(token_a, token_b)
        self.assertGreaterEqual(len(token_a), 40)

        confirm_hash = hash_confirmation_token(token_a)
        unsub_hash = hash_unsubscribe_token(token_a)
        self.assertEqual(len(confirm_hash), 64)
        self.assertEqual(len(unsub_hash), 64)
        self.assertNotEqual(confirm_hash, unsub_hash)
        self.assertNotEqual(confirm_hash, token_a)
        self.assertNotEqual(unsub_hash, token_a)

        # Constant-time verification enforces strict purpose separation
        self.assertTrue(verify_newsletter_token(confirm_hash, token_a, TOKEN_PURPOSE_CONFIRM))
        self.assertFalse(verify_newsletter_token(confirm_hash, token_a, TOKEN_PURPOSE_UNSUBSCRIBE))
        self.assertTrue(verify_newsletter_token(unsub_hash, token_a, TOKEN_PURPOSE_UNSUBSCRIBE))
        self.assertFalse(verify_newsletter_token(unsub_hash, token_a, TOKEN_PURPOSE_CONFIRM))

        # Tampered, blank, malformed, or wrong-length values fail safely
        self.assertFalse(verify_newsletter_token(confirm_hash, token_b, TOKEN_PURPOSE_CONFIRM))
        self.assertFalse(verify_newsletter_token(confirm_hash, '', TOKEN_PURPOSE_CONFIRM))
        self.assertFalse(verify_newsletter_token(confirm_hash, 'short', TOKEN_PURPOSE_CONFIRM))
        self.assertFalse(verify_newsletter_token(confirm_hash, token_a + '\r\n', TOKEN_PURPOSE_CONFIRM))
        self.assertFalse(verify_newsletter_token('not-a-64-char-hash', token_a, TOKEN_PURPOSE_CONFIRM))
        self.assertFalse(verify_newsletter_token('', token_a, TOKEN_PURPOSE_CONFIRM))

        with self.assertRaises(ValueError):
            verify_newsletter_token(confirm_hash, token_a, 'unsupported_purpose')

    def test_confirmation_token_has_exact_24_hour_expiry(self):
        from datetime import timedelta
        from django.utils import timezone
        from .tokens import (
            NEWSLETTER_CONFIRMATION_TTL,
            is_confirmation_expired,
            issue_confirmation_token,
        )

        self.assertEqual(NEWSLETTER_CONFIRMATION_TTL, timedelta(hours=24))
        base_time = timezone.now()
        raw_token, token_hash, expires_at = issue_confirmation_token(now=base_time)

        self.assertTrue(raw_token)
        self.assertEqual(len(token_hash), 64)
        self.assertEqual(expires_at, base_time + timedelta(hours=24))

        self.assertFalse(is_confirmation_expired(expires_at, now=base_time))
        self.assertFalse(
            is_confirmation_expired(expires_at, now=base_time + timedelta(hours=23, minutes=59, seconds=59))
        )
        self.assertTrue(is_confirmation_expired(expires_at, now=base_time + timedelta(hours=24)))
        self.assertTrue(is_confirmation_expired(expires_at, now=base_time + timedelta(hours=24, seconds=1)))
        self.assertTrue(is_confirmation_expired(None, now=base_time))


class NewsletterSubscriberModelAndAdminTests(TestCase):
    """FC-032B2: NewsletterSubscriber persistence, constraints, lifecycle, and Admin tests."""

    def test_create_pending_normalizes_email_and_persists_only_token_hashes(self):
        from datetime import timedelta
        from django.utils import timezone
        from .models import NewsletterSubscriber
        from .tokens import (
            TOKEN_PURPOSE_CONFIRM,
            TOKEN_PURPOSE_UNSUBSCRIBE,
            verify_newsletter_token,
        )

        now = timezone.now()
        subscriber, raw_confirm, raw_unsub = NewsletterSubscriber.create_pending(
            '  Farmer.Buyer@Example.COM  ',
            now=now,
        )

        subscriber.refresh_from_db()
        self.assertEqual(subscriber.email, 'farmer.buyer@example.com')
        self.assertEqual(subscriber.status, 'pending')
        self.assertFalse(subscriber.is_confirmed)
        self.assertIsNone(subscriber.confirmed_at)
        self.assertIsNone(subscriber.unsubscribed_at)
        self.assertEqual(subscriber.confirmation_expires_at, now + timedelta(hours=24))
        self.assertEqual(subscriber.confirmation_email_status, 'pending')

        # Raw tokens are never persisted in plaintext
        self.assertNotEqual(subscriber.confirmation_token_hash, raw_confirm)
        self.assertNotEqual(subscriber.unsubscribe_token_hash, raw_unsub)
        self.assertEqual(len(subscriber.confirmation_token_hash), 64)
        self.assertEqual(len(subscriber.unsubscribe_token_hash), 64)
        self.assertTrue(
            verify_newsletter_token(subscriber.confirmation_token_hash, raw_confirm, TOKEN_PURPOSE_CONFIRM)
        )
        self.assertTrue(
            verify_newsletter_token(subscriber.unsubscribe_token_hash, raw_unsub, TOKEN_PURPOSE_UNSUBSCRIBE)
        )

    def test_email_normalization_rejects_header_injection_characters(self):
        from django.core.exceptions import ValidationError
        from .models import NewsletterSubscriber

        for bad_email in (
            'user@example.com\r\nBcc: victim@example.com',
            'user@example.com\nX-Injected: 1',
            'user\x00@example.com',
        ):
            with self.assertRaises(ValidationError):
                NewsletterSubscriber.create_pending(bad_email)

    def test_case_insensitive_email_and_token_uniqueness_constraints(self):
        from django.db import IntegrityError, connection, transaction
        from django.utils import timezone
        from .models import NewsletterSubscriber

        now = timezone.now()
        sub1, raw_confirm_1, _ = NewsletterSubscriber.create_pending('Alice@Example.com', now=now)

        # Duplicate email with different casing fails uniqueness
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                NewsletterSubscriber.create_pending('alice@example.com', now=now)

        # Direct SQL mixed-case insert is also blocked by Lower(email) unique index
        with self.assertRaises(IntegrityError) as lower_err:
            with transaction.atomic():
                with connection.cursor() as cursor:
                    cursor.execute(
                        """
                        INSERT INTO communications_newslettersubscriber
                            (email, status, confirmation_token_hash, confirmation_expires_at,
                             confirmation_email_status, confirmation_email_error,
                             unsubscribe_token_hash, source, created_at, updated_at)
                        VALUES (%s, 'pending', %s, NOW() + INTERVAL '24 hours', 'pending', '', %s, 'about_page', NOW(), NOW())
                        """,
                        ['ALICE@EXAMPLE.COM', 'a' * 64, 'b' * 64],
                    )
        self.assertIn('uniq_newsletter_subscriber_lower_email', str(lower_err.exception))

        # Duplicate non-empty confirmation_token_hash is rejected
        with self.assertRaises(IntegrityError) as confirm_hash_err:
            with transaction.atomic():
                NewsletterSubscriber.objects.create(
                    email='bob@example.com',
                    status='pending',
                    confirmation_token_hash=sub1.confirmation_token_hash,
                    confirmation_expires_at=now + timedelta(hours=24),
                )
        self.assertIn('uniq_newsletter_confirm_token_hash', str(confirm_hash_err.exception))

        # Duplicate unsubscribe_token_hash is rejected
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                NewsletterSubscriber.objects.create(
                    email='carol@example.com',
                    status='pending',
                    unsubscribe_token_hash=sub1.unsubscribe_token_hash,
                )

        # Multiple confirmed rows with empty confirmation_token_hash are allowed
        self.assertEqual(sub1.confirm_with_token(raw_confirm_1), 'confirmed')
        sub2, raw_confirm_2, _ = NewsletterSubscriber.create_pending('bob@example.com')
        self.assertEqual(sub2.confirm_with_token(raw_confirm_2), 'confirmed')
        self.assertEqual(sub1.confirmation_token_hash, '')
        self.assertEqual(sub2.confirmation_token_hash, '')

    def test_database_check_constraints_enforce_lifecycle_invariants(self):
        from django.db import IntegrityError, connection, transaction
        from django.utils import timezone
        from .models import NewsletterSubscriber

        now = timezone.now()

        # Confirmed without confirmed_at is rejected
        with self.assertRaises(IntegrityError) as err:
            with transaction.atomic():
                NewsletterSubscriber.objects.create(
                    email='bad-confirmed-1@example.com',
                    status='confirmed',
                    confirmed_at=None,
                )
        self.assertIn('chk_newsletter_confirmed_state', str(err.exception))

        # Confirmed retaining a confirmation token hash is rejected
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                NewsletterSubscriber.objects.create(
                    email='bad-confirmed-2@example.com',
                    status='confirmed',
                    confirmed_at=now,
                    confirmation_token_hash='c' * 64,
                    confirmation_expires_at=now + timedelta(hours=24),
                )

        # Unsubscribed while still having confirmed_at is rejected
        with self.assertRaises(IntegrityError) as err:
            with transaction.atomic():
                NewsletterSubscriber.objects.create(
                    email='bad-unsub-1@example.com',
                    status='unsubscribed',
                    confirmed_at=now,
                    unsubscribed_at=now,
                )
        self.assertIn('chk_newsletter_unsubscribed_state', str(err.exception))

        # Unsubscribed retaining a pending confirmation token is rejected
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                NewsletterSubscriber.objects.create(
                    email='bad-unsub-2@example.com',
                    status='unsubscribed',
                    unsubscribed_at=now,
                    confirmation_token_hash='d' * 64,
                    confirmation_expires_at=now + timedelta(hours=24),
                )

        # Pending with confirmed_at set is rejected
        with self.assertRaises(IntegrityError) as err:
            with transaction.atomic():
                NewsletterSubscriber.objects.create(
                    email='bad-pending@example.com',
                    status='pending',
                    confirmed_at=now,
                )
        self.assertIn('chk_newsletter_pending_state', str(err.exception))

        # Pending with confirmation token hash but NULL expiry is rejected
        with self.assertRaises(IntegrityError) as err:
            with transaction.atomic():
                NewsletterSubscriber.objects.create(
                    email='bad-token-no-expiry@example.com',
                    status='pending',
                    confirmation_token_hash='e' * 64,
                    confirmation_expires_at=None,
                )
        self.assertIn('chk_newsletter_confirm_token_expiry_pair', str(err.exception))

        # Pending with expiry but empty confirmation token hash is rejected
        with self.assertRaises(IntegrityError) as err:
            with transaction.atomic():
                NewsletterSubscriber.objects.create(
                    email='bad-expiry-no-token@example.com',
                    status='pending',
                    confirmation_token_hash='',
                    confirmation_expires_at=now + timedelta(hours=24),
                )
        self.assertIn('chk_newsletter_confirm_token_expiry_pair', str(err.exception))

        # Empty unsubscribe_token_hash is rejected at PostgreSQL level (bypassing save())
        with self.assertRaises(IntegrityError) as err:
            with transaction.atomic():
                with connection.cursor() as cursor:
                    cursor.execute(
                        """
                        INSERT INTO communications_newslettersubscriber
                            (email, status, confirmation_token_hash, confirmation_expires_at,
                             confirmation_email_status, confirmation_email_error,
                             unsubscribe_token_hash, source, created_at, updated_at)
                        VALUES (%s, 'pending', '', NULL, 'pending', '', '', 'about_page', NOW(), NOW())
                        """,
                        ['bad-empty-unsub@example.com'],
                    )
        self.assertIn('chk_newsletter_nonempty_unsub_token', str(err.exception))

        # Invalid status outside ('pending', 'confirmed', 'unsubscribed') is rejected
        with self.assertRaises(IntegrityError) as err:
            with transaction.atomic():
                NewsletterSubscriber.objects.create(
                    email='bad-status@example.com',
                    status='active',
                )
        self.assertIn('chk_newsletter_valid_status', str(err.exception))

    def test_confirmation_replay_expiry_and_cross_purpose_rejection(self):
        from datetime import timedelta
        from django.utils import timezone
        from .models import NewsletterSubscriber

        t0 = timezone.now()
        sub, raw_confirm, raw_unsub = NewsletterSubscriber.create_pending('confirm@example.com', now=t0)

        # Cross-purpose unsubscribe token cannot confirm
        self.assertEqual(sub.confirm_with_token(raw_unsub, now=t0 + timedelta(minutes=5)), 'invalid')
        sub.refresh_from_db()
        self.assertEqual(sub.status, 'pending')

        # Valid confirmation within 24h transitions pending -> confirmed and clears token
        confirm_time = t0 + timedelta(hours=2)
        self.assertEqual(sub.confirm_with_token(raw_confirm, now=confirm_time), 'confirmed')
        sub.refresh_from_db()
        self.assertEqual(sub.status, 'confirmed')
        self.assertTrue(sub.is_confirmed)
        self.assertEqual(sub.confirmed_at, confirm_time)
        self.assertEqual(sub.confirmation_token_hash, '')
        self.assertIsNone(sub.confirmation_expires_at)

        # Replaying the same confirmation token fails
        self.assertEqual(sub.confirm_with_token(raw_confirm, now=confirm_time), 'invalid')

        # Confirmed subscriber cannot be downgraded back to pending via resend helper
        with self.assertRaises(ValueError):
            sub.prepare_pending_confirmation(now=confirm_time)

        # Expired confirmation (>24h) fails cleanly and never confirms
        expired_sub, expired_token, _ = NewsletterSubscriber.create_pending('expired@example.com', now=t0)
        self.assertEqual(
            expired_sub.confirm_with_token(expired_token, now=t0 + timedelta(hours=24, seconds=1)),
            'expired',
        )
        expired_sub.refresh_from_db()
        self.assertEqual(expired_sub.status, 'pending')
        self.assertFalse(expired_sub.is_confirmed)
        self.assertIsNone(expired_sub.confirmed_at)
        self.assertEqual(expired_sub.confirmation_token_hash, '')

    def test_pending_resend_unsubscribe_and_fresh_resubscribe_lifecycle(self):
        from datetime import timedelta
        from django.utils import timezone
        from .models import NewsletterSubscriber

        t0 = timezone.now()
        sub, confirm_1, unsub_1 = NewsletterSubscriber.create_pending('lifecycle@example.com', now=t0)

        # Pending resend rotates confirmation token and invalidates the old link
        t1 = t0 + timedelta(hours=1)
        confirm_2, unsub_2 = sub.prepare_pending_confirmation(now=t1)
        self.assertNotEqual(confirm_1, confirm_2)
        self.assertEqual(sub.confirm_with_token(confirm_1, now=t1), 'invalid')
        self.assertEqual(sub.confirm_with_token(confirm_2, now=t1 + timedelta(minutes=10)), 'confirmed')

        # Wrong-purpose confirmation token cannot unsubscribe
        self.assertEqual(sub.unsubscribe_with_token(confirm_2, now=t1 + timedelta(minutes=15)), 'invalid')
        self.assertTrue(sub.is_confirmed)

        # Valid unsubscribe transitions confirmed -> unsubscribed and clears confirmed_at
        t2 = t1 + timedelta(hours=2)
        self.assertEqual(sub.unsubscribe_with_token(unsub_2, now=t2), 'unsubscribed')
        sub.refresh_from_db()
        self.assertEqual(sub.status, 'unsubscribed')
        self.assertFalse(sub.is_confirmed)
        self.assertIsNone(sub.confirmed_at)
        self.assertEqual(sub.unsubscribed_at, t2)
        self.assertEqual(sub.confirmation_token_hash, '')

        # Repeat unsubscribe is idempotent
        self.assertEqual(sub.unsubscribe_with_token(unsub_2, now=t2 + timedelta(minutes=5)), 'unsubscribed')
        sub.refresh_from_db()
        self.assertEqual(sub.unsubscribed_at, t2)

        # Re-subscribing after unsubscribe requires a fresh confirmation cycle & rotates unsubscribe token
        t3 = t2 + timedelta(days=1)
        confirm_3, unsub_3 = sub.prepare_pending_confirmation(now=t3)
        sub.refresh_from_db()
        self.assertEqual(sub.status, 'pending')
        self.assertFalse(sub.is_confirmed)
        self.assertIsNone(sub.confirmed_at)
        self.assertIsNone(sub.unsubscribed_at)
        # Old unsubscribe token from previous subscription cycle can no longer cancel the new one
        self.assertEqual(sub.unsubscribe_with_token(unsub_2, now=t3), 'invalid')
        # Fresh confirm token confirms properly
        self.assertEqual(sub.confirm_with_token(confirm_3, now=t3 + timedelta(minutes=5)), 'confirmed')
        self.assertEqual(sub.unsubscribe_with_token(unsub_3, now=t3 + timedelta(minutes=10)), 'unsubscribed')

    def test_pending_subscriber_can_unsubscribe_and_invalidates_confirm_link(self):
        from .models import NewsletterSubscriber

        sub, raw_confirm, raw_unsub = NewsletterSubscriber.create_pending('optout@example.com')
        self.assertEqual(sub.unsubscribe_with_token(raw_unsub), 'unsubscribed')
        sub.refresh_from_db()
        self.assertEqual(sub.status, 'unsubscribed')
        self.assertEqual(sub.confirmation_token_hash, '')
        self.assertEqual(sub.confirm_with_token(raw_confirm), 'invalid')

    def test_optional_user_link_uses_set_null_and_admin_registration(self):
        from django.contrib import admin
        from django.contrib.auth import get_user_model
        from django.test import RequestFactory
        from .admin import ContactEnquiryAdmin, NewsletterSubscriberAdmin
        from .models import ContactEnquiry, NewsletterSubscriber

        User = get_user_model()
        user = User.objects.create_user(
            username='newsletter_user',
            email='nluser@example.com',
            password='StrongPassword123!',
            user_type='customer',
        )
        sub, _, _ = NewsletterSubscriber.create_pending('nluser@example.com', user=user)
        self.assertEqual(sub.user_id, user.pk)

        user.delete()
        sub.refresh_from_db()
        self.assertIsNone(sub.user_id)
        self.assertEqual(sub.email, 'nluser@example.com')

        # Admin registration checks (ContactEnquiryAdmin remains intact)
        self.assertIn(NewsletterSubscriber, admin.site._registry)
        self.assertIsInstance(admin.site._registry[NewsletterSubscriber], NewsletterSubscriberAdmin)
        self.assertIn(ContactEnquiry, admin.site._registry)
        self.assertIsInstance(admin.site._registry[ContactEnquiry], ContactEnquiryAdmin)

        nl_admin = admin.site._registry[NewsletterSubscriber]
        request = RequestFactory().get('/admin/')
        self.assertFalse(nl_admin.has_add_permission(request))
        self.assertIn('confirmation_token_hash', nl_admin.readonly_fields)
        self.assertIn('unsubscribe_token_hash', nl_admin.readonly_fields)
        self.assertIn('status', nl_admin.readonly_fields)

    def test_frontend_url_fallback_defaults_to_official_hpc_domain(self):
        import os
        from unittest.mock import patch

        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop('FRONTEND_URL', None)
            default_url = os.environ.get('FRONTEND_URL', 'https://farmconnect.hpc.ac.zw').rstrip('/')
            self.assertEqual(default_url, 'https://farmconnect.hpc.ac.zw')

        # Verify actual settings module source default does not reference stale zchpc domain
        from pathlib import Path
        settings_source = Path(settings.BASE_DIR, 'backend', 'settings.py').read_text(encoding='utf-8')
        self.assertIn("os.environ.get('FRONTEND_URL', 'https://farmconnect.hpc.ac.zw')", settings_source)
        self.assertNotIn("os.environ.get('FRONTEND_URL', 'https://farmconnect.zchpc.ac.zw')", settings_source)

    def test_authoritative_register_confirm_and_unsubscribe_by_token_entry_points(self):
        from django.utils import timezone
        from .models import NewsletterSubscriber

        t0 = timezone.now()
        sub, confirm_1, unsub_1, should_send_1 = NewsletterSubscriber.register_subscription(
            '  Authoritative@Example.COM  ',
            now=t0,
        )
        self.assertTrue(should_send_1)
        self.assertEqual(sub.email, 'authoritative@example.com')
        self.assertEqual(sub.status, 'pending')

        # Pending resend rotates tokens
        t1 = t0 + timedelta(hours=1)
        sub_resend, confirm_2, unsub_2, should_send_2 = NewsletterSubscriber.register_subscription(
            'authoritative@example.com',
            now=t1,
        )
        self.assertEqual(sub_resend.pk, sub.pk)
        self.assertTrue(should_send_2)
        self.assertNotEqual(confirm_1, confirm_2)
        self.assertNotEqual(unsub_1, unsub_2)

        # Old confirm token is invalid; cross-purpose unsubscribe token is invalid
        self.assertEqual(NewsletterSubscriber.confirm_by_token(confirm_1, now=t1), ('invalid', None))
        self.assertEqual(NewsletterSubscriber.confirm_by_token(unsub_2, now=t1), ('invalid', None))

        # Valid confirmation succeeds and replay fails
        outcome, confirmed_sub = NewsletterSubscriber.confirm_by_token(confirm_2, now=t1 + timedelta(minutes=5))
        self.assertEqual(outcome, 'confirmed')
        self.assertEqual(confirmed_sub.pk, sub.pk)
        self.assertTrue(confirmed_sub.is_confirmed)
        self.assertEqual(NewsletterSubscriber.confirm_by_token(confirm_2, now=t1 + timedelta(minutes=6)), ('invalid', None))

        # Duplicate register on confirmed subscriber does NOT downgrade or send email
        sub_dup, dup_confirm, dup_unsub, should_send_dup = NewsletterSubscriber.register_subscription(
            'AUTHORITATIVE@example.com',
            now=t1 + timedelta(hours=1),
        )
        self.assertEqual(sub_dup.pk, sub.pk)
        self.assertIsNone(dup_confirm)
        self.assertIsNone(dup_unsub)
        self.assertFalse(should_send_dup)
        sub_dup.refresh_from_db()
        self.assertTrue(sub_dup.is_confirmed)

        # Unsubscribe by token succeeds and is idempotent; confirm token cannot unsubscribe
        self.assertEqual(NewsletterSubscriber.unsubscribe_by_token(confirm_2, now=t1 + timedelta(hours=2)), ('invalid', None))
        unsub_outcome, unsub_row = NewsletterSubscriber.unsubscribe_by_token(unsub_2, now=t1 + timedelta(hours=2))
        self.assertEqual(unsub_outcome, 'unsubscribed')
        self.assertEqual(unsub_row.status, 'unsubscribed')
        self.assertIsNone(unsub_row.confirmed_at)
        repeat_outcome, _ = NewsletterSubscriber.unsubscribe_by_token(unsub_2, now=t1 + timedelta(hours=3))
        self.assertEqual(repeat_outcome, 'unsubscribed')

        # Fresh re-subscribe rotates both tokens; old unsubscribe token fails
        t2 = t1 + timedelta(days=1)
        resub, confirm_3, unsub_3, should_send_3 = NewsletterSubscriber.register_subscription(
            'authoritative@example.com',
            now=t2,
        )
        self.assertEqual(resub.pk, sub.pk)
        self.assertTrue(should_send_3)
        self.assertEqual(resub.status, 'pending')
        self.assertEqual(NewsletterSubscriber.unsubscribe_by_token(unsub_2, now=t2), ('invalid', None))
        self.assertEqual(NewsletterSubscriber.confirm_by_token(confirm_3, now=t2 + timedelta(minutes=1))[0], 'confirmed')
        self.assertEqual(NewsletterSubscriber.unsubscribe_by_token(unsub_3, now=t2 + timedelta(minutes=2))[0], 'unsubscribed')

    def test_stale_instances_cannot_overwrite_newer_database_state(self):
        from django.utils import timezone
        from .models import NewsletterSubscriber

        t0 = timezone.now()

        # 1. Stale pending instance cannot downgrade a confirmed DB row
        sub_a, confirm_a, _ = NewsletterSubscriber.create_pending('stale-confirm@example.com', now=t0)
        stale_pending_a = NewsletterSubscriber.objects.get(pk=sub_a.pk)
        confirm_time = t0 + timedelta(minutes=10)
        self.assertEqual(
            NewsletterSubscriber.confirm_by_token(confirm_a, now=confirm_time)[0],
            'confirmed',
        )
        with self.assertRaises(ValueError):
            stale_pending_a.prepare_pending_confirmation(now=t0 + timedelta(minutes=20))
        sub_a.refresh_from_db()
        self.assertEqual(sub_a.status, 'confirmed')
        self.assertEqual(sub_a.confirmed_at, confirm_time)

        # 2. Stale pending instance cannot confirm a row that has since been unsubscribed
        sub_b, confirm_b, unsub_b = NewsletterSubscriber.create_pending('stale-unsub@example.com', now=t0)
        stale_pending_b = NewsletterSubscriber.objects.get(pk=sub_b.pk)
        self.assertEqual(
            NewsletterSubscriber.unsubscribe_by_token(unsub_b, now=t0 + timedelta(minutes=5))[0],
            'unsubscribed',
        )
        self.assertEqual(
            stale_pending_b.confirm_with_token(confirm_b, now=t0 + timedelta(minutes=6)),
            'invalid',
        )
        sub_b.refresh_from_db()
        self.assertEqual(sub_b.status, 'unsubscribed')
        self.assertIsNone(sub_b.confirmed_at)

        # 3. Stale pending instance with expired token T1 cannot clear newer rotated token T2
        sub_c, expired_t1, _ = NewsletterSubscriber.create_pending('stale-expired@example.com', now=t0)
        stale_expired_c = NewsletterSubscriber.objects.get(pk=sub_c.pk)
        t_after_24h = t0 + timedelta(hours=25)
        _, fresh_t2, _, should_send = NewsletterSubscriber.register_subscription(
            'stale-expired@example.com',
            now=t_after_24h,
        )
        self.assertTrue(should_send)
        self.assertEqual(
            stale_expired_c.confirm_with_token(expired_t1, now=t_after_24h + timedelta(seconds=1)),
            'invalid',
        )
        # Fresh token T2 MUST still be intact and able to confirm cleanly
        self.assertEqual(
            NewsletterSubscriber.confirm_by_token(fresh_t2, now=t_after_24h + timedelta(minutes=5))[0],
            'confirmed',
        )

        # 4. Stale unsubscribe instance/token cannot cancel a fresh re-subscription
        sub_d, confirm_d1, unsub_d1 = NewsletterSubscriber.create_pending('stale-old-unsub@example.com', now=t0)
        self.assertEqual(NewsletterSubscriber.confirm_by_token(confirm_d1, now=t0 + timedelta(minutes=1))[0], 'confirmed')
        self.assertEqual(NewsletterSubscriber.unsubscribe_by_token(unsub_d1, now=t0 + timedelta(minutes=2))[0], 'unsubscribed')
        stale_unsub_d = NewsletterSubscriber.objects.get(pk=sub_d.pk)
        _, confirm_d2, _, _ = NewsletterSubscriber.register_subscription(
            'stale-old-unsub@example.com',
            now=t0 + timedelta(hours=1),
        )
        self.assertEqual(
            stale_unsub_d.unsubscribe_with_token(unsub_d1, now=t0 + timedelta(hours=1, minutes=1)),
            'invalid',
        )
        sub_d.refresh_from_db()
        self.assertEqual(sub_d.status, 'pending')
        self.assertEqual(
            NewsletterSubscriber.confirm_by_token(confirm_d2, now=t0 + timedelta(hours=1, minutes=2))[0],
            'confirmed',
        )


class NewsletterConcurrencyTransactionTests(TransactionTestCase):
    """
    FC-032B2A: Real multi-threaded PostgreSQL concurrency tests using separate
    database connections and threading.Barrier synchronization.
    """

    def _run_concurrently(self, tasks):
        import threading
        from django.db import connections

        barrier = threading.Barrier(len(tasks))
        results = [None] * len(tasks)
        errors = [None] * len(tasks)

        def worker(index, fn):
            try:
                barrier.wait(timeout=10)
                results[index] = fn()
            except Exception as exc:  # pragma: no cover - surfaced via assertion
                errors[index] = exc
            finally:
                connections.close_all()

        threads = [
            threading.Thread(target=worker, args=(idx, fn))
            for idx, fn in enumerate(tasks)
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=20)
            self.assertFalse(thread.is_alive(), 'Concurrency test thread timed out')

        for idx, err in enumerate(errors):
            if err is not None:
                raise AssertionError(f'Worker {idx} raised unexpected error: {err!r}') from err
        return results

    def test_concurrent_registration_same_and_mixed_case_email_creates_single_subscriber(self):
        from django.utils import timezone
        from .models import NewsletterSubscriber

        now = timezone.now()
        variants = [
            'Concurrent.Buyer@Example.com',
            'concurrent.buyer@example.com',
            'CONCURRENT.BUYER@EXAMPLE.COM',
            '  concurrent.buyer@example.com  ',
        ]
        results = self._run_concurrently([
            (lambda addr=addr: NewsletterSubscriber.register_subscription(addr, now=now))
            for addr in variants
        ])

        self.assertEqual(NewsletterSubscriber.objects.filter(email='concurrent.buyer@example.com').count(), 1)
        row = NewsletterSubscriber.objects.get(email='concurrent.buyer@example.com')
        self.assertEqual(row.status, 'pending')
        self.assertIsNone(row.confirmed_at)

        # Every worker succeeded without IntegrityError and resolved to the exact same PK
        self.assertTrue(all(r[0].pk == row.pk for r in results))
        self.assertTrue(all(r[3] is True for r in results))

        # Exactly one of the issued confirmation tokens matches the winning DB hash
        valid_outcomes = [
            NewsletterSubscriber.confirm_by_token(r[1], now=now + timedelta(minutes=5))[0]
            for r in results
        ]
        self.assertEqual(valid_outcomes.count('confirmed'), 1)
        self.assertEqual(valid_outcomes.count('invalid'), len(variants) - 1)

    def test_concurrent_registration_cannot_downgrade_confirmed_subscriber(self):
        from django.utils import timezone
        from .models import NewsletterSubscriber

        t0 = timezone.now()
        sub, confirm_tok, _, _ = NewsletterSubscriber.register_subscription('confirmed-race@example.com', now=t0)
        confirm_time = t0 + timedelta(minutes=5)
        self.assertEqual(NewsletterSubscriber.confirm_by_token(confirm_tok, now=confirm_time)[0], 'confirmed')

        results = self._run_concurrently([
            lambda: NewsletterSubscriber.register_subscription('confirmed-race@example.com', now=t0 + timedelta(hours=1)),
            lambda: NewsletterSubscriber.register_subscription('CONFIRMED-RACE@example.com', now=t0 + timedelta(hours=1)),
            lambda: NewsletterSubscriber.register_subscription('  Confirmed-Race@Example.com  ', now=t0 + timedelta(hours=1)),
        ])

        for returned_sub, raw_confirm, raw_unsub, should_send in results:
            self.assertEqual(returned_sub.pk, sub.pk)
            self.assertIsNone(raw_confirm)
            self.assertIsNone(raw_unsub)
            self.assertFalse(should_send)

        sub.refresh_from_db()
        self.assertEqual(sub.status, 'confirmed')
        self.assertEqual(sub.confirmed_at, confirm_time)
        self.assertEqual(sub.confirmation_token_hash, '')

    def test_concurrent_confirmation_consumes_token_strictly_once(self):
        from django.utils import timezone
        from .models import NewsletterSubscriber

        t0 = timezone.now()
        sub, confirm_tok, _, _ = NewsletterSubscriber.register_subscription('double-confirm@example.com', now=t0)
        t_confirm = t0 + timedelta(minutes=10)

        results = self._run_concurrently([
            lambda: NewsletterSubscriber.confirm_by_token(confirm_tok, now=t_confirm)[0],
            lambda: NewsletterSubscriber.confirm_by_token(confirm_tok, now=t_confirm)[0],
            lambda: NewsletterSubscriber.confirm_by_token(confirm_tok, now=t_confirm)[0],
        ])

        self.assertEqual(results.count('confirmed'), 1)
        self.assertEqual(results.count('invalid'), 2)

        sub.refresh_from_db()
        self.assertEqual(sub.status, 'confirmed')
        self.assertEqual(sub.confirmed_at, t_confirm)
        self.assertEqual(sub.confirmation_token_hash, '')
        self.assertIsNone(sub.confirmation_expires_at)

    def test_concurrent_expired_token_confirm_versus_resend_never_clears_new_token(self):
        from django.utils import timezone
        from .models import NewsletterSubscriber

        t0 = timezone.now() - timedelta(hours=25)
        sub, expired_t1, _, _ = NewsletterSubscriber.register_subscription('expired-race@example.com', now=t0)
        stale_sub = NewsletterSubscriber.objects.get(pk=sub.pk)
        now = timezone.now()

        results = self._run_concurrently([
            lambda: stale_sub.confirm_with_token(expired_t1, now=now),
            lambda: NewsletterSubscriber.register_subscription('expired-race@example.com', now=now),
        ])

        expired_outcome = results[0]
        _, fresh_t2, _, should_send = results[1]
        self.assertIn(expired_outcome, ('expired', 'invalid'))
        self.assertTrue(should_send)
        self.assertIsNotNone(fresh_t2)

        # Regardless of thread execution order, the fresh resend token T2 must still confirm
        sub.refresh_from_db()
        self.assertEqual(sub.status, 'pending')
        self.assertNotEqual(sub.confirmation_token_hash, '')
        self.assertEqual(
            NewsletterSubscriber.confirm_by_token(fresh_t2, now=now + timedelta(minutes=1))[0],
            'confirmed',
        )

    def test_concurrent_confirm_versus_unsubscribe_produces_consistent_final_state(self):
        from django.utils import timezone
        from .models import NewsletterSubscriber

        t0 = timezone.now()
        sub, confirm_tok, unsub_tok, _ = NewsletterSubscriber.register_subscription('confirm-unsub-race@example.com', now=t0)
        now = t0 + timedelta(minutes=10)

        results = self._run_concurrently([
            lambda: NewsletterSubscriber.confirm_by_token(confirm_tok, now=now)[0],
            lambda: NewsletterSubscriber.unsubscribe_by_token(unsub_tok, now=now)[0],
        ])

        confirm_outcome, unsub_outcome = results
        self.assertEqual(unsub_outcome, 'unsubscribed')
        self.assertIn(confirm_outcome, ('confirmed', 'invalid'))

        # Whether confirm ran before or after unsubscribe, final state is unsubscribed & never confirmed
        sub.refresh_from_db()
        self.assertEqual(sub.status, 'unsubscribed')
        self.assertFalse(sub.is_confirmed)
        self.assertIsNone(sub.confirmed_at)
        self.assertIsNotNone(sub.unsubscribed_at)
        self.assertEqual(sub.confirmation_token_hash, '')
        self.assertIsNone(sub.confirmation_expires_at)


class NewsletterAPITests(APITestCase):
    """FC-032B3: Newsletter DRF API endpoints, anti-enumeration, and throttling tests."""

    def setUp(self):
        cache.clear()
        self.subscribe_url = reverse('newsletter-subscribe')
        self.confirm_url = reverse('newsletter-confirm')
        self.unsubscribe_url = reverse('newsletter-unsubscribe')

    def tearDown(self):
        cache.clear()

    @staticmethod
    def _extract_token(url):
        from urllib.parse import parse_qs, urlparse
        parsed = urlparse(url)
        return parse_qs(parsed.query)['token'][0]

    @override_settings(FRONTEND_URL='https://farmconnect.hpc.ac.zw')
    @patch('communications.api_views.email_service.send_newsletter_confirmation')
    def test_subscribe_persists_before_send_returns_neutral_response_and_hides_internals(self, mock_send):
        from .models import NewsletterSubscriber

        captured = {}

        def fake_send(subscriber, confirm_url, unsubscribe_url, timeout=None):
            # Subscriber MUST already be persisted as pending before email dispatch
            self.assertTrue(
                NewsletterSubscriber.objects.filter(
                    pk=subscriber.pk,
                    email='fresh.buyer@example.com',
                    status='pending',
                ).exists()
            )
            captured['confirm_url'] = confirm_url
            captured['unsubscribe_url'] = unsubscribe_url
            return {'success': True, 'message': 'Email sent successfully'}

        mock_send.side_effect = fake_send

        response = self.client.post(
            self.subscribe_url,
            {'email': '  Fresh.Buyer@Example.COM  '},
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            response.data,
            {
                'status': 'pending_confirmation',
                'message': (
                    'If this email address is eligible to subscribe, a confirmation link has been '
                    'sent to your inbox. Please check your email within 24 hours to confirm your '
                    'subscription.'
                ),
            },
        )
        self.assertNotIn('confirmation_email_sent', response.data)
        self.assertNotIn('id', response.data)
        self.assertNotIn('token', str(response.data).lower())

        mock_send.assert_called_once()
        self.assertTrue(captured['confirm_url'].startswith('https://farmconnect.hpc.ac.zw/newsletter/confirm?token='))
        self.assertTrue(captured['unsubscribe_url'].startswith('https://farmconnect.hpc.ac.zw/newsletter/unsubscribe?token='))

        raw_confirm = self._extract_token(captured['confirm_url'])
        raw_unsub = self._extract_token(captured['unsubscribe_url'])
        self.assertNotIn(raw_confirm, str(response.data))
        self.assertNotIn(raw_unsub, str(response.data))

        sub = NewsletterSubscriber.objects.get(email='fresh.buyer@example.com')
        self.assertEqual(sub.confirmation_email_status, 'sent')
        self.assertIsNotNone(sub.confirmation_sent_at)
        self.assertEqual(sub.confirmation_email_error, '')
        self.assertNotEqual(sub.confirmation_token_hash, raw_confirm)
        self.assertNotEqual(sub.unsubscribe_token_hash, raw_unsub)

    @patch('communications.api_views.email_service.send_newsletter_confirmation')
    def test_subscribe_rejects_invalid_blank_overlong_and_header_injected_emails(self, mock_send):
        from .models import NewsletterSubscriber

        bad_payloads = [
            {},
            {'email': ''},
            {'email': '   '},
            {'email': 'not-an-email'},
            {'email': ('a' * 245) + '@example.com'},
            {'email': 'victim@example.com\r\nBcc: evil@example.com'},
            {'email': 'victim@example.com\nX-Test: 1'},
            {'email': 'victim\x00@example.com'},
        ]
        for payload in bad_payloads:
            response = self.client.post(self.subscribe_url, payload, format='json')
            self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
            self.assertIn('email', response.data)

        self.assertEqual(NewsletterSubscriber.objects.count(), 0)
        mock_send.assert_not_called()

    @patch('communications.api_views.email_service.send_newsletter_confirmation')
    def test_subscribe_confirmed_duplicate_returns_identical_neutral_response_without_email(self, mock_send):
        from .models import NewsletterSubscriber

        mock_send.return_value = {'success': True, 'message': 'Email sent successfully'}

        first_response = self.client.post(
            self.subscribe_url,
            {'email': 'existing@example.com'},
            format='json',
        )
        self.assertEqual(first_response.status_code, status.HTTP_200_OK)
        confirm_url = mock_send.call_args.kwargs['confirm_url']
        raw_confirm = self._extract_token(confirm_url)

        confirm_resp = self.client.post(
            self.confirm_url,
            {'token': raw_confirm},
            format='json',
        )
        self.assertEqual(confirm_resp.status_code, status.HTTP_200_OK)
        sub = NewsletterSubscriber.objects.get(email='existing@example.com')
        original_confirmed_at = sub.confirmed_at

        # Duplicate subscribe (including mixed case) sends ZERO email & matches exact neutral payload
        mock_send.reset_mock()
        dup_response = self.client.post(
            self.subscribe_url,
            {'email': 'EXISTING@Example.com'},
            format='json',
        )
        self.assertEqual(dup_response.status_code, first_response.status_code)
        self.assertEqual(dup_response.data, first_response.data)
        mock_send.assert_not_called()

        sub.refresh_from_db()
        self.assertEqual(sub.status, 'confirmed')
        self.assertEqual(sub.confirmed_at, original_confirmed_at)

    @patch('communications.api_views.email_service.send_newsletter_confirmation')
    def test_full_api_lifecycle_resend_confirm_unsubscribe_and_fresh_resubscribe(self, mock_send):
        from .models import NewsletterSubscriber

        mock_send.return_value = {'success': True, 'message': 'Email sent successfully'}

        # 1. Initial subscribe
        resp1 = self.client.post(self.subscribe_url, {'email': 'journey@example.com'}, format='json')
        self.assertEqual(resp1.status_code, status.HTTP_200_OK)
        confirm_1 = self._extract_token(mock_send.call_args.kwargs['confirm_url'])

        # 2. Pending resend rotates token and invalidates confirm_1
        resp2 = self.client.post(self.subscribe_url, {'email': 'journey@example.com'}, format='json')
        self.assertEqual(resp2.status_code, status.HTTP_200_OK)
        confirm_2 = self._extract_token(mock_send.call_args.kwargs['confirm_url'])
        unsub_2 = self._extract_token(mock_send.call_args.kwargs['unsubscribe_url'])
        self.assertNotEqual(confirm_1, confirm_2)

        old_confirm_resp = self.client.post(self.confirm_url, {'token': confirm_1}, format='json')
        self.assertEqual(old_confirm_resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(old_confirm_resp.data['code'], 'token_invalid')

        # 3. Confirm with confirm_2 succeeds; replay fails
        ok_confirm = self.client.post(self.confirm_url, {'token': confirm_2}, format='json')
        self.assertEqual(ok_confirm.status_code, status.HTTP_200_OK)
        self.assertEqual(ok_confirm.data['status'], 'confirmed')

        replay_confirm = self.client.post(self.confirm_url, {'token': confirm_2}, format='json')
        self.assertEqual(replay_confirm.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(replay_confirm.data['code'], 'token_invalid')

        # 4. Unsubscribe succeeds & repeat is idempotent
        unsub_resp = self.client.post(self.unsubscribe_url, {'token': unsub_2}, format='json')
        self.assertEqual(unsub_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(unsub_resp.data['status'], 'unsubscribed')

        repeat_unsub = self.client.post(self.unsubscribe_url, {'token': unsub_2}, format='json')
        self.assertEqual(repeat_unsub.status_code, status.HTTP_200_OK)
        self.assertEqual(repeat_unsub.data['status'], 'unsubscribed')

        sub = NewsletterSubscriber.objects.get(email='journey@example.com')
        self.assertEqual(sub.status, 'unsubscribed')
        self.assertIsNone(sub.confirmed_at)

        # 5. Re-subscribe enters fresh pending state; old unsubscribe token fails; new confirm works
        resub_resp = self.client.post(self.subscribe_url, {'email': 'journey@example.com'}, format='json')
        self.assertEqual(resub_resp.status_code, status.HTTP_200_OK)
        confirm_3 = self._extract_token(mock_send.call_args.kwargs['confirm_url'])
        unsub_3 = self._extract_token(mock_send.call_args.kwargs['unsubscribe_url'])

        stale_unsub = self.client.post(self.unsubscribe_url, {'token': unsub_2}, format='json')
        self.assertEqual(stale_unsub.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(stale_unsub.data['code'], 'token_invalid')

        confirm_3_resp = self.client.post(self.confirm_url, {'token': confirm_3}, format='json')
        self.assertEqual(confirm_3_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(confirm_3_resp.data['status'], 'confirmed')

        unsub_3_resp = self.client.post(self.unsubscribe_url, {'token': unsub_3}, format='json')
        self.assertEqual(unsub_3_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(unsub_3_resp.data['status'], 'unsubscribed')

    @patch('communications.api_views.email_service.send_newsletter_confirmation')
    def test_subscribe_supports_authenticated_user_and_tolerates_invalid_jwt(self, mock_send):
        from .models import NewsletterSubscriber

        mock_send.return_value = {'success': True, 'message': 'Email sent successfully'}
        user = User.objects.create_user(
            username='nl_auth_customer',
            email='nlauth@example.com',
            password='StrongPassword123!',
            user_type='customer',
        )
        token = str(AccessToken.for_user(user))
        auth_resp = self.client.post(
            self.subscribe_url,
            {'email': 'nlauth@example.com'},
            format='json',
            HTTP_AUTHORIZATION=f'Bearer {token}',
        )
        self.assertEqual(auth_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(NewsletterSubscriber.objects.get(email='nlauth@example.com').user_id, user.pk)

        bad_jwt_resp = self.client.post(
            self.subscribe_url,
            {'email': 'guestjwt@example.com'},
            format='json',
            HTTP_AUTHORIZATION='Bearer malformed.jwt.token',
        )
        self.assertEqual(bad_jwt_resp.status_code, status.HTTP_200_OK)
        self.assertIsNone(NewsletterSubscriber.objects.get(email='guestjwt@example.com').user_id)

    @patch('communications.api_views.email_service.send_newsletter_confirmation')
    def test_subscribe_email_failure_and_timeout_persist_record_and_sanitize_errors(self, mock_send):
        from .models import NewsletterSubscriber

        mock_send.return_value = {
            'success': False,
            'message': 'SMTP email delivery timed out against internal-secret-host',
        }
        timeout_resp = self.client.post(
            self.subscribe_url,
            {'email': 'timeout@example.com'},
            format='json',
        )
        self.assertEqual(timeout_resp.status_code, status.HTTP_200_OK)
        expected_neutral_payload = {
            'status': 'pending_confirmation',
            'message': (
                'If this email address is eligible to subscribe, a confirmation link has been '
                'sent to your inbox. Please check your email within 24 hours to confirm your '
                'subscription.'
            ),
        }
        self.assertEqual(timeout_resp.data, expected_neutral_payload)
        self.assertNotIn('confirmation_email_sent', timeout_resp.data)
        self.assertNotIn('internal-secret-host', str(timeout_resp.data))

        saved = NewsletterSubscriber.objects.get(email='timeout@example.com')
        self.assertEqual(saved.status, 'pending')
        self.assertEqual(saved.confirmation_email_status, 'failed')
        self.assertEqual(saved.confirmation_email_error, 'Email delivery timed out.')
        self.assertIsNone(saved.confirmation_sent_at)

        # Unexpected exception is caught and recorded cleanly while returning the same neutral response
        mock_send.side_effect = RuntimeError('secret-password-leak')
        exc_resp = self.client.post(
            self.subscribe_url,
            {'email': 'boom@example.com'},
            format='json',
        )
        self.assertEqual(exc_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(exc_resp.data, expected_neutral_payload)
        self.assertNotIn('confirmation_email_sent', exc_resp.data)
        self.assertNotIn('secret-password-leak', str(exc_resp.data))
        boom_row = NewsletterSubscriber.objects.get(email='boom@example.com')
        self.assertEqual(boom_row.confirmation_email_status, 'failed')
        self.assertNotIn('secret-password-leak', boom_row.confirmation_email_error)

    @patch('communications.api_views.email_service.send_newsletter_confirmation')
    def test_subscribe_returns_identical_uniform_response_across_all_states_and_smtp_failure(self, mock_send):
        """
        FC-032B3A: Every valid, unthrottled subscribe request returns the exact same
        HTTP 200 payload (keys and message) across new, pending, confirmed, unsubscribed,
        and SMTP-failure/timeout states so nothing reveals subscriber or delivery state.
        """
        from .models import NewsletterSubscriber

        expected_payload = {
            'status': 'pending_confirmation',
            'message': (
                'If this email address is eligible to subscribe, a confirmation link has been '
                'sent to your inbox. Please check your email within 24 hours to confirm your '
                'subscription.'
            ),
        }

        # 1. Newly submitted (SMTP succeeds)
        mock_send.return_value = {'success': True, 'message': 'Email sent successfully'}
        new_resp = self.client.post(self.subscribe_url, {'email': 'uniform@example.com'}, format='json')

        # 2. Already pending resend (SMTP succeeds)
        pending_resp = self.client.post(self.subscribe_url, {'email': 'UNIFORM@example.com'}, format='json')
        confirm_token = self._extract_token(mock_send.call_args.kwargs['confirm_url'])
        unsub_token = self._extract_token(mock_send.call_args.kwargs['unsubscribe_url'])

        # Confirm the subscriber
        self.assertEqual(
            self.client.post(self.confirm_url, {'token': confirm_token}, format='json').status_code,
            status.HTTP_200_OK,
        )

        # 3. Already confirmed duplicate (SMTP healthy -> zero email sent)
        mock_send.reset_mock()
        confirmed_resp = self.client.post(self.subscribe_url, {'email': 'uniform@example.com'}, format='json')
        mock_send.assert_not_called()

        # 4. Already confirmed duplicate during an SMTP outage (still identical, zero email sent)
        cache.clear()
        mock_send.return_value = {'success': False, 'message': 'SMTP email delivery timed out'}
        confirmed_during_outage_resp = self.client.post(
            self.subscribe_url,
            {'email': 'uniform@example.com'},
            format='json',
        )
        mock_send.assert_not_called()

        # Confirm subscriber was not downgraded
        confirmed_row = NewsletterSubscriber.objects.get(email='uniform@example.com')
        self.assertEqual(confirmed_row.status, 'confirmed')
        self.assertIsNotNone(confirmed_row.confirmed_at)

        # 5. Previously unsubscribed subscribing again (SMTP succeeds)
        self.assertEqual(
            self.client.post(self.unsubscribe_url, {'token': unsub_token}, format='json').status_code,
            status.HTTP_200_OK,
        )
        mock_send.return_value = {'success': True, 'message': 'Email sent successfully'}
        resub_resp = self.client.post(self.subscribe_url, {'email': 'uniform@example.com'}, format='json')

        # 6. New address when SMTP fails / times out
        mock_send.return_value = {'success': False, 'message': 'SMTP email delivery timed out'}
        smtp_fail_resp = self.client.post(
            self.subscribe_url,
            {'email': 'outage-new@example.com'},
            format='json',
        )

        for label, resp in (
            ('new', new_resp),
            ('pending', pending_resp),
            ('confirmed', confirmed_resp),
            ('confirmed_during_outage', confirmed_during_outage_resp),
            ('unsubscribed_resubscribe', resub_resp),
            ('smtp_failure', smtp_fail_resp),
        ):
            with self.subTest(state=label):
                self.assertEqual(resp.status_code, status.HTTP_200_OK)
                self.assertEqual(set(resp.data.keys()), {'status', 'message'})
                self.assertNotIn('confirmation_email_sent', resp.data)
                self.assertEqual(resp.data, expected_payload)

        # Internal DB failure tracking remains accurate without being exposed publicly
        outage_row = NewsletterSubscriber.objects.get(email='outage-new@example.com')
        self.assertEqual(outage_row.status, 'pending')
        self.assertEqual(outage_row.confirmation_email_status, 'failed')
        self.assertEqual(outage_row.confirmation_email_error, 'Email delivery timed out.')

    @patch('communications.api_views.email_service.send_newsletter_confirmation')
    def test_subscribe_delivery_status_db_update_failure_is_logged_and_returns_uniform_response(self, mock_send):
        """
        FC-032B3A: A database exception in the finally delivery-status update must be
        caught and safely logged (subscriber PK only, no PII/tokens/URLs), must not
        return HTTP 500, and must not roll back or delete the persisted subscriber.
        """
        from django.db import DatabaseError
        from django.db.models.query import QuerySet
        from .models import NewsletterSubscriber

        expected_payload = {
            'status': 'pending_confirmation',
            'message': (
                'If this email address is eligible to subscribe, a confirmation link has been '
                'sent to your inbox. Please check your email within 24 hours to confirm your '
                'subscription.'
            ),
        }

        for scenario, email_addr, send_return in (
            ('smtp_success_then_db_fail', 'dbfail-ok@example.com', {'success': True, 'message': 'Email sent successfully'}),
            ('smtp_fail_then_db_fail', 'dbfail-err@example.com', {'success': False, 'message': 'SMTP email delivery timed out'}),
        ):
            with self.subTest(scenario=scenario):
                captured_urls = {}

                def fake_send(subscriber, confirm_url, unsubscribe_url, timeout=None):
                    captured_urls['confirm_url'] = confirm_url
                    captured_urls['unsubscribe_url'] = unsubscribe_url
                    return send_return

                mock_send.side_effect = fake_send

                with patch.object(
                    QuerySet,
                    'update',
                    side_effect=DatabaseError('simulated-db-connection-drop-secret'),
                ), self.assertLogs('communications.api_views', level='ERROR') as log_ctx:
                    resp = self.client.post(
                        self.subscribe_url,
                        {'email': email_addr},
                        format='json',
                    )

                self.assertEqual(resp.status_code, status.HTTP_200_OK)
                self.assertEqual(resp.data, expected_payload)
                self.assertNotIn('confirmation_email_sent', resp.data)
                self.assertNotIn('simulated-db-connection-drop-secret', str(resp.data))

                # Subscriber record remains persisted (not deleted or rolled back)
                saved = NewsletterSubscriber.objects.get(email=email_addr)
                self.assertEqual(saved.status, 'pending')

                # Log records subscriber PK safely without exposing email, raw tokens, URLs, or DB secret
                combined_logs = '\n'.join(log_ctx.output)
                self.assertIn(f'#{saved.pk}', combined_logs)
                self.assertIn('Failed to persist confirmation delivery status', combined_logs)
                self.assertNotIn(email_addr, combined_logs)
                self.assertNotIn(captured_urls['confirm_url'], combined_logs)
                self.assertNotIn(captured_urls['unsubscribe_url'], combined_logs)
                self.assertNotIn(self._extract_token(captured_urls['confirm_url']), combined_logs)
                self.assertNotIn(self._extract_token(captured_urls['unsubscribe_url']), combined_logs)
                self.assertNotIn('simulated-db-connection-drop-secret', combined_logs)

    @patch('communications.api_views.email_service.send_newsletter_confirmation')
    def test_subscribe_stale_delivery_attempt_cannot_overwrite_newer_cycle_confirmed_or_unsubscribed_state(
        self,
        mock_send,
    ):
        """
        FC-032B3A: The finally delivery-status update is scoped to
        (pk, status='pending', confirmation_token_hash), so an older in-flight delivery
        attempt affects 0 rows and cannot overwrite a newer resend cycle, a confirmed
        subscriber, or an unsubscribed subscriber.
        """
        from django.db.models.query import QuerySet
        from django.utils import timezone
        from .models import NewsletterSubscriber

        original_update = QuerySet.update

        # Subcase A: Newer resend rotates confirmation token and succeeds while older attempt fails
        update_row_counts_a = []
        newer_sent_at = timezone.now()
        newer_cycle_state = {}

        def fake_send_rotated(subscriber, confirm_url, unsubscribe_url, timeout=None):
            # Simulate a newer resend arriving and completing while this older attempt is in-flight
            newer_sub, _, _, should_send = NewsletterSubscriber.register_subscription(
                email='stale-rotate@example.com',
            )
            self.assertTrue(should_send)
            newer_cycle_state['hash'] = newer_sub.confirmation_token_hash
            NewsletterSubscriber.objects.filter(
                pk=newer_sub.pk,
                status='pending',
                confirmation_token_hash=newer_sub.confirmation_token_hash,
            ).update(
                confirmation_email_status='sent',
                confirmation_sent_at=newer_sent_at,
                confirmation_email_error='',
            )
            return {'success': False, 'message': 'SMTP email delivery timed out'}

        def spy_update_a(qs, **kwargs):
            rows = original_update(qs, **kwargs)
            if qs.model is NewsletterSubscriber and 'confirmation_email_status' in kwargs:
                if kwargs.get('confirmation_email_status') == 'failed':
                    update_row_counts_a.append(rows)
            return rows

        mock_send.side_effect = fake_send_rotated
        with patch.object(QuerySet, 'update', autospec=True, side_effect=spy_update_a):
            resp_a = self.client.post(
                self.subscribe_url,
                {'email': 'stale-rotate@example.com'},
                format='json',
            )
        self.assertEqual(resp_a.status_code, status.HTTP_200_OK)
        self.assertEqual(update_row_counts_a, [0])

        row_a = NewsletterSubscriber.objects.get(email='stale-rotate@example.com')
        self.assertEqual(row_a.status, 'pending')
        self.assertEqual(row_a.confirmation_token_hash, newer_cycle_state['hash'])
        self.assertEqual(row_a.confirmation_email_status, 'sent')
        self.assertEqual(row_a.confirmation_email_error, '')
        self.assertEqual(row_a.confirmation_sent_at, newer_sent_at)

        # Subcase B: Subscriber confirms while older delivery attempt is in-flight
        update_row_counts_b = []

        def fake_send_confirmed(subscriber, confirm_url, unsubscribe_url, timeout=None):
            raw_confirm = self._extract_token(confirm_url)
            outcome, _ = NewsletterSubscriber.confirm_by_token(raw_confirm)
            self.assertEqual(outcome, 'confirmed')
            return {'success': False, 'message': 'SMTP email delivery failed'}

        def spy_update_b(qs, **kwargs):
            rows = original_update(qs, **kwargs)
            if qs.model is NewsletterSubscriber and kwargs.get('confirmation_email_status') == 'failed':
                update_row_counts_b.append(rows)
            return rows

        mock_send.side_effect = fake_send_confirmed
        with patch.object(QuerySet, 'update', autospec=True, side_effect=spy_update_b):
            resp_b = self.client.post(
                self.subscribe_url,
                {'email': 'stale-confirm@example.com'},
                format='json',
            )
        self.assertEqual(resp_b.status_code, status.HTTP_200_OK)
        self.assertEqual(update_row_counts_b, [0])

        row_b = NewsletterSubscriber.objects.get(email='stale-confirm@example.com')
        self.assertEqual(row_b.status, 'confirmed')
        self.assertIsNotNone(row_b.confirmed_at)
        self.assertEqual(row_b.confirmation_token_hash, '')
        self.assertNotEqual(row_b.confirmation_email_status, 'failed')
        self.assertEqual(row_b.confirmation_email_error, '')

        # Subcase C: Subscriber unsubscribes while older delivery attempt is in-flight
        update_row_counts_c = []

        def fake_send_unsubscribed(subscriber, confirm_url, unsubscribe_url, timeout=None):
            raw_unsub = self._extract_token(unsubscribe_url)
            outcome, _ = NewsletterSubscriber.unsubscribe_by_token(raw_unsub)
            self.assertEqual(outcome, 'unsubscribed')
            return {'success': True, 'message': 'Email sent successfully'}

        def spy_update_c(qs, **kwargs):
            rows = original_update(qs, **kwargs)
            if qs.model is NewsletterSubscriber and kwargs.get('confirmation_email_status') == 'sent':
                update_row_counts_c.append(rows)
            return rows

        mock_send.side_effect = fake_send_unsubscribed
        with patch.object(QuerySet, 'update', autospec=True, side_effect=spy_update_c):
            resp_c = self.client.post(
                self.subscribe_url,
                {'email': 'stale-unsub@example.com'},
                format='json',
            )
        self.assertEqual(resp_c.status_code, status.HTTP_200_OK)
        self.assertEqual(update_row_counts_c, [0])

        row_c = NewsletterSubscriber.objects.get(email='stale-unsub@example.com')
        self.assertEqual(row_c.status, 'unsubscribed')
        self.assertIsNotNone(row_c.unsubscribed_at)
        self.assertIsNone(row_c.confirmed_at)
        self.assertEqual(row_c.confirmation_token_hash, '')
        self.assertNotEqual(row_c.confirmation_email_status, 'sent')
        self.assertIsNone(row_c.confirmation_sent_at)

    def test_confirm_and_unsubscribe_reject_get_and_handle_expired_invalid_and_cross_purpose_tokens(self):
        from django.utils import timezone
        from .models import NewsletterSubscriber

        t0 = timezone.now()
        sub, raw_confirm, raw_unsub = NewsletterSubscriber.create_pending('methods@example.com', now=t0)

        # GET requests MUST return 405 and never mutate subscriber status
        get_confirm = self.client.get(f'{self.confirm_url}?token={raw_confirm}')
        self.assertEqual(get_confirm.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)
        get_unsub = self.client.get(f'{self.unsubscribe_url}?token={raw_unsub}')
        self.assertEqual(get_unsub.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)
        sub.refresh_from_db()
        self.assertEqual(sub.status, 'pending')

        # Missing / blank / header-injected tokens return 400
        for bad_tok in ({}, {'token': ''}, {'token': '   '}, {'token': 'abc\r\ndef'}):
            self.assertEqual(
                self.client.post(self.confirm_url, bad_tok, format='json').status_code,
                status.HTTP_400_BAD_REQUEST,
            )
            self.assertEqual(
                self.client.post(self.unsubscribe_url, bad_tok, format='json').status_code,
                status.HTTP_400_BAD_REQUEST,
            )

        # Cross-purpose tokens are rejected cleanly
        wrong_confirm = self.client.post(self.confirm_url, {'token': raw_unsub}, format='json')
        self.assertEqual(wrong_confirm.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(wrong_confirm.data['code'], 'token_invalid')

        wrong_unsub = self.client.post(self.unsubscribe_url, {'token': raw_confirm}, format='json')
        self.assertEqual(wrong_unsub.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(wrong_unsub.data['code'], 'token_invalid')

        # Expired confirmation token returns 400 token_expired and does NOT confirm
        expired_sub, expired_confirm, _ = NewsletterSubscriber.create_pending(
            'expired-api@example.com',
            now=t0 - timedelta(hours=25),
        )
        expired_resp = self.client.post(self.confirm_url, {'token': expired_confirm}, format='json')
        self.assertEqual(expired_resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(expired_resp.data['code'], 'token_expired')
        self.assertIn('24 hours', expired_resp.data['message'])
        expired_sub.refresh_from_db()
        self.assertEqual(expired_sub.status, 'pending')
        self.assertFalse(expired_sub.is_confirmed)

        # Pending subscriber can unsubscribe via API and invalidate their confirm link
        pending_unsub = self.client.post(self.unsubscribe_url, {'token': raw_unsub}, format='json')
        self.assertEqual(pending_unsub.status_code, status.HTTP_200_OK)
        self.assertEqual(pending_unsub.data['status'], 'unsubscribed')
        confirm_after_unsub = self.client.post(self.confirm_url, {'token': raw_confirm}, format='json')
        self.assertEqual(confirm_after_unsub.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(confirm_after_unsub.data['code'], 'token_invalid')

    @override_settings(
        REST_FRAMEWORK={
            **settings.REST_FRAMEWORK,
            'NUM_PROXIES': 2,
        }
    )
    @patch('communications.api_views.email_service.send_newsletter_confirmation')
    def test_newsletter_throttling_isolates_shared_nat_and_enforces_email_and_ip_ceilings(self, mock_send):
        mock_send.return_value = {'success': True, 'message': 'Email sent successfully'}
        nat_headers = {
            'REMOTE_ADDR': '172.18.0.5',
            'HTTP_X_FORWARDED_FOR': '203.0.113.99, 192.168.50.1, 192.168.50.119',
        }

        # Invalid 400 requests must NOT consume per-email quota
        for _ in range(4):
            bad = self.client.post(self.subscribe_url, {'email': 'bad-email'}, format='json', **nat_headers)
            self.assertEqual(bad.status_code, status.HTTP_400_BAD_REQUEST)

        # 3 valid subscribe/resend requests for alice@example.com succeed; 4th is throttled (429)
        for _ in range(3):
            ok = self.client.post(self.subscribe_url, {'email': 'alice@example.com'}, format='json', **nat_headers)
            self.assertEqual(ok.status_code, status.HTTP_200_OK)

        fourth_alice = self.client.post(
            self.subscribe_url,
            {'email': 'ALICE@example.com'},
            format='json',
            **nat_headers,
        )
        self.assertEqual(fourth_alice.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

        # Different subscriber behind the SAME shared NAT IP still succeeds
        bob_resp = self.client.post(self.subscribe_url, {'email': 'bob@example.com'}, format='json', **nat_headers)
        self.assertEqual(bob_resp.status_code, status.HTTP_200_OK)

        # Spoofing X-Forwarded-For prefix cannot bypass the 30/hour IP ceiling (already used 9 requests)
        for idx in range(21):
            spoofed_headers = {
                'REMOTE_ADDR': '172.18.0.5',
                'HTTP_X_FORWARDED_FOR': f'198.51.100.{idx + 1}, 192.168.50.1, 192.168.50.119',
            }
            resp = self.client.post(
                self.subscribe_url,
                {'email': f'user{idx}@example.com'},
                format='json',
                **spoofed_headers,
            )
            self.assertEqual(resp.status_code, status.HTTP_200_OK)

        ip_blocked = self.client.post(
            self.subscribe_url,
            {'email': 'user31@example.com'},
            format='json',
            REMOTE_ADDR='172.18.0.5',
            HTTP_X_FORWARDED_FOR='198.51.100.250, 192.168.50.1, 192.168.50.119',
        )
        self.assertEqual(ip_blocked.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

        # Confirm/unsubscribe endpoints enforce their own 30/hour IP throttle
        for _ in range(30):
            resp = self.client.post(
                self.confirm_url,
                {'token': 'a' * 43},
                format='json',
                REMOTE_ADDR='172.18.0.5',
                HTTP_X_FORWARDED_FOR='192.168.50.2, 192.168.50.119',
            )
            self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)

        action_blocked = self.client.post(
            self.unsubscribe_url,
            {'token': 'b' * 43},
            format='json',
            REMOTE_ADDR='172.18.0.5',
            HTTP_X_FORWARDED_FOR='192.168.50.2, 192.168.50.119',
        )
        self.assertEqual(action_blocked.status_code, status.HTTP_429_TOO_MANY_REQUESTS)


class NewsletterEmailServiceTests(TestCase):
    """FC-032B3: Newsletter confirmation email template and transport routing tests."""

    def setUp(self):
        self.email_service = EmailService()

    @override_settings(
        DEBUG=False,
        PASSWORD_RESET_EMAIL_PROVIDER='smtp',
        CONTACT_FORM_EMAIL_PROVIDER='',
        CONTACT_FORM_DEFAULT_FROM_EMAIL='',
        EMAIL_HOST='mails.hpc.ac.zw',
        EMAIL_PORT=465,
        EMAIL_USE_TLS=False,
        EMAIL_USE_SSL=True,
        EMAIL_HOST_USER='farmconnect@hpc.ac.zw',
        EMAIL_HOST_PASSWORD='test-password',
        DEFAULT_FROM_EMAIL='farmconnect@hpc.ac.zw',
        EMAIL_TIMEOUT=15,
        NEWSLETTER_EMAIL_TIMEOUT=8,
        CONTACT_FORM_NOTIFICATION_EMAIL='farmconnect@hpc.ac.zw',
    )
    @patch('backend.email_service.smtplib.SMTP_SSL')
    def test_newsletter_confirmation_renders_html_and_text_with_links_and_8s_org_smtp(self, mock_smtp_ssl):
        from .models import NewsletterSubscriber

        sub, _, _ = NewsletterSubscriber.create_pending('reader@example.com')
        confirm_url = 'https://farmconnect.hpc.ac.zw/newsletter/confirm?token=confirm_tok_1234567890'
        unsubscribe_url = 'https://farmconnect.hpc.ac.zw/newsletter/unsubscribe?token=unsub_tok_1234567890'

        result = self.email_service.send_newsletter_confirmation(
            subscriber=sub,
            confirm_url=confirm_url,
            unsubscribe_url=unsubscribe_url,
        )
        self.assertTrue(result['success'])

        mock_smtp_ssl.assert_called_once()
        _, kwargs = mock_smtp_ssl.call_args
        self.assertEqual(kwargs['timeout'], 8)

        server = mock_smtp_ssl.return_value.__enter__.return_value
        send_args = server.sendmail.call_args[0]
        self.assertEqual(send_args[0], 'farmconnect@hpc.ac.zw')
        self.assertEqual(send_args[1], ['reader@example.com'])

        parsed = message_from_string(send_args[2])
        self.assertEqual(parsed['Subject'], 'Confirm your FarmConnect newsletter subscription')
        self.assertEqual(parsed['From'], 'farmconnect@hpc.ac.zw')
        self.assertEqual(parsed['To'], 'reader@example.com')
        self.assertEqual(parsed['Reply-To'], 'farmconnect@hpc.ac.zw')

        parts = {part.get_content_type(): part.get_payload(decode=True).decode('utf-8') for part in parsed.walk() if not part.is_multipart()}
        self.assertIn('text/plain', parts)
        self.assertIn('text/html', parts)
        for body in (parts['text/plain'], parts['text/html']):
            self.assertIn(confirm_url, body)
            self.assertIn(unsubscribe_url, body)
            self.assertIn('24 hours', body)
            self.assertIn('farmconnect@hpc.ac.zw', body)

    @override_settings(
        DEBUG=True,
        PASSWORD_RESET_EMAIL_PROVIDER='django',
        CONTACT_FORM_EMAIL_PROVIDER='smtp',
        CONTACT_FORM_EMAIL_HOST='relay.hpc.ac.zw',
        CONTACT_FORM_EMAIL_PORT=587,
        CONTACT_FORM_EMAIL_USE_TLS=True,
        CONTACT_FORM_EMAIL_USE_SSL=False,
        CONTACT_FORM_EMAIL_HOST_USER='ndube@hpc.ac.zw',
        CONTACT_FORM_EMAIL_HOST_PASSWORD='dev-smtp-password',
        CONTACT_FORM_DEFAULT_FROM_EMAIL='ndube@hpc.ac.zw',
        NEWSLETTER_EMAIL_TIMEOUT=8,
    )
    @patch('backend.email_service.EmailMultiAlternatives.send')
    @patch('backend.email_service.smtplib.SMTP')
    def test_newsletter_confirmation_reuses_dev_org_smtp_without_affecting_password_reset(
        self,
        mock_smtp,
        mock_django_send,
    ):
        from .models import NewsletterSubscriber

        sub, _, _ = NewsletterSubscriber.create_pending('devreader@example.com')
        result = self.email_service.send_newsletter_confirmation(
            subscriber=sub,
            confirm_url='https://farmconnect.hpc.ac.zw/newsletter/confirm?token=dev_confirm_123456',
            unsubscribe_url='https://farmconnect.hpc.ac.zw/newsletter/unsubscribe?token=dev_unsub_123456',
        )
        self.assertTrue(result['success'])
        mock_smtp.assert_called_once()
        self.assertEqual(mock_smtp.call_args.kwargs['timeout'], 8)
        mock_django_send.assert_not_called()
