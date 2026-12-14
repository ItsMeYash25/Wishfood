"""Find a photo for each dish on Unsplash (default) or Wikimedia Commons (--source commons, no key needed).

Unsplash: follows the API guidelines; photos are hotlinked, credited to the photographer with a utm-tagged
link, and the download endpoint is triggered for each photo used.
Commons: only freely licensed photos (public domain, CC0, CC BY, CC BY-SA) are used; the author and license
are stored and shown on the photo credits page, as those licenses require.

    python manage.py fetch_dish_photos                          # dishes with no photo yet
    python manage.py fetch_dish_photos --dish "Chaas" --query "buttermilk drink"
    python manage.py fetch_dish_photos --dish "Kulfi" --photo <unsplash photo id>
    python manage.py fetch_dish_photos --dry-run                # show what would be picked
    python manage.py fetch_dish_photos --source commons --dish "Misal Pav" --photo "File:Misal Paav.jpg"

Demo-tier keys allow 50 requests an hour (two per dish). The command stops before running out and can
simply be run again later: dishes that already have a photo are skipped.
"""
import html
import re
import time

import requests
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from store.models import Product

API = 'https://api.unsplash.com'
REQUESTS_PER_DISH = 2  # search + download trigger
IMAGE_PARAMS = 'w=800&h=600&fit=crop&crop=entropy&q=75&fm=jpg'

# Wishfood is a pure-veg kitchen: never pick a photo described with these
NON_VEG = re.compile(r'\b(chicken|meat|beef|pork|bacon|ham|mutton|lamb|fish|prawns?|shrimps?|egg|eggs|sausages?|'
                     r'pepperoni|salami|steak|turkey|seafood|shellfish|crab)\b', re.IGNORECASE)

COMMONS_API = 'https://commons.wikimedia.org/w/api.php'
FREE_LICENSE = re.compile(r'^(CC0|Public domain|PD\b|CC BY(-SA)? \d)', re.IGNORECASE)

# Commons file names are mostly descriptive, so plain dish names usually work
COMMONS_QUERIES = {'Misal Pav': 'misal', 'Rasmalai': 'ras malai', 'Chaas': 'chaas buttermilk', 'Pongal': 'ven pongal',
                   'Filter Coffee': 'filter coffee south indian', 'Gajar Halwa': 'gajar halwa', 'Mix Veg': 'mix veg curry'}

# Dish names that search better under another name
QUERY_OVERRIDES = {
    'Chaas': 'buttermilk chaas', 'Pongal': 'ven pongal', 'Lachha Paratha': 'paratha', 'Mix Veg': 'mixed vegetable curry',
    'Medu Vada': 'medu vada sambar', 'Kadai Paneer': 'paneer curry', 'Rajma Chawal': 'rajma rice',
    'Paper Dosa': 'dosa', 'Rava Dosa': 'rava dosa', 'Onion Uttapam': 'uttapam', 'Jeera Rice': 'jeera rice',
    'Veg Manchow Soup': 'manchow soup', 'Hyderabadi Veg Dum Biryani': 'veg biryani', 'Veg Pulao': 'pulao rice',
    'Eggless Chocolate Brownie': 'chocolate brownie', 'Fresh Lime Soda': 'lime soda drink',
    'Masala Chai': 'masala chai tea', 'Filter Coffee': 'filter coffee davara tumbler', 'Sweet Lassi': 'sweet lassi glass',
    'Mango Lassi': 'mango lassi glass', 'Cold Coffee': 'iced coffee milk glass', 'Kulfi': 'kulfi indian ice cream',
    'Bhel Puri': 'bhel puri', 'Rasmalai': 'rasmalai dessert', 'Gajar Halwa': 'gajar ka halwa carrot pudding',
    'Grilled Cheese Sandwich': 'grilled cheese sandwich', 'Veg Club Sandwich': 'club sandwich vegetarian',
    'Aloo Tikki Burger': 'veggie burger', 'Cheese Burger': 'veggie burger cheese', 'Farmhouse Pizza': 'vegetable pizza',
    'Paneer Tikka Pizza': 'paneer pizza', 'Peri Peri Fries': 'spicy fries', 'Honey Chilli Potato': 'chilli potato',
}


class Command(BaseCommand):
    help = 'Attach Unsplash photos (hotlinked and credited) to dishes that have none.'

    def add_arguments(self, parser):
        parser.add_argument('--source', choices=['unsplash', 'commons'], default='unsplash')
        parser.add_argument('--dish', help='Only this dish (exact name)')
        parser.add_argument('--query', help='Search text to use instead of the dish name (with --dish)')
        parser.add_argument('--photo', help='Use this Unsplash photo id (with --dish)')
        parser.add_argument('--replace', action='store_true', help='Also replace existing Unsplash photos')
        parser.add_argument('--dry-run', action='store_true', help="Print the picks but don't save")

    def handle(self, *args, **opts):
        if opts['source'] == 'commons':
            return self.handle_commons(opts)
        key = settings.UNSPLASH_ACCESS_KEY
        if not key:
            raise CommandError('Set UNSPLASH_ACCESS_KEY in .env first. Create a free app at '
                               'https://unsplash.com/oauth/applications and copy its "Access Key".')
        self.session = requests.Session()
        self.session.headers.update({'Authorization': f'Client-ID {key}', 'Accept-Version': 'v1'})
        self.remaining = None

        dishes = Product.objects.select_related('category').filter(img='')  # uploaded photos always win
        if opts['dish']:
            dishes = dishes.filter(name=opts['dish'])
            if not dishes:
                raise CommandError(f'No dish called "{opts["dish"]}" without an uploaded photo.')
        elif not opts['replace']:
            dishes = dishes.filter(img_url='')
        elif opts['query'] or opts['photo']:
            raise CommandError('--query and --photo need --dish.')

        # Never give two dishes the same photo
        self.used = {self.photo_id(url) for url in Product.objects.exclude(img_url='').values_list('img_url', flat=True)}
        done = 0
        for dish in dishes.order_by('category__name', 'name'):
            if self.remaining is not None and self.remaining < REQUESTS_PER_DISH:
                self.stdout.write(self.style.WARNING(
                    f'Unsplash hourly limit nearly used up after {done} dishes. Run again in an hour to continue.'))
                break
            photo = self.photo_by_id(opts['photo']) if opts['photo'] else self.best_photo(dish, opts['query'])
            if photo is None:
                self.stdout.write(self.style.WARNING(f'  {dish.name}: no suitable photo found, try --query'))
                continue
            credit = photo['user']['name']
            self.stdout.write(f'  {dish.name}: "{photo.get("alt_description") or ""}" by {credit} ({photo["id"]})')
            if opts['dry_run']:
                continue
            self.session.get(photo['links']['download_location'], timeout=15)  # required by the API guidelines
            dish.img_url = f"{photo['urls']['raw']}&{IMAGE_PARAMS}"
            dish.img_credit = credit[:120]
            dish.img_credit_url = f"{photo['user']['links']['html']}?utm_source={settings.UNSPLASH_APP_NAME}&utm_medium=referral"
            dish.img_source, dish.img_license, dish.img_license_url = 'unsplash', '', ''
            dish.save(update_fields=['img_url', 'img_credit', 'img_credit_url', 'img_source', 'img_license', 'img_license_url'])
            self.used.add(self.photo_id(photo['urls']['raw']))
            done += 1
        self.stdout.write(self.style.SUCCESS(f'Saved photos for {done} dish{"es" if done != 1 else ""}.'))

    def get(self, path, **params):
        response = self.session.get(f'{API}{path}', params=params, timeout=15)
        if response.status_code == 401:
            raise CommandError('Unsplash rejected the access key (401). Check UNSPLASH_ACCESS_KEY in .env.')
        if response.status_code in (403, 429):
            raise CommandError('Unsplash rate limit reached. Run the command again in an hour to continue.')
        response.raise_for_status()
        if 'X-Ratelimit-Remaining' in response.headers:
            self.remaining = int(response.headers['X-Ratelimit-Remaining'])
        return response.json()

    @staticmethod
    def photo_id(url):
        # https://images.unsplash.com/photo-<id>?... -> the id is not exposed, so compare the image path instead
        return url.split('?')[0].rsplit('/', 1)[-1]

    def photo_by_id(self, photo_id):
        return self.get(f'/photos/{photo_id}')

    def best_photo(self, dish, query=None):
        """Top search results, preferring photos whose description mentions the dish."""
        query = query or QUERY_OVERRIDES.get(dish.name, dish.name)
        results = self.get('/search/photos', query=f'{query} food', per_page=10, orientation='landscape',
                           content_filter='high')['results']
        results = [p for p in results
                   if self.photo_id(p['urls']['raw']) not in self.used
                   and not NON_VEG.search(f"{p.get('alt_description') or ''} {p.get('description') or ''}")]
        if not results:
            return None
        words = {w for w in re.findall(r'[a-z]+', f'{dish.name} {query}'.lower()) if len(w) > 2}

        def score(photo):
            text = f"{photo.get('alt_description') or ''} {photo.get('description') or ''}".lower()
            return sum(word in text for word in words)

        # max() keeps the first of equal scores, so Unsplash's relevance order breaks ties
        return max(results, key=score)

    # ---------- Wikimedia Commons ----------
    def handle_commons(self, opts):
        self.wiki = requests.Session()
        # Wikimedia asks API clients to identify themselves; no personal details are needed
        self.wiki.headers['User-Agent'] = 'WishfoodMenuPhotos/1.0 (Django management command)'
        dishes = Product.objects.select_related('category').filter(img='')  # uploaded photos always win
        if opts['dish']:
            dishes = dishes.filter(name=opts['dish'])
            if not dishes:
                raise CommandError(f'No dish called "{opts["dish"]}" without an uploaded photo.')
        elif not opts['replace']:
            dishes = dishes.filter(img_url='')
        self.used = {self.photo_id(url) for url in Product.objects.exclude(img_url='').values_list('img_url', flat=True)}

        done = 0
        for dish in dishes.order_by('category__name', 'name'):
            if opts['photo']:
                candidates = self.commons_files([opts['photo']])
            else:
                candidates = self.commons_candidates(opts['query'] or COMMONS_QUERIES.get(dish.name, dish.name))
            photo = next(iter(candidates), None)
            if photo is None:
                self.stdout.write(self.style.WARNING(f'  {dish.name}: no freely licensed photo found, try --query'))
                continue
            self.stdout.write(f"  {dish.name}: {photo['title']} by {photo['author']} ({photo['license']})")
            if opts['dry_run']:
                continue
            dish.img_url, dish.img_credit, dish.img_credit_url = photo['url'], photo['author'][:120], photo['page']
            dish.img_source, dish.img_license, dish.img_license_url = 'wikimedia', photo['license'][:60], photo['license_url']
            dish.save(update_fields=['img_url', 'img_credit', 'img_credit_url', 'img_source', 'img_license', 'img_license_url'])
            self.used.add(self.photo_id(photo['url']))
            done += 1
        self.stdout.write(self.style.SUCCESS(f'Saved photos for {done} dish{"es" if done != 1 else ""}.'))

    def wiki_get(self, **params):
        """Polite API call (one at a time, a pause between them), honouring Retry-After when throttled."""
        for attempt in range(6):
            time.sleep(2)
            response = self.wiki.get(COMMONS_API, params={'action': 'query', 'format': 'json', **params}, timeout=30)
            if response.status_code == 429 or response.status_code >= 500:
                time.sleep(int(response.headers.get('Retry-After') or 10) + attempt * 5)
                continue
            data = response.json() if response.headers.get('content-type', '').startswith('application/json') else {}
            if response.ok and 'error' not in data:
                return data
            time.sleep(5 + attempt * 5)
        raise CommandError('Wikimedia Commons is rate limiting us; try again in a few minutes.')

    def commons_candidates(self, query, limit=8):
        data = self.wiki_get(generator='search', gsrsearch=f'{query} filetype:bitmap', gsrnamespace=6, gsrlimit=20,
                             prop='imageinfo', iiprop='url|extmetadata|size', iiurlwidth=800)
        pages = sorted(data.get('query', {}).get('pages', {}).values(), key=lambda page: page.get('index', 0))
        return [photo for photo in map(self.commons_photo, pages) if photo][:limit]

    def commons_files(self, titles):
        data = self.wiki_get(titles='|'.join(titles), prop='imageinfo', iiprop='url|extmetadata|size', iiurlwidth=800)
        return [photo for photo in map(self.commons_photo, data.get('query', {}).get('pages', {}).values()) if photo]

    def commons_photo(self, page):
        """A usable photo, or None if the license, size, subject or duplicate check fails."""
        info = (page.get('imageinfo') or [None])[0]
        if not info or info.get('width', 0) < 600:
            return None
        meta = {key: html.unescape(re.sub(r'<[^>]+>', '', value.get('value', ''))).strip()
                for key, value in info.get('extmetadata', {}).items() if isinstance(value.get('value'), str)}
        license = meta.get('LicenseShortName', '')
        if not FREE_LICENSE.match(license) or meta.get('Restrictions'):
            return None
        if NON_VEG.search(f"{page['title']} {meta.get('ImageDescription', '')} {meta.get('Categories', '')}"):
            return None
        url = info.get('thumburl') or info['url']
        if self.photo_id(url) in self.used:
            return None
        return {'title': page['title'], 'url': url, 'page': info['descriptionurl'], 'license': license,
                'license_url': meta.get('LicenseUrl', ''), 'author': meta.get('Artist') or 'Unknown author'}
