from django.urls import path, include
from silk import urls as silk_urls
from .views import home

urlpatterns = [
    path('', home, name='home'),
    path('authenticate/', include('authenticate.urls')),
    path('inventory/', include('inventory.urls')),
    path('company/', include('company.urls')),
    path('website/', include('website.urls')),
    path('silk/', include('silk.urls', namespace='silk')),
]
