from django import forms

from store.models import Category, Product


class ProductForm(forms.ModelForm):
    class Meta:
        model = Product
        fields = ['name', 'category', 'price', 'description', 'tags', 'img', 'is_available']
        labels = {'img': 'Photo', 'is_available': 'Available (untick when sold out)'}
        widgets = {'description': forms.Textarea(attrs={'rows': 3})}

    def clean_price(self):
        price = self.cleaned_data['price']
        if price <= 0:
            raise forms.ValidationError('Price must be more than zero.')
        return price


class CategoryForm(forms.ModelForm):
    class Meta:
        model = Category
        fields = ['name']
        labels = {'name': 'New category'}

    def clean_name(self):
        name = self.cleaned_data['name'].strip()
        if Category.objects.filter(name__iexact=name).exists():
            raise forms.ValidationError('That category already exists.')
        return name
