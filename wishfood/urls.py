from django.contrib import admin
from django.urls import path, include
from django.urls import re_path
from django.views.static import serve
from . import settings

admin.site.site_header = "Wish-food"
admin.site.site_title = "Wish-food Admin "
admin.site.index_title = "Welcome to Wish-food"

urlpatterns = [

    path('admin/', admin.site.urls),
    path('', include('Home.urls')),
    path('Account/', include('Account.urls')),
    path('store/', include('store.urls')),
    path('ai/', include('ai.urls')),
    path('staff/', include('staff.urls')),

    # Uploaded dish photos. Small site: Django serves them directly (only from MEDIA_ROOT).
    re_path(r'^media/(?P<path>.*)$', serve, {'document_root': settings.MEDIA_ROOT}),
]

# handler404 = 'Home.views.error_404_view'
