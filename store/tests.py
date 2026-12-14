import hashlib
import hmac
import json
import tempfile
from unittest import mock

from django.contrib.auth.models import User
from django.core import mail
from django.test import TestCase, override_settings

from .models import Category, OrderItem, Orders, Product

KEY_ID, KEY_SECRET, WEBHOOK_SECRET = 'rzp_test_dummy', 'test_secret', 'hook_secret'
ADDRESS = {'delivery_name': 'Asha Rao', 'phone': '+91 98765 43210', 'address': '12 MG Road',
           'city': 'Pune', 'pincode': '411001'}


def sign(order_id, payment_id):
    return hmac.new(KEY_SECRET.encode(), f'{order_id}|{payment_id}'.encode(), hashlib.sha256).hexdigest()


@override_settings(RAZORPAY_KEY_ID=KEY_ID, RAZORPAY_KEY_SECRET=KEY_SECRET, RAZORPAY_WEBHOOK_SECRET=WEBHOOK_SECRET,
                   EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
                   CHROMA_PATH=tempfile.mkdtemp())
class PaymentTestCase(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('asha', 'asha@example.com', 'pw')
        self.client.force_login(self.user)
        category = Category.objects.create(name='Fast-Food')
        pizza = Product.objects.create(name='Pizza', price=299, category=category)
        self.order = Orders.objects.create(customer=self.user.customer, complete=False, razorpay_order_id='order_ABC')
        OrderItem.objects.create(order=self.order, product=pizza, quantity=2)  # ₹598 = 59800 paise


class RazorpayPaymentTests(PaymentTestCase):
    def pay(self, order_id='order_ABC', payment_id='pay_XYZ', signature=None, amount_paid=59800):
        body = {'razorpay_order_id': order_id, 'razorpay_payment_id': payment_id,
                'razorpay_signature': signature or sign(order_id, payment_id)}
        with mock.patch('razorpay.resources.order.Order.fetch', return_value={'amount_paid': amount_paid}):
            return self.client.post('/store/process_order', json.dumps(body), content_type='application/json')

    def test_valid_payment_completes_order_and_emails_receipt(self):
        response = self.pay()
        self.assertEqual(response.json(), {'ok': True, 'redirect': '/store/orders'})
        self.order.refresh_from_db()
        self.assertTrue(self.order.complete)
        self.assertEqual(self.order.status, Orders.STATUS_PAID)
        self.assertEqual(self.order.razorpay_payment_id, 'pay_XYZ')
        self.assertEqual(self.order.amount_paid, 598)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('₹598.00', mail.outbox[0].alternatives[0][0])

    def test_forged_signature_rejected(self):
        response = self.pay(signature='0' * 64)
        self.assertEqual(response.status_code, 400)
        self.order.refresh_from_db()
        self.assertFalse(self.order.complete)
        self.assertEqual(len(mail.outbox), 0)

    def test_old_paypal_style_request_rejected(self):
        response = self.client.post('/store/process_order', json.dumps({'total': '598'}), content_type='application/json')
        self.assertEqual(response.status_code, 400)
        self.order.refresh_from_db()
        self.assertFalse(self.order.complete)

    def test_payment_for_someone_elses_order_rejected(self):
        self.assertEqual(self.pay(order_id='order_OTHER').status_code, 404)

    def test_cart_changed_during_payment_is_flagged_for_review(self):
        self.assertEqual(self.pay(amount_paid=29900).status_code, 409)
        self.order.refresh_from_db()
        self.assertTrue(self.order.complete)  # money was taken, so the order is kept
        self.assertEqual(self.order.status, Orders.STATUS_REVIEW)

    def test_double_submit_is_idempotent(self):
        self.pay()
        self.assertEqual(self.pay().status_code, 200)
        self.assertEqual(len(mail.outbox), 1)


class CheckoutTests(PaymentTestCase):
    def test_get_shows_address_form(self):
        response = self.client.get('/store/checkout')
        self.assertContains(response, 'Delivery details')
        self.assertNotContains(response, 'checkout.razorpay.com')

    def test_invalid_address_rejected(self):
        response = self.client.post('/store/checkout', {**ADDRESS, 'phone': '12345', 'pincode': '0001'})
        self.assertContains(response, 'valid 10-digit')
        self.assertContains(response, 'valid 6-digit')

    def test_address_saved_and_razorpay_order_created_for_server_total(self):
        with mock.patch('razorpay.resources.order.Order.create', return_value={'id': 'order_NEW'}) as create:
            response = self.client.post('/store/checkout', ADDRESS)
        self.assertEqual(create.call_args.args[0]['amount'], 59800)
        self.assertEqual(create.call_args.args[0]['currency'], 'INR')
        self.assertContains(response, 'order_NEW')
        self.order.refresh_from_db()
        self.assertEqual(self.order.razorpay_order_id, 'order_NEW')
        self.assertEqual(self.order.phone, '9876543210')

    def test_previous_address_prefilled(self):
        Orders.objects.create(customer=self.user.customer, complete=True, **{**ADDRESS, 'phone': '9876543210'})
        self.assertContains(self.client.get('/store/checkout'), '12 MG Road')

    @override_settings(RAZORPAY_KEY_SECRET='')
    def test_checkout_without_keys_shows_message(self):
        self.assertContains(self.client.post('/store/checkout', ADDRESS), 'not configured')


class WebhookTests(PaymentTestCase):
    def send(self, body, secret=WEBHOOK_SECRET):
        raw = json.dumps(body)
        signature = hmac.new(secret.encode(), raw.encode(), hashlib.sha256).hexdigest()
        self.client.logout()  # Razorpay calls without a session or CSRF token
        return self.client.post('/store/razorpay/webhook', raw, content_type='application/json',
                                HTTP_X_RAZORPAY_SIGNATURE=signature)

    def order_paid(self, amount_paid=59800):
        return {'event': 'order.paid', 'payload': {
            'order': {'entity': {'id': 'order_ABC', 'amount_paid': amount_paid}},
            'payment': {'entity': {'id': 'pay_HOOK'}}}}

    def test_order_paid_completes_order(self):
        self.assertEqual(self.send(self.order_paid()).status_code, 200)
        self.order.refresh_from_db()
        self.assertTrue(self.order.complete)
        self.assertEqual(self.order.razorpay_payment_id, 'pay_HOOK')
        self.assertEqual(len(mail.outbox), 1)

    def test_bad_signature_rejected(self):
        self.assertEqual(self.send(self.order_paid(), secret='wrong').status_code, 400)
        self.order.refresh_from_db()
        self.assertFalse(self.order.complete)

    def test_webhook_after_checkout_handler_does_nothing(self):
        self.send(self.order_paid())
        self.send(self.order_paid())
        self.assertEqual(len(mail.outbox), 1)

    def test_unknown_order_and_other_events_acknowledged(self):
        body = self.order_paid()
        body['payload']['order']['entity']['id'] = 'order_UNKNOWN'
        self.assertEqual(self.send(body).status_code, 200)
        self.assertEqual(self.send({'event': 'payment.failed', 'payload': {}}).status_code, 200)


class OrderHistoryTests(PaymentTestCase):
    def test_shows_only_own_completed_orders(self):
        self.order.complete, self.order.status, self.order.amount_paid = True, 'out_for_delivery', 598
        self.order.save()
        other = User.objects.create_user('ravi', 'ravi@example.com', 'pw')
        Orders.objects.create(customer=other.customer, complete=True, address='SECRET ADDRESS')

        response = self.client.get('/store/orders')
        self.assertContains(response, f'Order #{self.order.id}')
        self.assertContains(response, 'Out for delivery')
        self.assertNotContains(response, 'SECRET ADDRESS')


class CartTests(PaymentTestCase):
    def test_update_item_rejects_unknown_product(self):
        response = self.client.post('/store/update_item', json.dumps({'productId': 999, 'action': 'add'}),
                                    content_type='application/json')
        self.assertEqual(response.status_code, 400)

    def test_update_item_returns_totals_for_in_place_update(self):
        pizza = Product.objects.get(name='Pizza')
        data = self.client.post('/store/update_item', json.dumps({'productId': pizza.id, 'action': 'add'}),
                                content_type='application/json').json()
        self.assertEqual(data, {'cartItem': 3, 'cartTotal': '897.00', 'quantity': 3, 'lineTotal': '897.00',
                                'productName': 'Pizza'})
        for _ in range(3):
            data = self.client.post('/store/update_item', json.dumps({'productId': pizza.id, 'action': 'remove'}),
                                    content_type='application/json').json()
        self.assertEqual((data['quantity'], data['cartItem'], data['lineTotal']), (0, 0, '0.00'))


class PublicPagesTests(PaymentTestCase):
    def test_menu_is_public_and_shows_cart_quantity_when_logged_in(self):
        response = self.client.get('/store/')
        self.assertContains(response, 'data-qty="2"')
        self.client.logout()
        response = self.client.get('/store/')
        self.assertContains(response, 'Pizza')
        self.assertContains(response, 'data-qty="0"')

    def test_home_page_renders_featured_and_reservation(self):
        response = self.client.get('/')
        self.assertContains(response, 'Popular right now')
        self.assertContains(response, 'Pizza')
        self.assertContains(response, 'Reserve a table')
