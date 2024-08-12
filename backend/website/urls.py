from django.urls import path
from .import views

urlpatterns = [
    #Product Page
    path('product/<int:pk>/', views.ProductPageView.as_view({'get':'retrieve'}), name='product-page'),
    
    #Search
    path('product/names/',views.SearchView.as_view({'get':'auto_complete'}), name='auto-complete'),
    path('product/search/', views.SearchView.as_view({'get':'search'}), name='search'),
]