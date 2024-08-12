from django.urls import path
from . import views

urlpatterns = [
    path('about/', views.CompanyView.as_view({'get':'list'}), name='company'),
    path('about/<int:pk>/', views.CompanyView.as_view({'patch':'partial_update'}), name='company-ind'),

    path('time/',views.BusinessTimeView.as_view({'get':'list'}), name='business'),
    path('time/<int:pk>/',views.BusinessTimeView.as_view({'patch':'partial_update'}), name='business-ind'),
]