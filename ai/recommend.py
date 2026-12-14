"""'You may also like' suggestions: content similarity (embeddings) blended with co-purchase history."""
from collections import Counter

from django.db.models import DecimalField, F, Sum

from store.models.orders import OrderItem
from store.models.product import Product
from . import vectorstore

SIMILARITY_WEIGHT = 0.6
CO_PURCHASE_WEIGHT = 0.4


def _co_purchased(product_ids):
    """How often each other product appeared in completed orders alongside these products."""
    counts = Counter(
        OrderItem.objects
        .filter(order__complete=True, order__orderitem__product_id__in=product_ids)
        .exclude(product_id__in=product_ids)
        .exclude(product__isnull=True)
        .values_list('product_id', flat=True)
    )
    top = max(counts.values(), default=0)
    return {pid: n / top for pid, n in counts.items()} if top else {}


def popular(limit=4):
    # Ranked by revenue, not quantity: breads are ordered several at a time and would crowd out mains
    revenue = Sum(F('quantity') * F('product__price'), output_field=DecimalField())
    ids = list(OrderItem.objects.filter(order__complete=True, product__is_available=True)
               .values('product_id').annotate(revenue=revenue).order_by('-revenue')
               .values_list('product_id', flat=True)[:limit])
    products = Product.objects.select_related('category').in_bulk(ids)
    return [products[pid] for pid in ids if pid in products]  # keep best-sellers first


def for_products(product_ids, limit=4):
    product_ids = list(product_ids)
    if not product_ids:
        return popular(limit)

    scores = Counter()
    try:
        for pid, similarity in vectorstore.similar(product_ids, limit=limit * 2):
            scores[pid] += SIMILARITY_WEIGHT * similarity
    except Exception:
        pass  # vector store unavailable: fall back to co-purchase only
    for pid, strength in _co_purchased(product_ids).items():
        scores[pid] += CO_PURCHASE_WEIGHT * strength

    ranked = [pid for pid, _ in scores.most_common(limit)]
    products = Product.objects.filter(is_available=True).in_bulk(ranked)
    return [products[pid] for pid in ranked if pid in products]
