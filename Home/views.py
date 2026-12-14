from django.shortcuts import render, redirect
from django.utils import timezone
from ai import recommend
from store.models.product import Product
from .forms import TableReserveForm
from .models.contactus import Contact
from datetime import datetime
from django.conf import settings
from django.contrib import messages

def index(request):
    # cart badge count comes from the store.context_processors.cart context processor
    data = {}

    if request.method == "POST":
        if not request.user.is_authenticated:
            messages.warning(request, "You need to login first!!")
            return redirect('login')
        form = TableReserveForm(request.POST)
        if form.is_valid():
            reservation = form.save(commit=False)
            reservation.user = request.user
            reservation.save()
            messages.success(request, f"Your table for {reservation.member} is reserved on "
                                      f"{reservation.date:%d %b %Y} at {reservation.time:%H:%M}.")
            return redirect('index')
    data['today'] = timezone.localdate().isoformat()
    data['form'] = form if request.method == "POST" else TableReserveForm()
    featured = recommend.popular(5)  # the first is the hero card; the rest fill "Popular right now"
    data['featured'] = featured or list(Product.objects.select_related('category').filter(is_available=True)[:5])
    return render(request, 'index.html', data)

def contact(request):
    # cart badge count comes from the store.context_processors.cart context processor
    data = {}

    if request.method == 'POST':
        name = request.POST.get('Name')
        email = request.POST.get('email')
        msg = request.POST.get('message')
        cntus = Contact(name=name, email=email, desc=msg, date=datetime.today())
        cntus.save()
        messages.success(request, "Thanks! Your message has been sent.")
        return redirect('contact')  # avoid re-sending the form on refresh
    return render(request, 'contactus.html', data)

# def error_404_view(request, exception):
#     return render(request,'404.html')


# Policy pages. Bump LEGAL_UPDATED whenever their wording changes.
LEGAL_UPDATED = datetime(2026, 12, 14).date()
LEGAL_PAGES = [('privacy', 'Privacy'), ('terms', 'Terms'), ('refunds', 'Cancellation & refunds'), ('delivery', 'Delivery')]


def legal(request, page):
    return render(request, f'legal/{page}.html', {'updated': LEGAL_UPDATED, 'legal_pages': LEGAL_PAGES,
                                                  'support_email': settings.SUPPORT_EMAIL})
