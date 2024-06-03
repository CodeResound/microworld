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
    
    path('attribute/', views.AttributeView.as_view({'get':'list', 'post':'create'}), name='attribute'),
    path('attribute/<int:pk>/', views.AttributeView.as_view({'patch':'partial_update', 'delete':'destroy'}), name='attribute-ind'),
    path('attribute/all/', views.AttributeView.as_view({'get':'get_all'}), name='attribute-cus'),

    path("attribute/value/",views.AttributeValueView.as_view({"get": "list", "post": "create"}),name="attribute-value",),
    path("attribute/value/<int:pk>/",views.AttributeValueView.as_view({"patch": "partial_update", "delete": "destroy"}),name="attribute-value-ind",),

    path('filter/group/', views.FilterGroupView.as_view({'get':'list', 'post':'create'}), name='filter-group'),
    path('filter/group/<int:pk>/', views.FilterGroupView.as_view({'get':'retrieve', 'delete':'destroy'}), name='filter-group-ind'),

    path('filter/attribute/',views.FilterAttributeView.as_view({'post':'create'}), name='filter-attribute'),
    path('filter/attribute/<int:pk>/',views.FilterAttributeView.as_view({'patch':'partial_update'}), name='filter-attribute-ind'),

    path('filter/option/', views.FilterOptionView.as_view({'post':'create'}), name='filter-option'),
    path('filter/option/<int:pk>/', views.FilterOptionView.as_view({'patch':'partial_update'}), name='filter-option-ind'),
]