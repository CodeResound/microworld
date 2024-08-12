from rest_framework import viewsets
from rest_framework.parsers import MultiPartParser
from microcentral.middlewares.parsers import RequestParser

from .models import (
    Company,
    BusinessTime
)

from .serializers import (
    CompanySerializer,
    BusinessTimeSerializer
)

class CompanyView(viewsets.ModelViewSet):
    queryset = Company.objects.all()
    serializer_class = CompanySerializer
    parser_classes = [MultiPartParser, RequestParser]


class BusinessTimeView(viewsets.ModelViewSet):
    queryset = BusinessTime.objects.all()
    serializer_class = BusinessTimeSerializer
    parser_classes = [MultiPartParser, RequestParser]