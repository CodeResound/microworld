from django.urls import path
from . import views

urlpatterns = [
    path('type/', views.TypeView.as_view({'get':'list','post':'create'}), name='type'),
    path('type/<int:pk>/', views.TypeView.as_view({'patch':'partial_update', 'delete':'destroy'}), name='type-ind'),

    path('brand/', views.BrandView.as_view({'get':'list', 'post':'create'}), name='brand'),
    path('brand/<int:pk>/',views.BrandView.as_view({'patch':'partial_update','delete':'destroy'}), name='brand-ind'),

    path('category/',views.CategoryView.as_view({'get':'list', 'post':'create'}), name='category'),
    path('category/<int:pk>/',views.CategoryView.as_view({'patch':'partial_update', 'delete':'destroy'}), name='category-ind'),
    path('category/all/',views.CategoryView.as_view({'get':'get_all'}), name='category-cus'),
    
    path('subcategory/', views.SubCategoryView.as_view({'get':'list','post':'create'}), name='subcategory'),
    path('subcategory/<int:pk>/', views.SubCategoryView.as_view({'patch':'partial_update','delete':'destroy'}), name='subcategory-ind'),
    
]