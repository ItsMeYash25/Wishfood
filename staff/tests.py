import io
import tempfile
from datetime import timedelta
from unittest import mock

from django.contrib.auth.models import User
from django.core.management import CommandError, call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from Home.models import Contact, TableReserve
from store.models import Category, OrderItem, Orders, Product
from .templatetags.staff_tags import inr

PAGES = ['dashboard', 'orders', 'board', 'menu', 'product_new', 'reservations', 'customers', 'messages']


@override_settings(CHROMA_PATH=tempfile.mkdtemp())
class StaffPortalTests(TestCase):
    def setUp(self):
        self.staff = User.objects.create_user('chef', 'chef@example.com', 'pw', is_staff=True)
        self.customer = User.objects.create_user('asha', 'asha@example.com', 'pw')
        category = Category.objects.create(name='Punjabi')
        self.dal = Product.objects.create(name='Dal Makhani', price=219, category=category, description='Black lentils.')
        self.order = Orders.objects.create(customer=self.customer.customer, complete=True, status='paid',
                                           paid_at=timezone.now() - timedelta(minutes=5), amount_paid=438,
                                           delivery_name='Asha Rao', phone='8123456789', address='12 MG Road, Camp')
        OrderItem.objects.create(order=self.order, product=self.dal, quantity=2)
        TableReserve.objects.create(user=self.customer, date=timezone.localdate() + timedelta(days=1),
                                    time='19:30', member=4)
        Contact.objects.create(name='Asha', email='asha@example.com', desc='Loved the dal!', date=timezone.localdate())
        self.client.force_login(self.staff)

    def test_only_staff_can_open_the_portal(self):
        self.client.force_login(self.customer)
        for name in PAGES:
            response = self.client.get(reverse(f'staff:{name}'))
            self.assertEqual(response.status_code, 302, name)
            self.assertIn('/Account/login', response['Location'])
        self.client.logout()
        self.assertEqual(self.client.get(reverse('staff:dashboard')).status_code, 302)

    def test_every_page_renders(self):
        for name in PAGES:
            self.assertEqual(self.client.get(reverse(f'staff:{name}')).status_code, 200, name)
        self.assertContains(self.client.get(reverse('staff:order_detail', args=[self.order.id])), 'Asha Rao')

    def test_dashboard_numbers(self):
        response = self.client.get(reverse('staff:dashboard'))
        self.assertEqual(response.context['orders_today'], 1)
        self.assertEqual(response.context['revenue_today'], 438)
        self.assertEqual(response.context['active_orders'], 1)
        self.assertEqual(response.context['top_dishes'][0]['product__name'], 'Dal Makhani')
        self.assertContains(response, 'Show as table')

    def test_board_advances_orders_one_step(self):
        self.assertContains(self.client.get(reverse('staff:board')), 'Start preparing')
        url = reverse('staff:order_status', args=[self.order.id])
        self.client.post(url, {'advance': '1', 'next': reverse('staff:board')})
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, 'preparing')

    def test_status_change_rejects_cart_and_unknown_values(self):
        url = reverse('staff:order_status', args=[self.order.id])
        for bad in ('cart', 'teleported'):
            self.client.post(url, {'status': bad})
            self.order.refresh_from_db()
            self.assertEqual(self.order.status, 'paid')
        self.client.post(url, {'status': 'cancelled'})
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, 'cancelled')

    def test_status_change_never_redirects_offsite(self):
        response = self.client.post(reverse('staff:order_status', args=[self.order.id]),
                                    {'status': 'preparing', 'next': 'https://evil.example.com/'})
        self.assertEqual(response['Location'], reverse('staff:orders'))

    def test_order_search_and_filters(self):
        orders = reverse('staff:orders')
        self.assertEqual(self.client.get(orders, {'q': '8123456789'}).context['page'].paginator.count, 1)
        self.assertEqual(self.client.get(orders, {'q': f'#{self.order.id}'}).context['page'].paginator.count, 1)
        self.assertEqual(self.client.get(orders, {'status': 'delivered'}).context['page'].paginator.count, 0)

    def test_sold_out_dishes_leave_the_menu_and_cannot_be_added(self):
        self.client.post(reverse('staff:product_toggle', args=[self.dal.id]))
        self.dal.refresh_from_db()
        self.assertFalse(self.dal.is_available)
        self.assertNotContains(self.client.get('/store/'), f'data-product-id="{self.dal.id}"')  # its card is gone
        response = self.client.post('/store/update_item', f'{{"productId": {self.dal.id}, "action": "add"}}',
                                    content_type='application/json')
        self.assertEqual(response.status_code, 409)

    def test_add_dish_and_reject_bad_price(self):
        data = {'name': 'Gulab Jamun', 'category': self.dal.category_id, 'price': '79', 'description': 'Warm and sweet.',
                'tags': 'dessert', 'is_available': 'on'}
        response = self.client.post(reverse('staff:product_new'), {**data, 'price': '0'})
        self.assertContains(response, 'more than zero')
        self.client.post(reverse('staff:product_new'), data)
        self.assertTrue(Product.objects.filter(name='Gulab Jamun', price=79).exists())

    def test_delete_dish_keeps_order_history(self):
        self.client.post(reverse('staff:product_delete', args=[self.dal.id]))
        self.assertFalse(Product.objects.filter(id=self.dal.id).exists())
        self.assertEqual(self.order.orderitem_set.count(), 1)

    def test_indian_number_format(self):
        self.assertEqual([inr(v) for v in (0, 999, 1234, 123456, 1234567, '98765432.6')],
                         ['0', '999', '1,234', '1,23,456', '12,34,567', '9,87,65,433'])


@override_settings(CHROMA_PATH=tempfile.mkdtemp())
class SeedCommandTests(TestCase):
    def test_seed_is_veg_fictional_and_removable(self):
        call_command('seed_demo_data', customers=20, orders=150, days=30, verbosity=0)
        seeded = User.objects.filter(email__endswith='@seed.example.com')
        self.assertEqual(seeded.count(), 20)
        self.assertFalse(any(u.has_usable_password() for u in seeded))
        self.assertGreater(Orders.objects.filter(complete=True).count(), 100)
        self.assertFalse(Product.objects.filter(name__iregex=r'chicken|mutton|fish|egg |prawn|hot ?dog').exists())

        call_command('seed_demo_data', clear=True, verbosity=0)
        self.assertFalse(User.objects.filter(email__endswith='@seed.example.com').exists())
        self.assertFalse(Orders.objects.exists())
        self.assertFalse(Product.objects.exists())


def unsplash_photo(photo_id, alt, name='Priya Cook'):
    return {'id': photo_id, 'alt_description': alt, 'description': None,
            'urls': {'raw': f'https://images.unsplash.com/photo-{photo_id}?ixid=abc'},
            'links': {'download_location': f'https://api.unsplash.com/photos/{photo_id}/download'},
            'user': {'name': name, 'links': {'html': f'https://unsplash.com/@{photo_id}'}}}


@override_settings(CHROMA_PATH=tempfile.mkdtemp(), UNSPLASH_ACCESS_KEY='test-key')
class FetchDishPhotosTests(TestCase):
    def setUp(self):
        category = Category.objects.create(name='Desserts')
        self.kulfi = Product.objects.create(name='Kulfi', price=89, category=category)
        self.uploaded = Product.objects.create(name='Rasmalai', price=109, category=category, img='images/products/x.jpg')

    def fake_get(self, remaining='40'):
        calls = []

        def get(url, params=None, timeout=None):
            calls.append(url)
            response = mock.Mock(status_code=200, headers={'X-Ratelimit-Remaining': remaining})
            response.raise_for_status.return_value = None
            response.json.return_value = {'results': [unsplash_photo('aaa', 'a bowl of soup'),
                                                      unsplash_photo('bbb', 'kulfi ice cream on sticks', 'Ravi K')]}
            return response
        return get, calls

    def test_picks_matching_photo_hotlinks_and_credits_it(self):
        get, calls = self.fake_get()
        with mock.patch('requests.Session.get', side_effect=get):
            call_command('fetch_dish_photos', verbosity=0, stdout=io.StringIO())
        self.kulfi.refresh_from_db()
        self.assertTrue(self.kulfi.img_url.startswith('https://images.unsplash.com/photo-bbb?ixid=abc&w=800'))
        self.assertEqual(self.kulfi.img_credit, 'Ravi K')
        self.assertIn('utm_source=wishfood', self.kulfi.img_credit_url)
        self.assertIn('https://api.unsplash.com/photos/bbb/download', calls)  # download endpoint triggered
        self.assertEqual(self.kulfi.imgURL, self.kulfi.img_url)
        self.uploaded.refresh_from_db()
        self.assertEqual(self.uploaded.img_url, '')  # uploaded photos are never replaced

    def test_stops_before_the_rate_limit(self):
        get, calls = self.fake_get(remaining='1')
        Product.objects.create(name='Gulab Jamun', price=79, category=self.kulfi.category)
        out = io.StringIO()
        with mock.patch('requests.Session.get', side_effect=get):
            call_command('fetch_dish_photos', stdout=out)
        self.assertIn('Run again in an hour', out.getvalue())
        self.assertEqual(Product.objects.exclude(img_url='').count(), 1)

    @override_settings(UNSPLASH_ACCESS_KEY='')
    def test_needs_an_access_key(self):
        with self.assertRaisesMessage(CommandError, 'UNSPLASH_ACCESS_KEY'):
            call_command('fetch_dish_photos')

    def test_photo_is_credited_without_a_banner(self):
        self.kulfi.img_url, self.kulfi.img_credit = 'https://images.unsplash.com/photo-1', 'Ravi K'
        self.kulfi.img_credit_url = 'https://unsplash.com/@ravi?utm_source=wishfood&utm_medium=referral'
        self.kulfi.save()
        menu = self.client.get('/store/')
        self.assertContains(menu, 'title="Photo by Ravi K on Unsplash"')
        self.assertNotContains(menu, 'Photo: <a')
        credits = self.client.get('/store/photo-credits')
        self.assertContains(credits, 'Ravi K')
        self.assertContains(credits, 'https://unsplash.com/@ravi?utm_source=wishfood&amp;utm_medium=referral')

    def test_skips_non_veg_and_already_used_photos(self):
        Product.objects.create(name='Malai Kulfi', price=99, category=self.kulfi.category,
                               img_url='https://images.unsplash.com/photo-used?ixid=1')

        def get(url, params=None, timeout=None):
            response = mock.Mock(status_code=200, headers={'X-Ratelimit-Remaining': '40'})
            response.raise_for_status.return_value = None
            response.json.return_value = {'results': [unsplash_photo('used', 'kulfi on a plate'),
                                                      unsplash_photo('meat', 'kulfi next to chicken kebab'),
                                                      unsplash_photo('ok', 'a dessert')]}
            return response
        with mock.patch('requests.Session.get', side_effect=get):
            call_command('fetch_dish_photos', dish='Kulfi', verbosity=0, stdout=io.StringIO())
        self.kulfi.refresh_from_db()
        self.assertIn('photo-ok', self.kulfi.img_url)
