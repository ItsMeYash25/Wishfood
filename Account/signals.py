from django.contrib.auth.models import User
from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import Customer


# Every user (including superusers made with createsuperuser) needs a Customer for the cart
@receiver(post_save, sender=User)
def ensure_customer(sender, instance, created, raw=False, **kwargs):
    if created and not raw:
        Customer.objects.get_or_create(user=instance, defaults={'name': instance.username, 'email': instance.email})
