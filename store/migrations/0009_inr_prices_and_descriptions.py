from decimal import Decimal

from django.db import migrations

# name: (price in INR, description, tags)
MENU = {
    'Pizza': (299, 'Cheesy oven-baked pizza with tomato sauce, mozzarella and fresh vegetable toppings.', 'cheesy, italian, veg, sharing, party'),
    'Burger': (149, 'Grilled patty burger with lettuce, tomato, onion and house sauce in a soft bun.', 'filling, american, veg, lunch, quick bite'),
    'Hotdog': (99, 'Classic hotdog in a toasted bun with mustard, ketchup and onions.', 'american, quick bite, snack, street food'),
    'Sandwich': (119, 'Toasted sandwich layered with vegetables, cheese and green chutney.', 'light, breakfast, cheesy, veg, snack'),
    'Paneer': (229, 'Paneer butter masala: soft cottage cheese cubes in a rich, creamy tomato and butter gravy.', 'creamy, rich, veg, punjabi, curry, dinner, goes with naan'),
    'Naan': (45, 'Soft leavened flatbread baked in a clay tandoor and brushed with butter.', 'bread, punjabi, veg, side, goes with curry'),
    'Tandoori Roti': (25, 'Whole wheat flatbread baked in a tandoor, slightly smoky and crisp.', 'bread, punjabi, veg, side, healthy, cheap'),
    'Idli-Sambhar': (79, 'Steamed rice cakes served with lentil sambhar and coconut chutney.', 'light, healthy, breakfast, steamed, south indian, veg'),
    'Dosa': (99, 'Thin crispy fermented rice and lentil crepe served with sambhar and chutney.', 'crispy, breakfast, south indian, veg'),
    'Uttapam': (109, 'Thick rice pancake topped with onion, tomato and chilli, served with chutney.', 'breakfast, south indian, veg, mildly spicy'),
    'Veg dry Manchurian': (159, 'Crispy vegetable balls tossed in a spicy, tangy Indo-Chinese garlic and soy sauce.', 'spicy, indo-chinese, veg, starter, tangy'),
    'Noodles': (149, 'Hakka noodles stir-fried with vegetables, soy sauce and spring onion.', 'indo-chinese, veg, stir fry, lunch, dinner'),
    'Manchurian Rice': (169, 'Fried rice served with vegetable manchurian in spicy gravy.', 'spicy, indo-chinese, rice, veg, filling, meal'),
    'VadaPav': (35, 'Mumbai street-food favourite: spiced potato fritter in a pav bun with garlic chutney.', 'spicy, street food, snack, cheap, mumbai, veg'),
    'Momos': (99, 'Steamed dumplings stuffed with vegetables, served with fiery red chutney.', 'steamed, snack, tibetan, veg, spicy chutney'),
}


def forwards(apps, schema_editor):
    Product = apps.get_model('store', 'Product')
    for product in Product.objects.all():
        if product.name in MENU:
            price, description, tags = MENU[product.name]
            product.price = Decimal(price)
            product.description = description
            product.tags = tags
            product.save()


class Migration(migrations.Migration):

    dependencies = [
        ('store', '0008_orders_amount_paid_orders_paid_at_and_more'),
    ]

    operations = [
        migrations.RunPython(forwards, migrations.RunPython.noop),
    ]
