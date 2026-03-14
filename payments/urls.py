from django.urls import path
from . import views

urlpatterns = [
    path('checkout/', views.checkout, name='checkout'),
    path('history/', views.payment_history, name='payment_history'),
    path('mpesa-callback/', views.mpesa_callback, name='mpesa_callback'),
]
