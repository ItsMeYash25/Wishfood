#!/usr/bin/env bash
# Build step for Render (and any host that runs a build command). Safe to run on every deploy.
set -o errexit

pip install -r requirements.txt
python manage.py collectstatic --noinput
python manage.py migrate --noinput

# First deploy: load the starter menu when the database has no dishes yet
if python manage.py shell -c "import sys; from store.models import Product; sys.exit(0 if Product.objects.exists() else 1)"; then
    echo "Menu already present"
else
    python manage.py loaddata menu
fi

# Build the AI search index (ChromaDB) for this deploy
python manage.py reindex_products

# Staff account from DJANGO_SUPERUSER_USERNAME / DJANGO_SUPERUSER_EMAIL (signs in with an email code)
if [ -n "$DJANGO_SUPERUSER_EMAIL" ]; then
    python manage.py createsuperuser --noinput || echo "Staff account already exists"
fi
