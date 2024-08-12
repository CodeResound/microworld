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
    path('filter/group/<int:pk>/', views.FilterGroupView.as_view({'get':'retrieve'}), name='filter-group-ind'),

    path('filter/attribute/',views.FilterAttributeView.as_view({'post':'create'}), name='filter-attribute'),
    path('filter/attribute/<int:pk>/',views.FilterAttributeView.as_view({'patch':'partial_update','delete':'destroy'}), name='filter-attribute-ind'),

    path('filter/option/', views.FilterOptionView.as_view({'post': 'create','put':'bulk_update'}), name='filter-option'),
    path('filter/option/<int:pk>/', views.FilterOptionView.as_view({'patch':'partial_update'}), name='filter-option-ind'),

    path('product/',views.ProductView.as_view({'get':'list','post':'create'}), name='product'),
    path('product/<int:pk>/',views.ProductView.as_view({'get':'retrieve','patch':'partial_update'}), name='product-ind'),
    path("product/disabled/", views.ProductView.as_view({'get':'list_disabled'}),name='product-disabled'),
    path("product/marked/", views.ProductView.as_view({'get':'list_marked'}),name='product-marked'),
    path("product/status/<int:pk>/",views.ProductView.as_view({'patch':'disable_product'}), name='product-disable'),
    path("product/mark/<int:pk>/",views.ProductView.as_view({'patch':'toggle_mark'}), name='product-mark-toggle'),
    path("product/image/<int:pk>/",views.ProductView.as_view({'patch':'update_image'}), name='update_image'),

    path('product/specification/<int:pk>/', views.SpecificationView.as_view({'patch':'partial_update'}), name='specification'),

    path('related/product/',views.RelatedProductView.as_view({'post':'create'}), name='related-product'),
    path('related/product/<int:pk>/',views.RelatedProductView.as_view({'delete':'destroy'}), name='related-product-ind'),

    path('product/variation/', views.VariationView.as_view({'post':'create'}), name='variation'),
    path('product/variation/<int:pk>/',views.VariationView.as_view({'delete':'destroy'}), name='variation-ind'),

    path('product/attribute/<int:pk>/', views.UpdateProductAttributeView.as_view(), name='product-attribute'),  
]