import logging

from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from store.models.product import Product
from . import vectorstore

logger = logging.getLogger(__name__)


# Indexing failures are logged rather than raised so a vector store problem never blocks
# saving a product in the admin; `manage.py reindex_products` repairs the index.
@receiver(post_save, sender=Product)
def index_product(sender, instance, **kwargs):
    try:
        vectorstore.index_products([instance])
    except Exception:
        logger.exception('Could not index product %s', instance.pk)


@receiver(post_delete, sender=Product)
def unindex_product(sender, instance, **kwargs):
    try:
        vectorstore.remove_product(instance.pk)
    except Exception:
        logger.exception('Could not remove product %s from index', instance.pk)
