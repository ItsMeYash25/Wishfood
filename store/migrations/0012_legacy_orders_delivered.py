from django.db import migrations
from django.db.models import F


def mark_legacy_orders_delivered(apps, schema_editor):
    # Orders completed before Razorpay (no payment time) were fulfilled long ago, not waiting in the kitchen
    Orders = apps.get_model('store', 'Orders')
    Orders.objects.filter(complete=True, paid_at__isnull=True).update(status='delivered', paid_at=F('date_order'))


class Migration(migrations.Migration):

    dependencies = [
        ('store', '0011_product_is_available'),
    ]

    operations = [
        migrations.RunPython(mark_legacy_orders_delivered, migrations.RunPython.noop),
    ]
