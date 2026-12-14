import datetime

from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.utils import timezone

from .models import TableReserve


class TableReserveTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('asha', 'asha@example.com', 'pw')
        self.client.force_login(self.user)
        self.tomorrow = (timezone.localdate() + datetime.timedelta(days=1)).isoformat()

    def reserve(self, **overrides):
        return self.client.post('/', {'date': self.tomorrow, 'time': '19:30', 'member': '4', **overrides}, follow=True)

    def test_valid_reservation_saved_for_user(self):
        response = self.reserve()
        self.assertContains(response, 'reserved')
        reservation = TableReserve.objects.get()
        self.assertEqual(reservation.user, self.user)
        self.assertEqual(reservation.member, 4)

    def test_invalid_reservations_rejected(self):
        yesterday = (timezone.localdate() - datetime.timedelta(days=1)).isoformat()
        self.assertContains(self.reserve(date=yesterday), 'today or a future date')
        self.assertContains(self.reserve(time='23:30'), 'between 09:00 and 22:00')
        self.assertContains(self.reserve(member='20'), 'between 1 and 6')
        self.reserve(date='')
        self.assertFalse(TableReserve.objects.exists())

    def test_anonymous_redirected_to_login(self):
        self.client.logout()
        response = self.client.post('/', {'date': self.tomorrow, 'time': '19:30', 'member': '2'})
        self.assertRedirects(response, '/Account/login', fetch_redirect_response=False)


class LegalPagesTests(TestCase):
    def test_policy_pages_render_and_link_each_other(self):
        for path, heading in [('/privacy', 'Privacy Policy'), ('/terms', 'Terms of Service'),
                              ('/refunds', 'Cancellation &amp; Refund Policy'), ('/delivery', 'Delivery Policy')]:
            response = self.client.get(path)
            self.assertContains(response, heading)
            self.assertContains(response, 'Last updated')
            for other in ('/privacy', '/terms', '/refunds', '/delivery'):
                self.assertContains(response, f'href="{other}"')

    def test_policies_are_linked_from_footer_and_sign_in(self):
        self.assertContains(self.client.get('/'), 'href="/privacy"')
        sign_in = self.client.get('/Account/login')
        self.assertContains(sign_in, 'href="/terms"')
        self.assertContains(sign_in, 'href="/privacy"')


class DemoBannerTests(TestCase):
    @override_settings(DEMO_MODE=True)
    def test_banner_shown_in_demo_mode(self):
        self.assertContains(self.client.get('/'), 'Portfolio demo.')

    @override_settings(DEMO_MODE=False)
    def test_no_banner_otherwise(self):
        self.assertNotContains(self.client.get('/'), 'Portfolio demo.')


class HomeForGoogleReviewTests(TestCase):
    def test_home_is_public_names_the_app_and_explains_google_sign_in(self):
        response = self.client.get('/')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '<title>Wishfood')
        self.assertContains(response, 'About Wishfood')
        self.assertContains(response, 'How Wishfood uses Google sign-in')
        self.assertContains(response, 'href="/privacy"')

    @override_settings(GOOGLE_SITE_VERIFICATION='abc123')
    def test_search_console_tag(self):
        self.assertContains(self.client.get('/'), '<meta name="google-site-verification" content="abc123">')

