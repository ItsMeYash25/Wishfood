from django.db import models
from Account.models import Customer
from .product import Product

class Orders(models.Model):
    STATUS_CART = 'cart'
    STATUS_PAID = 'paid'
    STATUS_REVIEW = 'needs_review'
    STATUS_CHOICES = [
        (STATUS_CART, 'In cart'),
        (STATUS_PAID, 'Paid'),
        ('preparing', 'Preparing'),
        ('out_for_delivery', 'Out for delivery'),
        ('delivered', 'Delivered'),
        ('cancelled', 'Cancelled'),
        (STATUS_REVIEW, 'Payment needs review'),
    ]

    customer = models.ForeignKey(Customer, on_delete=models.SET_NULL, null=True, blank=True)
    date_order = models.DateTimeField(auto_now_add=True)
    complete = models.BooleanField(default=False)
    transaction_id = models.CharField(max_length=100, null=True)
    razorpay_order_id = models.CharField(max_length=100, null=True, blank=True)
    razorpay_payment_id = models.CharField(max_length=100, null=True, blank=True)
    amount_paid = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_CART)

    # Delivery details, captured at checkout
    delivery_name = models.CharField(max_length=100, blank=True)
    phone = models.CharField(max_length=15, blank=True)
    address = models.TextField(blank=True)
    city = models.CharField(max_length=60, blank=True)
    pincode = models.CharField(max_length=6, blank=True)

    def __str__(self):
        return str(self.id)
    
    PROGRESS = ['paid', 'preparing', 'out_for_delivery', 'delivered']

    @property
    def progress_step(self):
        # 1-4 for the delivery tracker, None for cancelled / under review
        return self.PROGRESS.index(self.status) + 1 if self.status in self.PROGRESS else None

    @property
    def area(self):
        # Addresses end with the locality, e.g. "Flat 302, Sai Residency, FC Road, Shivajinagar"
        return self.address.rsplit(', ', 1)[-1] if self.address else ''

    @property
    def has_address(self):
        return bool(self.delivery_name and self.phone and self.address and self.city and self.pincode)

    def return_tid(self):
        return self.transaction_id

    @property
    def get_cart_total(self):
        orderitems = self.orderitem_set.all()
        total = sum([item.get_total for item in orderitems])
        return total
    
    @property
    def get_cart_items(self):
        orderitems = self.orderitem_set.all()
        total = sum([item.quantity for item in orderitems])
        return total




class OrderItem(models.Model):
    product = models.ForeignKey(Product, on_delete=models.SET_NULL, null=True)
    order = models.ForeignKey(Orders, on_delete=models.SET_NULL, null=True)
    quantity = models.IntegerField(default=0, null=True, blank=True)
    date_added = models.DateTimeField(auto_now_add=True)

    @property
    def get_total(self):
        if self.product is None:
            return 0
        total = self.product.price * self.quantity
        return total

