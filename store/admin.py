from django.contrib import admin
from .models.product import Product
from .models.category import Category
from .models.orders import Orders, OrderItem
# Register your models here.

class AdminProduct(admin.ModelAdmin):
    list_display = ['name', 'price', 'category']
    list_filter = ['category']
    search_fields = ['name', 'description', 'tags']


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    readonly_fields = ['product', 'quantity', 'date_added']
    can_delete = False


@admin.register(Orders)
class AdminOrders(admin.ModelAdmin):
    list_display = ['id', 'customer', 'status', 'amount_paid', 'paid_at', 'city']
    list_editable = ['status']
    list_filter = ['status', 'complete', 'paid_at']
    search_fields = ['id', 'customer__name', 'razorpay_order_id', 'razorpay_payment_id', 'phone']
    readonly_fields = ['date_order', 'transaction_id', 'razorpay_order_id', 'razorpay_payment_id', 'amount_paid', 'paid_at']
    inlines = [OrderItemInline]

    def get_queryset(self, request):
        # Open carts aren't orders yet; hide them unless filtered for explicitly
        qs = super().get_queryset(request).select_related('customer')
        return qs if 'complete__exact' in request.GET else qs.filter(complete=True)


admin.site.register(Product, AdminProduct)
admin.site.register(Category)
