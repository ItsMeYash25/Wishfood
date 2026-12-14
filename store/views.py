import json
import logging
from decimal import Decimal

import razorpay
from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.core.mail import EmailMultiAlternatives
from django.db import transaction
from django.http import HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.template.loader import render_to_string
from django.utils import timezone
from django.utils.html import strip_tags
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from ai import recommend, vectorstore
from .forms import DeliveryForm
from .models.category import Category
from .models.orders import OrderItem, Orders
from .models.product import Product

logger = logging.getLogger(__name__)


def _open_order(request):
    order, created = Orders.objects.get_or_create(customer=request.user.customer, complete=False)
    return order


def _razorpay_client():
    return razorpay.Client(auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET))


def _to_paise(amount):
    return int((Decimal(amount) * 100).quantize(Decimal('1')))


def _cart_quantities(request):
    customer = getattr(request.user, 'customer', None) if request.user.is_authenticated else None
    if customer is None:
        return {}
    return dict(OrderItem.objects.filter(order__customer=customer, order__complete=False)
                .values_list('product_id', 'quantity'))


#Store method: the menu is public; adding to the cart asks guests to log in
def store(request):
    categoryid = request.GET.get("categories")
    query = request.GET.get("q", "").strip()
    products = Product.get_categories_by_id(categoryid).select_related('category')

    if query:
        # AI search: rank by meaning + keywords, keeping the category filter if one is selected
        try:
            ranked_ids = [pid for pid, score in vectorstore.search(query, limit=20, category_id=categoryid)]
            by_id = products.in_bulk(ranked_ids)
            products = [by_id[pid] for pid in ranked_ids if pid in by_id]
        except Exception:
            logger.exception('Vector search failed, falling back to name search')
            products = products.filter(name__icontains=query)

    quantities = _cart_quantities(request)
    products = list(products)
    for product in products:
        product.in_cart = quantities.get(product.id, 0)

    data = {
        'category': Category.get_all_categories(),
        'products': products,
        'query': query,
        'selected_category': categoryid,
    }
    return render(request, 'Store.html', data)


#Cart method
@login_required(login_url='login')
def cart(request):
    order = _open_order(request)
    items = order.orderitem_set.select_related('product')
    recommended = recommend.for_products(items.values_list('product_id', flat=True))
    for product in recommended:
        product.in_cart = 0
    context = {'item': items, 'order': order, 'recommended': recommended}
    return render(request, 'cart.html', context)


#Checkout method: collect the delivery address, then create a Razorpay order for the server-side cart total
@login_required(login_url='login')
def checkout(request):
    order = _open_order(request)
    items = order.orderitem_set.select_related('product')
    if not items.exists():
        return redirect('cart')

    context = {'item': items, 'order': order}
    if request.method != 'POST':
        if not order.has_address:
            _prefill_last_address(order)
        context['form'] = DeliveryForm(instance=order)
        return render(request, 'checkout.html', context)

    form = DeliveryForm(request.POST, instance=order)
    if not form.is_valid():
        context['form'] = form
        return render(request, 'checkout.html', context)
    order = form.save()

    context['pay_step'] = True
    if not (settings.RAZORPAY_KEY_ID and settings.RAZORPAY_KEY_SECRET):
        context['payment_error'] = 'Online payment is not configured yet. Add Razorpay keys to .env.'
        return render(request, 'checkout.html', context)

    amount = _to_paise(order.get_cart_total)
    try:
        rzp_order = _razorpay_client().order.create({
            'amount': amount,
            'currency': settings.CURRENCY,
            'receipt': f'wishfood-{order.id}',
            'notes': {'order_id': str(order.id), 'username': request.user.username},
        })
    except Exception:
        logger.exception('Could not create Razorpay order for order %s', order.id)
        context['payment_error'] = 'Payment service is unavailable right now. Please try again shortly.'
        return render(request, 'checkout.html', context)

    order.razorpay_order_id = rzp_order['id']
    order.save(update_fields=['razorpay_order_id'])
    context.update({'razorpay_key': settings.RAZORPAY_KEY_ID, 'razorpay_order_id': rzp_order['id'],
                    'amount_paise': amount, 'currency': settings.CURRENCY})
    return render(request, 'checkout.html', context)


def _prefill_last_address(order):
    last = (Orders.objects.filter(customer=order.customer, complete=True).exclude(address='')
            .order_by('-paid_at').first())
    if last:
        for field in DeliveryForm.Meta.fields:
            setattr(order, field, getattr(last, field))


#UpdateItems method
@login_required(login_url='login')
@require_POST
def updateItem(request):
    try:
        data = json.loads(request.body)
        product = Product.objects.get(id=data['productId'])
        action = data['action']
    except (ValueError, KeyError, Product.DoesNotExist):
        return JsonResponse({'error': 'Invalid product'}, status=400)
    if action == 'add' and not product.is_available:
        return JsonResponse({'error': f'{product.name} is sold out right now'}, status=409)

    order = _open_order(request)
    orderItem, created = OrderItem.objects.get_or_create(order=order, product=product)

    if action == 'add':
        orderItem.quantity = (orderItem.quantity + 1)
    elif action == 'remove':
        orderItem.quantity = (orderItem.quantity - 1)

    orderItem.save()

    if orderItem.quantity <= 0:
        orderItem.delete()
    return JsonResponse({
        'cartItem': order.get_cart_items,
        'cartTotal': f'{order.get_cart_total:.2f}',
        'quantity': max(orderItem.quantity, 0),
        'lineTotal': f'{orderItem.get_total:.2f}' if orderItem.quantity > 0 else '0.00',
        'productName': product.name,
    })


def _complete_payment(razorpay_order_id, payment_id, paid_paise, customer=None):
    """Mark the order paid. Shared by the checkout handler and the webhook, so it must be idempotent.

    Returns (order or None, newly_completed).
    """
    with transaction.atomic():
        orders = Orders.objects.select_for_update().filter(razorpay_order_id=razorpay_order_id)
        if customer is not None:
            orders = orders.filter(customer=customer)
        order = orders.first()
        if order is None or order.complete:
            return order, False

        order.complete = True
        order.transaction_id = payment_id
        order.razorpay_payment_id = payment_id
        order.amount_paid = Decimal(paid_paise) / 100
        order.paid_at = timezone.now()
        # The cart could have changed in another tab after the Razorpay order was created.
        # Keep the order (money was taken) but flag it so staff can adjust or refund.
        if paid_paise == _to_paise(order.get_cart_total):
            order.status = Orders.STATUS_PAID
        else:
            order.status = Orders.STATUS_REVIEW
            logger.error('Order %s: paid %s paise but cart is %s', order.id, paid_paise, order.get_cart_total)
        order.save()

    try:
        send_receipt(order)
    except Exception:
        logger.exception('Could not email receipt for order %s', order.id)
    return order, True


#Verify the Razorpay payment signature before marking the order paid
@login_required(login_url='login')
@require_POST
def processOrder(request):
    try:
        data = json.loads(request.body)
        payment = {
            'razorpay_order_id': data['razorpay_order_id'],
            'razorpay_payment_id': data['razorpay_payment_id'],
            'razorpay_signature': data['razorpay_signature'],
        }
    except (ValueError, KeyError):
        return JsonResponse({'ok': False, 'error': 'Missing payment details'}, status=400)

    client = _razorpay_client()
    try:
        client.utility.verify_payment_signature(payment)
    except razorpay.errors.SignatureVerificationError:
        logger.warning('Invalid Razorpay signature for %s', payment['razorpay_order_id'])
        return JsonResponse({'ok': False, 'error': 'Payment verification failed'}, status=400)

    paid_paise = client.order.fetch(payment['razorpay_order_id'])['amount_paid']
    order, _ = _complete_payment(payment['razorpay_order_id'], payment['razorpay_payment_id'], paid_paise,
                                 customer=request.user.customer)
    if order is None:
        return JsonResponse({'ok': False, 'error': 'Order not found'}, status=404)
    if order.status == Orders.STATUS_REVIEW:
        return JsonResponse({'ok': False, 'error': 'Your cart changed during payment. We have your payment and will '
                             'contact you to sort it out. Payment id: ' + order.razorpay_payment_id}, status=409)
    return JsonResponse({'ok': True, 'redirect': reverse('orders')})


#Razorpay webhook: completes orders even if the customer closed the tab before the checkout handler ran
@csrf_exempt
@require_POST
def razorpay_webhook(request):
    if not settings.RAZORPAY_WEBHOOK_SECRET:
        return HttpResponse(status=503)
    try:
        _razorpay_client().utility.verify_webhook_signature(
            request.body.decode(), request.headers.get('X-Razorpay-Signature', ''), settings.RAZORPAY_WEBHOOK_SECRET)
    except razorpay.errors.SignatureVerificationError:
        logger.warning('Rejected Razorpay webhook with invalid signature')
        return HttpResponse(status=400)

    event = json.loads(request.body)
    if event.get('event') == 'order.paid':
        rzp_order = event['payload']['order']['entity']
        payment = event['payload']['payment']['entity']
        order, newly_completed = _complete_payment(rzp_order['id'], payment['id'], rzp_order['amount_paid'])
        if order is None:
            logger.error('Webhook for unknown Razorpay order %s (payment %s)', rzp_order['id'], payment['id'])
        elif newly_completed:
            logger.info('Order %s completed by webhook', order.id)
    # Always 200 for a verified event, otherwise Razorpay keeps retrying
    return HttpResponse(status=200)


#Photo credits: Unsplash photographers whose photos are used on the menu (required by the Unsplash API terms)
def photo_credits(request):
    dishes = Product.objects.filter(img='', is_available=True).exclude(img_url='').order_by('img_credit', 'name')
    return render(request, 'photo_credits.html', {'dishes': dishes})


#Order history
@login_required(login_url='login')
def orders(request):
    past_orders = (Orders.objects.filter(customer=request.user.customer, complete=True)
                   .prefetch_related('orderitem_set__product').order_by('-paid_at', '-id'))
    return render(request, 'orders.html', {'orders': past_orders})


#email invoice
def send_receipt(order):
    customeremail = order.customer.email
    context = {'item': order.orderitem_set.select_related('product'), 'order': order, 'name': order.customer.name,
               'email': customeremail, 'datetime': timezone.localtime(order.paid_at)}
    template = render_to_string('extras/email.html', context)
    content = strip_tags(template)
    email = EmailMultiAlternatives(
        'Your Wishfood Order Receipt',
        content,
        settings.DEFAULT_FROM_EMAIL,
        [customeremail],
    )
    email.attach_alternative(template, "text/html")
    email.send()
