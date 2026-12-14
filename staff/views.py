"""Staff portal: dashboard, orders, kitchen board, menu, reservations, customers and messages."""
from datetime import timedelta
from decimal import Decimal

from django.contrib import messages
from django.contrib.auth.decorators import user_passes_test
from django.core.paginator import Paginator
from django.db.models import Count, DecimalField, ExpressionWrapper, F, Max, Q, Sum
from django.db.models.functions import TruncDate
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from Account.models import Customer
from Home.models import Contact, TableReserve
from store.models import Category, OrderItem, Orders, Product
from .forms import CategoryForm, ProductForm

PAGE_SIZE = 25
ACTIVE = ['paid', 'preparing', 'out_for_delivery']
LATE_AFTER_MINUTES = 25  # flag orders still in the kitchen after this long
NEXT_STATUS = {'paid': 'preparing', 'preparing': 'out_for_delivery', 'out_for_delivery': 'delivered'}
STAFF_STATUSES = [choice for choice in Orders.STATUS_CHOICES if choice[0] != Orders.STATUS_CART]

staff_required = user_passes_test(lambda u: u.is_active and u.is_staff, login_url='login')

LINE_TOTAL = ExpressionWrapper(F('quantity') * F('product__price'), output_field=DecimalField(max_digits=12, decimal_places=2))


def _placed_orders():
    return Orders.objects.filter(complete=True).select_related('customer')


def _revenue(orders):
    return orders.exclude(status='cancelled').aggregate(total=Sum('amount_paid'))['total'] or Decimal(0)


def _page(request, queryset):
    return Paginator(queryset, PAGE_SIZE).get_page(request.GET.get('page'))


def _back(request, fallback):
    target = request.POST.get('next', '')
    if url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()}):
        return redirect(target)
    return redirect(fallback)


def _nice_ceiling(value):
    """Round an axis maximum up to 1, 2, 2.5 or 5 times a power of ten."""
    if value <= 0:
        return 1
    magnitude = 10 ** (len(str(int(value))) - 1)
    for step in (1, 2, 2.5, 5, 10):
        if value <= step * magnitude:
            return int(step * magnitude)


def _revenue_chart(days=30):
    """Daily revenue for the last `days` days, with SVG geometry for a single-series column chart."""
    today = timezone.localdate()
    start = today - timedelta(days=days - 1)
    rows = (_placed_orders().exclude(status='cancelled').filter(paid_at__date__gte=start)
            .annotate(day=TruncDate('paid_at')).values('day').annotate(total=Sum('amount_paid'), orders=Count('id')))
    by_day = {r['day']: r for r in rows}

    width, height, left, bottom, top = 720, 220, 48, 24, 8
    plot_w, plot_h = width - left, height - bottom - top
    series = [(start + timedelta(days=i)) for i in range(days)]
    values = [by_day.get(d, {}).get('total') or Decimal(0) for d in series]
    ceiling = _nice_ceiling(max(values, default=0))
    slot = plot_w / days
    bar_w = min(24, slot * 0.55)  # thin bars; the rest of the slot stays air

    bars = []
    base = top + plot_h
    for i, (day, value) in enumerate(zip(series, values)):
        h = float(value) / ceiling * plot_h
        x, y = left + i * slot + (slot - bar_w) / 2, base - h
        r = min(4, h, bar_w / 2)  # 4px rounded data-end, square at the baseline
        path = (f'M{x:.1f},{base:.1f}V{y + r:.1f}Q{x:.1f},{y:.1f} {x + r:.1f},{y:.1f}H{x + bar_w - r:.1f}'
                f'Q{x + bar_w:.1f},{y:.1f} {x + bar_w:.1f},{y + r:.1f}V{base:.1f}Z') if h > 0 else ''
        bars.append({
            'x': round(left + i * slot, 1), 'slot': round(slot, 1), 'path': path, 'value': value, 'date': day,
            'cx': round(x + bar_w / 2, 1),
            'orders': by_day.get(day, {}).get('orders', 0),
            'label': str(day.day) if i % 5 == 0 or i == days - 1 else '',
        })
    ticks = []
    for k in range(5):
        value = ceiling * k / 4
        ticks.append({'label': f'{value / 1000:g}k' if value >= 1000 else f'{value:g}', 'y': round(top + plot_h - plot_h * k / 4, 1)})
    return {'bars': bars, 'ticks': ticks, 'width': width, 'height': height, 'left': left, 'base': base, 'top': top,
            'total': sum(values), 'best': max(bars, key=lambda b: b['value']) if bars else None}


@staff_required
def dashboard(request):
    now = timezone.localtime()
    today = now.date()
    placed = _placed_orders()
    last_30 = placed.filter(paid_at__date__gt=today - timedelta(days=30))
    prev_30 = placed.filter(paid_at__date__gt=today - timedelta(days=60), paid_at__date__lte=today - timedelta(days=30))
    revenue_30, revenue_prev = _revenue(last_30), _revenue(prev_30)
    orders_30 = last_30.exclude(status='cancelled').count()

    top_dishes = list(OrderItem.objects.filter(order__in=last_30.exclude(status='cancelled'), product__isnull=False)
                      .values('product__name').annotate(revenue=Sum(LINE_TOTAL), qty=Sum('quantity'))
                      .order_by('-revenue')[:8])
    best = top_dishes[0]['revenue'] if top_dishes else 1
    for dish in top_dishes:
        dish['pct'] = round(float(dish['revenue']) / float(best) * 100, 1)

    context = {
        'section': 'dashboard',
        'revenue_today': _revenue(placed.filter(paid_at__date=today)),
        'orders_today': placed.filter(paid_at__date=today).exclude(status='cancelled').count(),
        'active_orders': placed.filter(status__in=ACTIVE).count(),
        'needs_review': placed.filter(status=Orders.STATUS_REVIEW).count(),
        'revenue_30': revenue_30,
        'revenue_delta': round((revenue_30 - revenue_prev) / revenue_prev * 100, 1) if revenue_prev else None,
        'avg_order': (revenue_30 / orders_30) if orders_30 else 0,
        'orders_30': orders_30,
        'chart': _revenue_chart(),
        'top_dishes': top_dishes,
        'recent_orders': placed.order_by('-paid_at')[:8],
        'upcoming': TableReserve.objects.filter(date__gte=today).select_related('user').order_by('date', 'time')[:6],
        'new_customers': Customer.objects.filter(user__date_joined__date__gt=today - timedelta(days=30)).count(),
    }
    return render(request, 'staff/dashboard.html', context)


@staff_required
def orders(request):
    qs = (_placed_orders().annotate(items=Sum('orderitem__quantity'))
          .order_by(F('paid_at').desc(nulls_last=True), '-id'))
    q, status = request.GET.get('q', '').strip(), request.GET.get('status', '')
    date_from, date_to = request.GET.get('from', ''), request.GET.get('to', '')
    if q:
        lookup = Q(delivery_name__icontains=q) | Q(phone__icontains=q) | Q(customer__name__icontains=q) | Q(razorpay_payment_id__iexact=q)
        if q.lstrip('#').isdigit():
            lookup |= Q(id=int(q.lstrip('#')))
        qs = qs.filter(lookup)
    if status:
        qs = qs.filter(status=status)
    if date_from:
        qs = qs.filter(paid_at__date__gte=date_from)
    if date_to:
        qs = qs.filter(paid_at__date__lte=date_to)
    return render(request, 'staff/orders.html', {
        'section': 'orders', 'page': _page(request, qs), 'statuses': STAFF_STATUSES,
        'q': q, 'status': status, 'date_from': date_from, 'date_to': date_to,
        'matching_revenue': _revenue(qs),
    })


@staff_required
def order_detail(request, order_id):
    order = get_object_or_404(_placed_orders(), id=order_id)
    lines = order.orderitem_set.select_related('product')
    return render(request, 'staff/order_detail.html', {'section': 'orders', 'order': order, 'lines': lines,
                                                       'statuses': STAFF_STATUSES})


@staff_required
@require_POST
def order_status(request, order_id):
    order = get_object_or_404(_placed_orders(), id=order_id)
    status = request.POST.get('status')
    if request.POST.get('advance'):
        status = NEXT_STATUS.get(order.status)
    if status not in dict(STAFF_STATUSES):
        messages.warning(request, 'That status change is not allowed.')
    elif status != order.status:
        order.status = status
        order.save(update_fields=['status'])
        messages.success(request, f'Order #{order.id} is now {order.get_status_display().lower()}.')
    return _back(request, 'staff:orders')


@staff_required
def board(request):
    active = list(_placed_orders().filter(status__in=ACTIVE).prefetch_related('orderitem_set__product').order_by('paid_at'))
    now = timezone.now()
    for order in active:
        order.minutes = int((now - order.paid_at).total_seconds() // 60) if order.paid_at else 0
        order.late = order.status != 'out_for_delivery' and order.minutes >= LATE_AFTER_MINUTES
    columns = [{'status': s, 'label': dict(Orders.STATUS_CHOICES)[s], 'action': label,
                'orders': [o for o in active if o.status == s]}
               for s, label in [('paid', 'Start preparing'), ('preparing', 'Send out'), ('out_for_delivery', 'Mark delivered')]]
    return render(request, 'staff/board.html', {'section': 'board', 'columns': columns})


@staff_required
def menu(request):
    products = Product.objects.select_related('category').annotate(
        sold=Sum('orderitem__quantity', filter=Q(orderitem__order__complete=True))).order_by('category__name', 'name')
    q, category, availability = request.GET.get('q', '').strip(), request.GET.get('category', ''), request.GET.get('availability', '')
    if q:
        products = products.filter(Q(name__icontains=q) | Q(tags__icontains=q))
    if category:
        products = products.filter(category_id=category)
    if availability in ('available', 'sold_out'):
        products = products.filter(is_available=availability == 'available')

    category_form = CategoryForm(request.POST or None)
    if request.method == 'POST' and category_form.is_valid():
        category_form.save()
        messages.success(request, f'Category "{category_form.instance.name}" added.')
        return redirect('staff:menu')
    return render(request, 'staff/menu.html', {
        'section': 'menu', 'page': _page(request, products), 'categories': Category.objects.order_by('name'),
        'q': q, 'category': category, 'availability': availability, 'category_form': category_form,
        'sold_out_count': Product.objects.filter(is_available=False).count(),
    })


@staff_required
def product_edit(request, product_id=None):
    product = get_object_or_404(Product, id=product_id) if product_id else None
    form = ProductForm(request.POST or None, request.FILES or None, instance=product)
    if request.method == 'POST' and form.is_valid():
        saved = form.save()  # the ai app's post_save signal re-indexes the dish for search
        messages.success(request, f'"{saved.name}" {"updated" if product else "added to the menu"}.')
        return redirect('staff:menu')
    return render(request, 'staff/product_form.html', {'section': 'menu', 'form': form, 'product': product})


@staff_required
@require_POST
def product_toggle(request, product_id):
    product = get_object_or_404(Product, id=product_id)
    product.is_available = not product.is_available
    product.save(update_fields=['is_available'])
    messages.success(request, f'"{product.name}" is {"back on the menu" if product.is_available else "marked sold out"}.')
    return _back(request, 'staff:menu')


@staff_required
@require_POST
def product_delete(request, product_id):
    product = get_object_or_404(Product, id=product_id)
    name = product.name
    product.delete()  # past orders keep their lines, shown as a removed item
    messages.success(request, f'"{name}" deleted from the menu.')
    return redirect('staff:menu')


@staff_required
def reservations(request):
    today = timezone.localdate()
    when = request.GET.get('when', 'upcoming')
    qs = TableReserve.objects.select_related('user')
    if when == 'past':
        qs = qs.filter(date__lt=today).order_by('-date', '-time')
    else:
        qs = qs.filter(date__gte=today).order_by('date', 'time')
    day = request.GET.get('date', '')
    if day:
        qs = qs.filter(date=day)
    today_rows = TableReserve.objects.filter(date=today)
    return render(request, 'staff/reservations.html', {
        'section': 'reservations', 'page': _page(request, qs), 'when': when, 'day': day,
        'today_count': today_rows.count(), 'today_guests': today_rows.aggregate(g=Sum('member'))['g'] or 0,
    })


@staff_required
def customers(request):
    qs = (Customer.objects.select_related('user')
          .annotate(order_count=Count('orders', filter=Q(orders__complete=True) & ~Q(orders__status='cancelled')),
                    spent=Sum('orders__amount_paid', filter=Q(orders__complete=True) & ~Q(orders__status='cancelled')),
                    last_order=Max('orders__paid_at'))
          .order_by(F('spent').desc(nulls_last=True)))
    q = request.GET.get('q', '').strip()
    if q:
        qs = qs.filter(Q(name__icontains=q) | Q(email__icontains=q) | Q(user__username__icontains=q))
    return render(request, 'staff/customers.html', {'section': 'customers', 'page': _page(request, qs), 'q': q})


@staff_required
def inbox(request):
    return render(request, 'staff/messages.html', {'section': 'messages', 'page': _page(request, Contact.objects.order_by('-date', '-id'))})
