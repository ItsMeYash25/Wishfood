from django.urls import path

from . import views

app_name = 'staff'

urlpatterns = [
    path('', views.dashboard, name='dashboard'),
    path('orders/', views.orders, name='orders'),
    path('orders/<int:order_id>/', views.order_detail, name='order_detail'),
    path('orders/<int:order_id>/status/', views.order_status, name='order_status'),
    path('kitchen/', views.board, name='board'),
    path('menu/', views.menu, name='menu'),
    path('menu/new/', views.product_edit, name='product_new'),
    path('menu/<int:product_id>/', views.product_edit, name='product_edit'),
    path('menu/<int:product_id>/toggle/', views.product_toggle, name='product_toggle'),
    path('menu/<int:product_id>/delete/', views.product_delete, name='product_delete'),
    path('reservations/', views.reservations, name='reservations'),
    path('customers/', views.customers, name='customers'),
    path('messages/', views.inbox, name='messages'),
]
