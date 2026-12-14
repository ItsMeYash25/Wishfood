from django.conf import settings

from .models.orders import Orders


def cart(request):
    """Cart item count for the navbar badge on every page."""
    customer = getattr(request.user, 'customer', None) if request.user.is_authenticated else None
    if customer is None:
        return {'cartItem': 0}
    order = Orders.objects.filter(customer=customer, complete=False).first()
    return {'cartItem': order.get_cart_items if order else 0}


def site(request):
    """Site-wide flags for templates."""
    return {'demo_mode': settings.DEMO_MODE, 'google_site_verification': settings.GOOGLE_SITE_VERIFICATION,
            'ai_provider': settings.LLM_PROVIDER_NAME if settings.LLM_API_KEY else ''}
