from django.urls import path, include
from silk import urls as silk_urls
from .views import home

urlpatterns = [
    path('', home, name='home'),
    path('silk/', include('silk.urls', namespace='silk')),
]
