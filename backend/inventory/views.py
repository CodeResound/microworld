from rest_framework import viewsets
from rest_framework.response import Response
from rest_framework import status
from rest_framework.parsers import MultiPartParser
from rest_framework.decorators import action
from django.db import transaction

from microcentral.middlewares.parsers import RequestParser
from microcentral.handlers.errorHandler.api_exceptions import SanitizerException
from microcentral.middlewares.pagination import CustomPagination

from .models import (
    Type,
    Brand,
    Category,
    SubCategory,
    Attribute,
    AttributeValue,
    FilterGroup,
    FilterAttribute,
    FilterOption,
    Product,
    ProductAttribute,
    Variation,
    RelatedProduct,
    Specification
)

from .serializers import (
    TypeSerializer,
    BrandSerializer,
    CategorySerializer,
    CategoryListSerializer,
    SubCategorySerializer,
    AttributeSerializer,
    AttributeListSerializer
)

class TypeView(viewsets.ModelViewSet):
    queryset = Type.objects.all()
    serializer_class = TypeSerializer
    parser_classes = [MultiPartParser, RequestParser]

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        image_instance = instance.image
        with transaction.atomic():
            if image_instance:
                image_instance.delete()
                instance.image = None
            self.perform_destroy(instance)
        return Response(status=status.HTTP_204_NO_CONTENT)


class BrandView(viewsets.ModelViewSet):
    queryset = Brand.objects.all()
    serializer_class = BrandSerializer
    parser_classes = [MultiPartParser, RequestParser]

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        image_instance = instance.image
        with transaction.atomic():
            if image_instance:
                image_instance.delete()
                instance.image = None
            self.perform_destroy(instance)
        return Response(status=status.HTTP_204_NO_CONTENT)


class CategoryView(viewsets.ModelViewSet):
    queryset = Category.objects.all()
    serializer_class = CategorySerializer
    parser_classes = [MultiPartParser, RequestParser]

    @action(detail=False, methods=['get'])
    def get_all(self, request, *args, **kwargs):
        data = self.get_queryset()
        serializer = CategoryListSerializer(data, many=True)
        headers = self.get_success_headers(serializer.data)
        return Response(serializer.data,status=status.HTTP_200_OK, headers=headers)


class SubCategoryView(viewsets.ModelViewSet):
    queryset = SubCategory.objects.all()
    serializer_class = SubCategorySerializer
    parser_classes = [MultiPartParser, RequestParser]


class AttributeView(viewsets.ModelViewSet):
    queryset = Attribute.objects.all()
    serializer_class = AttributeSerializer
    parser_classes = [MultiPartParser, RequestParser]

    def get_all(self,request, *args, **kwargs):
        attributes = Attribute.objects.prefetch_related('attribute_values').all()
        serializer = AttributeListSerializer(attributes, many=True)
        headers = self.get_success_headers(serializer.data)
        return Response(serializer.data, status=status.HTTP_200_OK, headers=headers)
