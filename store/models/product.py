from django.db import models
from .category import Category

class Product(models.Model):
    name = models.CharField(max_length=50)
    price = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    category = models.ForeignKey(Category, on_delete=models.CASCADE, default=1)
    img = models.ImageField(upload_to='images/products/', null=True, blank=True)
    description = models.TextField(blank=True, help_text="Used by AI search, recommendations and the chat assistant")
    tags = models.CharField(max_length=200, blank=True, help_text="Comma separated, e.g. spicy, veg, breakfast")
    is_available = models.BooleanField(default=True, help_text="Untick when sold out; hides the dish from the menu")
    # Hotlinked stock photo (Unsplash or Wikimedia Commons), credited to its photographer.
    # An uploaded `img` always takes priority.
    img_url = models.URLField(max_length=500, blank=True)
    img_credit = models.CharField(max_length=120, blank=True)
    img_credit_url = models.URLField(max_length=300, blank=True)
    img_source = models.CharField(max_length=20, blank=True, choices=[('unsplash', 'Unsplash'), ('wikimedia', 'Wikimedia Commons')])
    img_license = models.CharField(max_length=60, blank=True, help_text='e.g. CC BY-SA 4.0 (Wikimedia photos)')
    img_license_url = models.URLField(max_length=300, blank=True)

    def __str__(self):
        return self.name

    @staticmethod
    def get_all_product():
        return Product.objects.filter(is_available=True)

    @property
    def imgURL(self):
        try:
            url = self.img.url
        except:
            url = self.img_url
        return url

    @property
    def shows_stock_photo(self):
        return not self.img and bool(self.img_url)

    @property
    def photo_credit_text(self):
        if self.img_source == 'wikimedia':
            license = f', {self.img_license}' if self.img_license else ''
            return f'Photo by {self.img_credit}{license}, via Wikimedia Commons'
        return f'Photo by {self.img_credit} on Unsplash'

    PLACEHOLDER_EMOJI = {'Punjabi': '🍛', 'South-Indian': '🥞', 'Chinese': '🥡', 'Fast-Food': '🍔', 'Rice & Biryani': '🍚',
                         'Desserts': '🍮', 'Beverages': '🥤'}

    @property
    def placeholder_emoji(self):
        # Shown on a tinted tile until staff upload a real photo
        return self.PLACEHOLDER_EMOJI.get(self.category.name, '🍽️')

    @property
    def search_text(self):
        # The text that gets embedded into the vector store
        return f"{self.name}. {self.category.name} food. {self.description} Tags: {self.tags}"

    @staticmethod
    def get_categories_by_id(category_id):
        if category_id:
            return Product.objects.filter(category = category_id, is_available=True)
        else:
            return Product.get_all_product()
