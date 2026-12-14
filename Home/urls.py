from django.urls import path
from .views import index, contact, legal

urlpatterns = [
    path('', index, name="index"),
    path('contact-us', contact, name="contact"),
    path('privacy', legal, {'page': 'privacy'}, name="privacy"),
    path('terms', legal, {'page': 'terms'}, name="terms"),
    path('refunds', legal, {'page': 'refunds'}, name="refunds"),
    path('delivery', legal, {'page': 'delivery'}, name="delivery"),
]
