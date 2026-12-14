from django.contrib import admin
from .models.tablereserve import TableReserve
from .models.contactus import Contact

# Register your models here.

@admin.register(TableReserve)
class TableReserveAdmin(admin.ModelAdmin):
    list_display = ['date', 'time', 'member', 'user', 'created_at']
    list_filter = ['date']
    date_hierarchy = 'date'


admin.site.register(Contact)
