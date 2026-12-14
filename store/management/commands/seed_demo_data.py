"""Fill the database with realistic restaurant data for development and demos.

Dishes are real vegetarian dishes (Wishfood is a pure-veg kitchen) at typical Indian restaurant prices. Customers are fictional: their emails use the
reserved domain seed.example.com and they get unusable passwords, so nobody can log in as them and no
email can ever reach a real inbox. Everything created here can be removed with --clear.

    python manage.py seed_demo_data            # add data (once)
    python manage.py seed_demo_data --fresh    # remove previous seed data, then add again
    python manage.py seed_demo_data --clear    # remove seed data only
"""
import random
import string
from datetime import datetime, time, timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from Account.models import Customer
from Home.models import Contact, TableReserve
from store.models import Category, OrderItem, Orders, Product

SEED_DOMAIN = 'seed.example.com'

# name: (category, price ₹, description, tags, popularity weight)
MENU = {
    # Punjabi
    'Dal Makhani': ('Punjabi', 219, 'Black lentils slow-cooked overnight with butter and cream.', 'creamy, rich, veg, curry, dinner, goes with naan', 9),
    'Chole Bhature': ('Punjabi', 179, 'Spicy chickpea curry with two fluffy fried bhature.', 'spicy, filling, veg, lunch, street food', 8),
    'Kadai Paneer': ('Punjabi', 249, 'Paneer and capsicum tossed in a spicy kadai masala.', 'spicy, veg, curry, dinner, goes with naan', 8),
    'Paneer Tikka': ('Punjabi', 239, 'Chargrilled paneer cubes marinated in yoghurt and spices.', 'starter, tandoor, smoky, veg, high protein', 7),
    'Palak Paneer': ('Punjabi', 229, 'Cottage cheese in a smooth, mildly spiced spinach gravy.', 'healthy, mild, veg, curry, goes with roti', 6),
    'Malai Kofta': ('Punjabi', 259, 'Paneer and potato dumplings in a sweet, creamy cashew gravy.', 'creamy, mild, rich, veg, curry', 5),
    'Dal Tadka': ('Punjabi', 179, 'Yellow lentils tempered with ghee, cumin and garlic.', 'comfort food, mild, veg, curry, goes with rice', 7),
    'Butter Naan': ('Punjabi', 55, 'Soft tandoor naan brushed generously with butter.', 'bread, veg, side, goes with curry', 9),
    'Garlic Naan': ('Punjabi', 65, 'Tandoor naan topped with garlic and coriander.', 'bread, garlic, veg, side, goes with curry', 8),
    'Lachha Paratha': ('Punjabi', 55, 'Flaky, layered whole wheat paratha from the tandoor.', 'bread, flaky, veg, side', 5),
    'Aloo Paratha': ('Punjabi', 99, 'Whole wheat flatbread stuffed with spiced potato, served with curd and pickle.', 'breakfast, filling, veg, punjabi', 6),
    'Rajma Chawal': ('Punjabi', 189, 'Kidney bean curry with steamed basmati rice.', 'comfort food, veg, meal, lunch', 6),
    'Mix Veg': ('Punjabi', 199, 'Seasonal vegetables in a mildly spiced onion-tomato gravy.', 'healthy, veg, curry, mild', 4),
    'Jeera Rice': ('Punjabi', 129, 'Basmati rice tempered with cumin and ghee.', 'rice, side, mild, veg, goes with dal', 6),
    # South-Indian
    'Masala Dosa': ('South-Indian', 119, 'Crispy dosa filled with spiced potato, with sambhar and chutneys.', 'crispy, breakfast, veg, south indian', 10),
    'Mysore Masala Dosa': ('South-Indian', 139, 'Dosa spread with fiery red chutney and filled with potato masala.', 'spicy, crispy, breakfast, veg', 7),
    'Rava Dosa': ('South-Indian', 129, 'Lacy semolina dosa with onions, green chilli and cumin.', 'crispy, breakfast, veg, light', 5),
    'Medu Vada': ('South-Indian', 89, 'Crisp lentil doughnuts with sambhar and coconut chutney.', 'crispy, breakfast, snack, veg', 7),
    'Onion Uttapam': ('South-Indian', 119, 'Thick rice pancake topped with onions and coriander.', 'breakfast, veg, south indian, filling', 5),
    'Pongal': ('South-Indian', 109, 'Comforting rice and moong dal cooked with ghee, pepper and cumin.', 'breakfast, mild, comfort food, veg', 3),
    'Lemon Rice': ('South-Indian', 119, 'Tangy rice tempered with peanuts, curry leaves and mustard seeds.', 'rice, tangy, light, veg, lunch', 4),
    'Curd Rice': ('South-Indian', 109, 'Cool yoghurt rice tempered with mustard seeds and curry leaves.', 'light, cooling, mild, veg, lunch', 4),
    'Paper Dosa': ('South-Indian', 149, 'Extra-long, paper-thin crispy dosa with sambhar and chutneys.', 'crispy, light, veg, breakfast', 5),
    # Chinese
    'Schezwan Noodles': ('Chinese', 169, 'Hakka noodles tossed in fiery Schezwan sauce with vegetables.', 'spicy, indo-chinese, veg, noodles', 7),
    'Veg Fried Rice': ('Chinese', 159, 'Wok-tossed rice with vegetables, soy sauce and spring onion.', 'indo-chinese, rice, veg, mild', 7),
    'Schezwan Fried Rice': ('Chinese', 169, 'Spicy fried rice with Schezwan sauce and crunchy vegetables.', 'spicy, indo-chinese, rice, veg', 6),
    'Chilli Paneer': ('Chinese', 219, 'Crispy paneer tossed with peppers, onion and chilli-soy sauce.', 'spicy, starter, indo-chinese, veg', 8),
    'Gobi Manchurian': ('Chinese', 179, 'Crispy cauliflower in a tangy, garlicky Manchurian sauce.', 'spicy, tangy, starter, indo-chinese, veg', 6),
    'Spring Rolls': ('Chinese', 149, 'Crisp rolls stuffed with stir-fried vegetables and noodles.', 'starter, crispy, snack, veg', 5),
    'Veg Manchow Soup': ('Chinese', 119, 'Spicy, garlicky soup topped with crispy fried noodles.', 'soup, spicy, warm, veg', 5),
    'Hot and Sour Soup': ('Chinese', 119, 'Tangy, peppery soup with vegetables and tofu.', 'soup, spicy, tangy, warm, veg', 4),
    'Honey Chilli Potato': ('Chinese', 179, 'Crispy potato fingers glazed in sweet and spicy honey chilli sauce.', 'sweet, spicy, starter, snack, veg', 6),
    # Fast-Food / street food
    'Margherita Pizza': ('Fast-Food', 249, 'Classic pizza with tomato sauce, mozzarella and basil.', 'cheesy, italian, veg, pizza', 7),
    'Farmhouse Pizza': ('Fast-Food', 329, 'Loaded with capsicum, onion, tomato, mushroom and sweet corn.', 'cheesy, pizza, veg, sharing', 6),
    'Paneer Tikka Pizza': ('Fast-Food', 349, 'Tandoori paneer tikka, onions and peppers on a cheesy base.', 'cheesy, pizza, spicy, veg, fusion', 5),
    'French Fries': ('Fast-Food', 99, 'Golden, crispy salted fries.', 'snack, side, crispy, veg, kids', 8),
    'Peri Peri Fries': ('Fast-Food', 129, 'Crispy fries tossed in tangy peri peri seasoning.', 'snack, spicy, side, veg', 6),
    'Veg Club Sandwich': ('Fast-Food', 149, 'Triple-decker toasted sandwich with veggies, cheese and eggless mayo.', 'filling, sandwich, cheesy, veg', 5),
    'Grilled Cheese Sandwich': ('Fast-Food', 129, 'Toasted sandwich oozing with melted cheese.', 'cheesy, snack, sandwich, veg, kids', 5),
    'Aloo Tikki Burger': ('Fast-Food', 99, 'Spiced potato patty burger with onions and eggless mint mayo.', 'burger, cheap, veg, snack', 7),
    'Cheese Burger': ('Fast-Food', 159, 'Veg patty with a slice of melted cheese, lettuce and sauces.', 'burger, cheesy, veg', 6),
    'Pav Bhaji': ('Fast-Food', 149, 'Buttery mashed vegetable curry with toasted pav, a Mumbai classic.', 'street food, mumbai, spicy, buttery, veg', 9),
    'Misal Pav': ('Fast-Food', 129, 'Fiery Maharashtrian sprouts curry topped with farsan, onion and lemon, with pav.', 'spicy, street food, maharashtrian, breakfast, veg', 9),
    'Dabeli': ('Fast-Food', 59, 'Sweet-spicy potato filling in pav with pomegranate and peanuts.', 'street food, snack, cheap, sweet, veg', 4),
    'Pani Puri': ('Fast-Food', 60, 'Crisp puris filled with spicy tamarind water, potato and chickpeas.', 'street food, tangy, spicy, snack, veg', 6),
    'Sev Puri': ('Fast-Food', 79, 'Crisp puris topped with potato, chutneys and fine sev.', 'street food, tangy, snack, chaat, veg', 4),
    'Bhel Puri': ('Fast-Food', 69, 'Puffed rice tossed with chutneys, onion, tomato and sev.', 'street food, light, chaat, snack, veg', 5),
    # Rice & Biryani
    'Veg Biryani': ('Rice & Biryani', 229, 'Fragrant basmati rice layered with vegetables and whole spices, with raita.', 'biryani, rice, spicy, veg, meal', 9),
    'Paneer Biryani': ('Rice & Biryani', 269, 'Dum-cooked biryani with marinated paneer and saffron.', 'biryani, rice, paneer, veg, meal', 8),
    'Hyderabadi Veg Dum Biryani': ('Rice & Biryani', 249, 'Slow-cooked Hyderabadi-style biryani with mint and fried onions.', 'biryani, spicy, rice, veg, meal', 6),
    'Veg Pulao': ('Rice & Biryani', 179, 'Mildly spiced basmati rice with peas, carrots and beans.', 'rice, mild, veg, meal', 4),
    # Desserts
    'Gulab Jamun': ('Desserts', 79, 'Two warm milk dumplings soaked in rose-cardamom syrup.', 'sweet, dessert, warm, veg', 7),
    'Rasmalai': ('Desserts', 109, 'Soft cottage cheese discs in chilled saffron milk.', 'sweet, dessert, chilled, veg', 5),
    'Gajar Halwa': ('Desserts', 119, 'Slow-cooked carrot pudding with ghee, milk and nuts.', 'sweet, dessert, warm, winter, veg', 5),
    'Kulfi': ('Desserts', 89, 'Traditional malai kulfi with pistachio.', 'sweet, dessert, frozen, veg', 5),
    'Eggless Chocolate Brownie': ('Desserts', 129, 'Fudgy eggless chocolate brownie, best with ice cream.', 'sweet, dessert, chocolate, eggless, veg', 5),
    # Beverages
    'Masala Chai': ('Beverages', 39, 'Strong tea brewed with milk, ginger and cardamom.', 'tea, hot, drink, breakfast', 8),
    'Filter Coffee': ('Beverages', 49, 'South Indian filter coffee with frothy milk.', 'coffee, hot, drink, breakfast, south indian', 7),
    'Sweet Lassi': ('Beverages', 79, 'Thick, chilled sweet yoghurt drink.', 'drink, cold, sweet, punjabi', 6),
    'Mango Lassi': ('Beverages', 99, 'Chilled yoghurt blended with Alphonso mango pulp.', 'drink, cold, sweet, mango', 6),
    'Cold Coffee': ('Beverages', 119, 'Blended iced coffee with milk and a scoop of ice cream.', 'drink, cold, coffee, sweet', 6),
    'Fresh Lime Soda': ('Beverages', 69, 'Fizzy lime soda, sweet or salted.', 'drink, cold, refreshing', 5),
    'Chaas': ('Beverages', 49, 'Spiced buttermilk with cumin and coriander.', 'drink, cold, light, refreshing, digestive', 5),
}

# Existing dishes from the original menu, with how popular they are
EXISTING_WEIGHTS = {'Pizza': 6, 'Burger': 5, 'Sandwich': 4, 'Paneer': 9, 'Naan': 7, 'Tandoori Roti': 6,
                    'Idli-Sambhar': 8, 'Dosa': 6, 'Uttapam': 4, 'Veg dry Manchurian': 7, 'Noodles': 7, 'Manchurian Rice': 5,
                    'VadaPav': 8, 'Momos': 7}

CURRIES = {'Paneer', 'Dal Makhani', 'Kadai Paneer', 'Palak Paneer', 'Malai Kofta', 'Dal Tadka', 'Mix Veg'}
BREADS = ['Butter Naan', 'Garlic Naan', 'Tandoori Roti', 'Naan', 'Lachha Paratha']
BREAKFAST = ['Masala Dosa', 'Idli-Sambhar', 'Medu Vada', 'Misal Pav', 'Aloo Paratha', 'Mysore Masala Dosa', 'Rava Dosa',
             'Onion Uttapam', 'Pongal', 'Sandwich', 'Paper Dosa', 'Masala Chai', 'Filter Coffee']

FIRST_NAMES = ['Aarav', 'Vivaan', 'Aditya', 'Arjun', 'Sai', 'Reyansh', 'Krishna', 'Ishaan', 'Rohan', 'Kabir', 'Aniket',
               'Siddharth', 'Rahul', 'Nikhil', 'Omkar', 'Pranav', 'Tejas', 'Yash', 'Varun', 'Harsh', 'Saurabh', 'Akshay',
               'Gaurav', 'Kunal', 'Amit', 'Ananya', 'Diya', 'Aadhya', 'Saanvi', 'Ishita', 'Priya', 'Sneha', 'Pooja',
               'Neha', 'Shruti', 'Rutuja', 'Sakshi', 'Aishwarya', 'Kavya', 'Meera', 'Tanvi', 'Riya', 'Shreya', 'Anjali',
               'Gauri', 'Mrunal', 'Vaishnavi', 'Nidhi', 'Isha', 'Radhika', 'Mansi', 'Payal', 'Swati', 'Ketaki', 'Asha']
LAST_NAMES = ['Sharma', 'Patil', 'Kulkarni', 'Deshpande', 'Joshi', 'Pawar', 'Shinde', 'Jadhav', 'Gaikwad', 'More',
              'Kale', 'Bhosale', 'Chavan', 'Gupta', 'Agarwal', 'Mehta', 'Shah', 'Iyer', 'Nair', 'Reddy', 'Rao', 'Menon',
              'Singh', 'Verma', 'Malhotra', 'Kapoor', 'Khanna', 'Banerjee', 'Mukherjee', 'Das', 'Fernandes', "D'Souza",
              'Naik', 'Apte', 'Gokhale', 'Bapat', 'Sawant', 'Kadam', 'Mane', 'Thakur']

# Real Pune localities, a real road in each, and their PIN codes
LOCALITIES = [
    ('Koregaon Park', 'North Main Road', '411001'), ('Kalyani Nagar', 'Kalyani Nagar Main Road', '411006'),
    ('Viman Nagar', 'Nagar Road', '411014'), ('Baner', 'Baner Road', '411045'), ('Aundh', 'ITI Road', '411007'),
    ('Kothrud', 'Karve Road', '411038'), ('Shivajinagar', 'FC Road', '411005'), ('Deccan Gymkhana', 'JM Road', '411004'),
    ('Wakad', 'Dange Chowk Road', '411057'), ('Hinjewadi', 'Phase 1 Road', '411057'), ('Hadapsar', 'Magarpatta Road', '411028'),
    ('Kharadi', 'EON IT Park Road', '411014'), ('Pashan', 'Pashan-Sus Road', '411021'), ('Erandwane', 'Law College Road', '411004'),
    ('Camp', 'MG Road', '411001'), ('Wanowrie', 'Fatima Nagar Road', '411040'), ('Bavdhan', 'Chandani Chowk Road', '411021'),
    ('Sinhagad Road', 'Sinhagad Road', '411030'), ('Balewadi', 'Balewadi High Street', '411045'), ('Sadashiv Peth', 'Tilak Road', '411030'),
]
BUILDINGS = ['Sai Residency', 'Ganga Heights', 'Shubham Apartments', 'Mont Vert', 'Kumar Palms', 'Lunkad Gardens',
             'Rohan Mithila', 'Amanora Gateway', 'Nyati Empire', 'Panchshil Towers', 'Gera Greenville', 'Marvel Vista',
             'Kolte Patil Life Republic', 'Pride Purple Park', 'Shree Krishna Society', 'Anand Park', 'Sukhwani Royale']

CONTACT_MESSAGES = [
    "Hi, do you take catering orders for around {n} people? It's for an office lunch next {day}.",
    "Loved the {dish} today, perfectly spiced. Please keep it on the menu!",
    "My order was about 20 minutes late today and the {dish} was a bit cold. Could you look into it?",
    "The {dish} was missing from my order this evening. Please refund or send it across.",
    "Do you have Jain options? I'd like the {dish} without onion and garlic.",
    "We'd like to book the whole place for a birthday party of {n} on a {day}. Is that possible?",
    "Can I get a GST invoice for my last order? It's a company reimbursement.",
    "The new website is much easier to use. Ordering took me under a minute!",
    "Is the {dish} less spicy if I ask? My kids would love to try it.",
    "Do you deliver to Hinjewadi Phase 3? The app shows my address as out of range.",
    "Please add more desserts, the {dish} sells out too quickly in the evening.",
    "Paid online but the order still shows as pending. Payment id is in my bank statement.",
]

PARTY_SIZES = [1, 2, 2, 2, 3, 4, 4, 4, 5, 6]


def _rid(rng, prefix):
    return prefix + ''.join(rng.choices(string.ascii_letters + string.digits, k=14))


class Command(BaseCommand):
    help = 'Add realistic dishes, customers, orders, reservations and messages (fictional people).'

    def add_arguments(self, parser):
        parser.add_argument('--customers', type=int, default=350)
        parser.add_argument('--orders', type=int, default=2200)
        parser.add_argument('--days', type=int, default=180, help='How far back the order history goes')
        parser.add_argument('--seed', type=int, default=42, help='Random seed, for repeatable data')
        parser.add_argument('--clear', action='store_true', help='Remove previously seeded data and stop')
        parser.add_argument('--fresh', action='store_true', help='Remove previously seeded data, then seed again')

    def handle(self, *args, **opts):
        if opts['clear'] or opts['fresh']:
            self.clear()
            if opts['clear']:
                return
        if User.objects.filter(email__endswith='@' + SEED_DOMAIN).exists():
            self.stdout.write(self.style.WARNING('Seed data already exists. Use --fresh to recreate it or --clear to remove it.'))
            return

        rng = random.Random(opts['seed'])
        now = timezone.localtime()
        with transaction.atomic():
            products = self.seed_menu()
            customers = self.seed_customers(rng, opts['customers'], now, opts['days'])
            orders = self.seed_orders(rng, customers, products, opts['orders'], now, opts['days'])
            orders += self.seed_orders(rng, customers, products, 9, now, days=0, live=True)
            carts = self.seed_carts(rng, customers, products, now)
            reservations = self.seed_reservations(rng, customers, now)
            messages = self.seed_messages(rng, customers, now)

        from ai import vectorstore
        indexed = vectorstore.reindex_all()
        self.stdout.write(self.style.SUCCESS(
            f'Seeded {len(products)} dishes, {len(customers)} customers, {orders} orders, {carts} open carts, '
            f'{reservations} reservations and {messages} messages. Search index rebuilt ({indexed} dishes).'))

    # ---------- menu ----------
    def seed_menu(self):
        categories = {c.name: c for c in Category.objects.all()}
        for name, (category, *_rest) in MENU.items():
            if category not in categories:
                categories[category] = Category.objects.create(name=category)
        existing = set(Product.objects.values_list('name', flat=True))
        Product.objects.bulk_create([
            Product(name=name, category=categories[cat], price=Decimal(price), description=desc, tags=tags)
            for name, (cat, price, desc, tags, _weight) in MENU.items() if name not in existing
        ])
        return {p.name: p for p in Product.objects.select_related('category')}

    # ---------- customers ----------
    def seed_customers(self, rng, count, now, days):
        users, profiles, used = [], [], set()
        for i in range(count):
            first, last = rng.choice(FIRST_NAMES), rng.choice(LAST_NAMES)
            base = f"{first}.{last}".lower().replace("'", '')
            username = base if base not in used else f'{base}{i}'
            used.add(username)
            user = User(username=username, email=f'{username}@{SEED_DOMAIN}', first_name=first, last_name=last,
                        date_joined=now - timedelta(days=rng.uniform(days * 0.1, days + 90)))
            user.set_unusable_password()
            users.append(user)
            locality, road, pincode = rng.choice(LOCALITIES)
            profiles.append({
                'name': f'{first} {last}',
                'phone': rng.choice('6789') + ''.join(rng.choices(string.digits, k=9)),
                'address': f"{rng.choice(['Flat', 'Flat', 'Bungalow', 'Office'])} {rng.randint(1, 18)}{rng.randint(1, 9):02d}, "
                           f"{rng.choice(BUILDINGS)}, {road}, {locality}",
                'pincode': pincode,
                # A few regulars order a lot, most order now and then
                'weight': rng.lognormvariate(0, 1.1),
            })
        User.objects.bulk_create(users)
        users = list(User.objects.filter(email__endswith='@' + SEED_DOMAIN).order_by('id'))
        Customer.objects.bulk_create([Customer(user=u, name=f'{u.first_name} {u.last_name}', email=u.email) for u in users])
        customers = list(Customer.objects.filter(user__in=users).select_related('user').order_by('user_id'))
        for customer, profile in zip(customers, profiles):
            customer.profile = profile
        return customers

    # ---------- orders ----------
    def _order_time(self, rng, now, days):
        """A realistic order timestamp: busier at lunch and dinner, on weekends, and growing over time."""
        while True:
            back = rng.uniform(0, days)
            day = (now - timedelta(days=back)).date()
            growth = 0.55 + 0.45 * (1 - back / days)          # business has grown over the period
            weekend = 1.45 if day.weekday() >= 5 else 1.2 if day.weekday() == 4 else 1.0
            if rng.random() < growth * weekend / 1.45:
                break
        slot = rng.choices(['breakfast', 'lunch', 'snacks', 'dinner'], weights=[10, 38, 7, 45])[0]
        hour, minute = {'breakfast': (8, 3), 'lunch': (12, 3), 'snacks': (16, 2), 'dinner': (19, 4)}[slot]
        start = datetime.combine(day, time(hour)) + timedelta(minutes=rng.uniform(0, minute * 60))
        return timezone.make_aware(start), slot

    def _basket(self, rng, slot, products, weights):
        names = list(weights)
        if slot == 'breakfast':
            pool = [n for n in BREAKFAST if n in products]
            picks = rng.choices(pool, k=rng.choice([1, 1, 2, 2, 3]))
        else:
            picks = rng.choices(names, weights=[weights[n] for n in names], k=rng.choices([1, 2, 3, 4, 5], weights=[30, 35, 20, 10, 5])[0])
            if any(p in CURRIES for p in picks) and rng.random() < 0.75:
                picks.append(rng.choice(BREADS))
            if rng.random() < 0.25:
                picks.append(rng.choice(['Masala Chai', 'Sweet Lassi', 'Cold Coffee', 'Fresh Lime Soda', 'Chaas', 'Gulab Jamun', 'Kulfi']))
        basket = {}
        for name in picks:
            if name not in products:
                continue
            qty = rng.choice([2, 2, 3, 4]) if name in BREADS else rng.choices([1, 2, 3], weights=[80, 17, 3])[0]
            basket[name] = basket.get(name, 0) + qty
        return basket

    def seed_orders(self, rng, customers, products, count, now, days, live=False):
        weights = {**EXISTING_WEIGHTS, **{n: spec[4] for n, spec in MENU.items()}}
        weights = {n: w for n, w in weights.items() if n in products}
        customer_weights = [c.profile['weight'] for c in customers]

        plans = []
        for _ in range(count):
            customer = rng.choices(customers, weights=customer_weights)[0]
            if live:
                # Orders still moving through the kitchen, so the staff board has something on it
                placed, slot = now - timedelta(minutes=rng.uniform(1, 50)), 'dinner'
            else:
                placed, slot = self._order_time(rng, now, days)
            if placed > now:
                continue
            basket = self._basket(rng, slot, products, weights)
            if basket:
                plans.append((customer, placed, basket))
        plans.sort(key=lambda p: p[1])

        orders, items = [], []
        for customer, placed, basket in plans:
            total = sum(products[n].price * q for n, q in basket.items())
            age = now - placed
            if age < timedelta(minutes=12):
                status = 'paid'
            elif age < timedelta(minutes=30):
                status = 'preparing'
            elif age < timedelta(minutes=55):
                status = 'out_for_delivery'
            else:
                status = 'cancelled' if rng.random() < 0.035 else 'delivered'
            locality = customer.profile['address'].rsplit(', ', 1)[-1]
            payment = _rid(rng, 'pay_')
            orders.append(Orders(
                customer=customer, complete=True, status=status, paid_at=placed, amount_paid=total,
                transaction_id=payment, razorpay_payment_id=payment, razorpay_order_id=_rid(rng, 'order_'),
                delivery_name=customer.profile['name'], phone=customer.profile['phone'],
                address=customer.profile['address'], city='Pune', pincode=customer.profile['pincode'],
            ))
            orders[-1].placed = placed - timedelta(minutes=rng.uniform(2, 9))
            orders[-1].basket = basket
            orders[-1].locality = locality

        Orders.objects.bulk_create(orders, batch_size=500)
        for order in orders:
            order.date_order = order.placed  # auto_now_add ignores values passed to create
            for name, qty in order.basket.items():
                items.append(OrderItem(order=order, product=products[name], quantity=qty))
        Orders.objects.bulk_update(orders, ['date_order'], batch_size=500)
        OrderItem.objects.bulk_create(items, batch_size=1000)
        created = list(OrderItem.objects.filter(order__in=orders).select_related('order'))
        for item in created:
            item.date_added = item.order.date_order
        OrderItem.objects.bulk_update(created, ['date_added'], batch_size=1000)
        return len(orders)

    def seed_carts(self, rng, customers, products, now):
        names = [n for n in products if n in MENU or n in EXISTING_WEIGHTS]
        carts = rng.sample(customers, k=min(25, len(customers)))
        Orders.objects.bulk_create([Orders(customer=c, complete=False) for c in carts])
        open_orders = list(Orders.objects.filter(customer__in=carts, complete=False))
        OrderItem.objects.bulk_create([
            OrderItem(order=o, product=products[name], quantity=rng.choice([1, 1, 2]))
            for o in open_orders for name in rng.sample(names, k=rng.randint(1, 3))
        ])
        return len(open_orders)

    # ---------- reservations & messages ----------
    def seed_reservations(self, rng, customers, now):
        slots = [time(h, m) for h in (12, 13, 14, 19, 20, 21) for m in (0, 30)] + [time(22, 0)]
        rows = []
        for _ in range(460):
            offset = rng.randint(-150, 21)                  # past five months and the next three weeks
            day = now.date() + timedelta(days=offset)
            weekend = day.weekday() >= 4
            if not weekend and rng.random() < 0.35:
                continue
            booked_on = timezone.make_aware(datetime.combine(day, time(10)) - timedelta(days=rng.randint(0, 10), hours=rng.randint(0, 12)))
            rows.append(TableReserve(user=rng.choice(customers).user, date=day,
                                     time=rng.choice(slots[6:] if rng.random() < 0.65 else slots[:6]),
                                     member=rng.choice(PARTY_SIZES)))
            rows[-1].booked_on = min(booked_on, now)
        TableReserve.objects.bulk_create(rows)
        for row in rows:
            row.created_at = row.booked_on
        TableReserve.objects.bulk_update(rows, ['created_at'])
        return len(rows)

    def seed_messages(self, rng, customers, now):
        dishes = list(MENU)
        rows = []
        for _ in range(130):
            customer = rng.choice(customers)
            text = rng.choice(CONTACT_MESSAGES).format(n=rng.choice([15, 20, 25, 40, 60]), dish=rng.choice(dishes),
                                                       day=rng.choice(['Friday', 'Saturday', 'Sunday', 'Wednesday']))
            rows.append(Contact(name=customer.name, email=customer.email, desc=text,
                                date=(now - timedelta(days=rng.randint(0, 150))).date()))
        Contact.objects.bulk_create(rows)
        return len(rows)

    # ---------- cleanup ----------
    def clear(self):
        seeded_users = User.objects.filter(email__endswith='@' + SEED_DOMAIN)
        orders = Orders.objects.filter(customer__user__in=seeded_users)
        counts = {
            'order items': OrderItem.objects.filter(order__in=orders).delete()[0],
            'orders': orders.delete()[0],
            'reservations': TableReserve.objects.filter(user__in=seeded_users).delete()[0],
            'messages': Contact.objects.filter(email__endswith='@' + SEED_DOMAIN).delete()[0],
            'users': seeded_users.delete()[0],
        }
        # Real orders that included a seeded dish keep their line, shown as a removed item
        counts['dishes'] = Product.objects.filter(name__in=MENU).delete()[0]
        Category.objects.filter(name__in={spec[0] for spec in MENU.values()}, product__isnull=True).delete()
        from ai import vectorstore
        vectorstore.reindex_all()
        self.stdout.write(self.style.SUCCESS('Removed seed data: ' + ', '.join(f'{v} {k}' for k, v in counts.items())))
