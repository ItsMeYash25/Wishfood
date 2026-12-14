from django.urls import path
from .views import store, cart, checkout, updateItem, processOrder, razorpay_webhook, orders, photo_credits

urlpatterns = [
    path('', store, name="store"),
    path('cart', cart, name="cart"),
    path('checkout', checkout, name="checkout"),
    path('update_item', updateItem, name="updateitem"),
    path('process_order', processOrder, name="process_order"),
    path('orders', orders, name="orders"),
    path('photo-credits', photo_credits, name="photo_credits"),
    path('razorpay/webhook', razorpay_webhook, name="razorpay_webhook"),
]
