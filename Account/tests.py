from datetime import timedelta
from unittest import mock

from authlib.integrations.base_client.errors import MismatchingStateError
from django.contrib.auth.models import User
from django.core import mail
from django.test import TestCase, override_settings

from .models import Customer, User_otp
from . import google, otp


@override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
class EmailCodeSignInTests(TestCase):
    def request_code(self, email='asha@example.com', **extra):
        return self.client.post('/Account/login', {'email': email}, **extra)

    def latest_code(self, email='asha@example.com'):
        return User_otp.objects.filter(email=email).latest('id').otp

    def test_every_user_gets_a_customer(self):
        admin = User.objects.create_superuser('boss', 'boss@example.com', 'pw')
        self.assertTrue(Customer.objects.filter(user=admin).exists())

    def test_new_email_gets_an_account_after_verifying(self):
        response = self.request_code('  Asha@Example.com ')
        self.assertRedirects(response, '/Account/login/code')
        self.assertIn(self.latest_code(), mail.outbox[0].body)
        self.assertFalse(User.objects.filter(email='asha@example.com').exists())  # nothing created yet

        response = self.client.post('/Account/login/code', {'otp': self.latest_code()})
        self.assertRedirects(response, '/', fetch_redirect_response=False)
        user = User.objects.get(email='asha@example.com')
        self.assertEqual(user.username, 'asha')
        self.assertFalse(user.has_usable_password())
        self.assertEqual(int(self.client.session['_auth_user_id']), user.id)

    def test_existing_account_signs_in_by_email(self):
        existing = User.objects.create_user('ItsMeYash', 'yash@example.com', 'old-password')
        self.request_code('yash@example.com')
        self.client.post('/Account/login/code', {'otp': self.latest_code('yash@example.com')})
        self.assertEqual(int(self.client.session['_auth_user_id']), existing.id)
        self.assertEqual(User.objects.filter(email='yash@example.com').count(), 1)

    def test_password_login_is_gone(self):
        User.objects.create_user('asha', 'asha@example.com', 'secret-pass-123')
        response = self.client.post('/Account/login', {'username': 'asha', 'password': 'secret-pass-123'})
        self.assertNotIn('_auth_user_id', self.client.session)
        self.assertContains(response, 'valid email')
        self.assertRedirects(self.client.get('/Account/signup'), '/Account/login', fetch_redirect_response=False)
        self.assertEqual(self.client.get('/Account/change-password').status_code, 404)

    def test_wrong_code_counts_attempts(self):
        self.request_code()
        response = self.client.post('/Account/login/code', {'otp': '000000'})
        self.assertContains(response, '4 attempts left')
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_attempts_are_limited(self):
        self.request_code()
        code = self.latest_code()
        for _ in range(otp.MAX_ATTEMPTS):
            otp.verify('asha@example.com', '000000')
        user, error, can_retry = otp.verify('asha@example.com', code)
        self.assertIsNone(user)
        self.assertFalse(can_retry)

    def test_code_expires_and_is_single_use(self):
        self.request_code()
        record = User_otp.objects.get(email='asha@example.com')
        user, _, _ = otp.verify('asha@example.com', record.otp)
        self.assertIsNotNone(user)
        self.assertIsNone(otp.verify('asha@example.com', record.otp)[0])  # used up

        User_otp.objects.all().delete()
        self.request_code()
        record = User_otp.objects.get(email='asha@example.com')
        User_otp.objects.filter(pk=record.pk).update(time_st=record.time_st - otp.OTP_TTL - timedelta(seconds=1))
        self.assertIn('expired', otp.verify('asha@example.com', record.otp)[1])

    def test_resend_is_rate_limited(self):
        self.request_code()
        self.client.post('/Account/login/resend')
        self.assertEqual(len(mail.outbox), 1)  # cooldown
        User_otp.objects.update(time_st=User_otp.objects.first().time_st - otp.RESEND_AFTER)
        self.client.post('/Account/login/resend')
        self.assertEqual(len(mail.outbox), 2)
        old, new = User_otp.objects.order_by('id')
        self.assertIsNone(otp.verify('asha@example.com', old.otp)[0] if old.otp != new.otp else None)

    def test_hourly_cap(self):
        for _ in range(otp.MAX_CODES_PER_HOUR):
            User_otp.objects.create(email='asha@example.com', otp='123456')
        User_otp.objects.update(time_st=User_otp.objects.first().time_st - otp.RESEND_AFTER)
        self.assertGreater(otp.wait_before_sending('asha@example.com'), 0)

    def test_next_redirect_is_kept_but_never_offsite(self):
        self.client.get('/Account/login?next=/store/cart')
        self.request_code()
        response = self.client.post('/Account/login/code', {'otp': self.latest_code()})
        self.assertRedirects(response, '/store/cart', fetch_redirect_response=False)

        self.client.logout()
        self.client.get('/Account/login?next=https://evil.example.com/')
        self.request_code('ravi@example.com')
        response = self.client.post('/Account/login/code', {'otp': self.latest_code('ravi@example.com')})
        self.assertRedirects(response, '/', fetch_redirect_response=False)

    def test_email_failure_is_reported_not_crashing(self):
        with mock.patch('Account.otp.send_mail', side_effect=OSError('smtp down')):
            response = self.request_code()
        self.assertContains(response, 'send the email right now')

    def test_verify_page_needs_an_email_first(self):
        self.assertRedirects(self.client.get('/Account/login/code'), '/Account/login', fetch_redirect_response=False)


def google_token(**userinfo):
    info = {'sub': 'google-123', 'email': 'asha@example.com', 'email_verified': True, 'given_name': 'Asha', 'family_name': 'Rao'}
    info.update(userinfo)
    return {'userinfo': info}


@override_settings(GOOGLE_CLIENT_ID='client-id', GOOGLE_CLIENT_SECRET='client-secret')
class GoogleSignInTests(TestCase):
    def setUp(self):
        google.oauth.register('google', client_id='client-id', client_secret='client-secret',
                              server_metadata_url='https://accounts.google.com/.well-known/openid-configuration',
                              client_kwargs={'scope': 'openid email profile'})
        self.addCleanup(google.oauth._registry.pop, 'google', None)
        self.addCleanup(google.oauth._clients.pop, 'google', None)

    def callback(self, token=None, error=None):
        with mock.patch.object(google.oauth.google, 'authorize_access_token',
                               side_effect=error, return_value=token):
            return self.client.get('/Account/google/callback?code=x&state=y')

    def test_login_page_offers_google(self):
        self.assertContains(self.client.get('/Account/login'), 'Continue with Google')

    def test_new_google_user_is_created_with_name_and_linked(self):
        response = self.callback(google_token())
        self.assertRedirects(response, '/', fetch_redirect_response=False)
        user = User.objects.get(email='asha@example.com')
        self.assertEqual((user.first_name, user.customer.name, user.customer.google_sub), ('Asha', 'Asha Rao', 'google-123'))
        self.assertFalse(user.has_usable_password())

    def test_google_signs_into_existing_account_with_same_email(self):
        existing = User.objects.create_user('asha', 'Asha@Example.com', 'pw')
        self.callback(google_token())
        self.assertEqual(int(self.client.session['_auth_user_id']), existing.id)
        existing.customer.refresh_from_db()
        self.assertEqual(existing.customer.google_sub, 'google-123')

    def test_linked_account_found_even_if_google_email_changes(self):
        self.callback(google_token())
        self.client.logout()
        self.callback(google_token(email='asha.new@example.com'))
        self.assertEqual(User.objects.count(), 1)

    def test_unverified_google_email_is_refused(self):
        self.callback(google_token(email_verified=False))
        self.assertNotIn('_auth_user_id', self.client.session)
        self.assertFalse(User.objects.exists())

    def test_tampered_or_cancelled_callback_is_refused(self):
        response = self.callback(error=MismatchingStateError())
        self.assertRedirects(response, '/Account/login', fetch_redirect_response=False)
        self.assertNotIn('_auth_user_id', self.client.session)


class GoogleNotConfiguredTests(TestCase):
    def test_button_hidden_and_route_safe(self):
        with mock.patch.object(google, 'enabled', return_value=False):
            self.assertNotContains(self.client.get('/Account/login'), 'Continue with Google')
            self.assertRedirects(self.client.get('/Account/google'), '/Account/login', fetch_redirect_response=False)
