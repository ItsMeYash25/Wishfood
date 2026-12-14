from django.core.management.base import BaseCommand

from ai import vectorstore


class Command(BaseCommand):
    help = 'Rebuild the ChromaDB product index from the database'

    def handle(self, *args, **options):
        count = vectorstore.reindex_all()
        self.stdout.write(self.style.SUCCESS(f'Indexed {count} products into {vectorstore.COLLECTION}'))
