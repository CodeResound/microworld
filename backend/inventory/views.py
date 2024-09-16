from rest_framework import viewsets
from rest_framework.response import Response
from rest_framework import status
from rest_framework.parsers import MultiPartParser
from rest_framework.decorators import action
from django.db import transaction
from rest_framework.views import APIView

from microcentral.middlewares.parsers import RequestParser
from microcentral.handlers.errorHandler.api_exceptions import SanitizerException
from microcentral.middlewares.pagination import CustomPagination

from .models import (
    Base,
    Type,
    Brand,
    Category,
    SubCategory,
    Attribute,
    AttributeValue,
    Product,
    Variation,
    RelatedProduct,
    Specification
)

from .serializers import (
    BaseSerializer,
    TypeSerializer,
    BrandSerializer,
    CategorySerializer,
    CategoryListSerializer,
    SubCategorySerializer,
    AttributeSerializer,
    AttributeListSerializer,
    AttributeValueSerializer,
    ProductSerializer,
    ProductListSerializer,
    ProductRetrieveSerializer,
    BaseInfoUpdateSerializer,
    ToggleMarkSerializer,
    ToggleStatusSerializer,
    ImageUpdateSerializer,
    RelatedProductSerializer,
    VariationSerializer, 
    SpecificationSerializer 
)

from .sanitizers import Sanitize

from microcentral.handlers.errorHandler.api_exceptions import SanitizerException

class BaseView(viewsets.ModelViewSet):
    queryset = Base.objects.all()
    serializer_class = BaseSerializer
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


class AttributeValueView(viewsets.ModelViewSet):
    queryset = AttributeValue.objects.all()
    serializer_class = AttributeValueSerializer
    parser_classes = [MultiPartParser, RequestParser]

    def list(self, request, *args, **kwargs):
        attribute_id = self.request.query_params.get('attribute_id', None)
        if attribute_id is None:
            raise SanitizerException()
        self.queryset = AttributeValue.objects.filter(attribute__id=attribute_id)
        return super().list(request, *args, **kwargs)


class ProductView(viewsets.ModelViewSet):
    queryset = Product.objects.all()
    serializer_class = ProductSerializer
    pagination_class = CustomPagination
    parser_classes = [MultiPartParser, RequestParser]

    def get_serializer_class(self):
        if self.action == 'list':
            return ProductListSerializer
        if self.action == 'retrieve':
            return ProductRetrieveSerializer
        return ProductSerializer
    
    def get_queryset(self):
        if self.action == 'list':
            return Product.objects.filter(status=True).order_by('id')
        return super().get_queryset()
    
    def create(self, request, *args, **kwargs):
        sanitized_data = Sanitize.create_product(request=request)
        serializer = self.get_serializer(data=sanitized_data)
        serializer.is_valid(raise_exception=True)
        self.perform_create(serializer)
        headers = self.get_success_headers(serializer.data)
        return Response(status=status.HTTP_201_CREATED, headers=headers)

    def partial_update(self, request, *args, **kwargs):
        instance = self.get_object()
        serializer = BaseInfoUpdateSerializer(instance, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        self.perform_update(serializer)
        headers = self.get_success_headers(serializer.data)
        return Response(status=status.HTTP_200_OK, headers=headers)

    def list_disabled(self, request, *args, **kwargs):
        queryset = Product.objects.filter(status=False).order_by('id')
        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = ProductListSerializer(page, many=True)
            return self.get_paginated_response(serializer.data)

        serializer = ProductListSerializer(queryset, many=True)
        headers = self.get_success_headers(serializer.data)
        return Response(serializer.data, status=status.HTTP_200_OK, headers=headers)
    
    def list_marked(self, request, *args, **kwargs):
        queryset = Product.objects.filter(mark=True).order_by('id')
        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = ProductListSerializer(page, many=True)
            return self.get_paginated_response(serializer.data)
        serializer = ProductListSerializer(queryset, many=True)
        headers = self.get_success_headers(serializer.data)
        return Response(serializer.data,status=status.HTTP_200_OK, headers=headers)
    
    def disable_product(self, request, *args, **kwargs):
        instance = self.get_object()
        serializer = ToggleStatusSerializer(instance, data=request.data)
        serializer.is_valid(raise_exception=True)
        self.perform_update(serializer)
        headers = self.get_success_headers(serializer.data)
        return Response(serializer.data, status=status.HTTP_200_OK, headers=headers)
    

    def toggle_mark(self, request, *args, **kwargs):
        instance = self.get_object()
        serializer = ToggleMarkSerializer(instance, data=request.data)
        serializer.is_valid(raise_exception=True)
        self.perform_update(serializer)
        headers = self.get_success_headers(serializer.data)
        return Response(status=status.HTTP_200_OK, headers=headers)

    def update_image(self, request, *args, **kwargs):
        instance = self.get_object()
        serializer = ImageUpdateSerializer(instance, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        self.perform_update(serializer)
        headers = self.get_success_headers(serializer.data)
        return Response(status=status.HTTP_200_OK, headers=headers)

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        thumbnail_instance = instance.thumbnail
        showcase1_instance = instance.showcase1
        showcase2_instance = instance.showcase2
        showcase3_instance = instance.showcase3
        showcase4_instance = instance.showcase4

        with transaction.atomic():
            if thumbnail_instance:
                thumbnail_instance.delete()
                instance.thumbnail = None
            
            if showcase1_instance:
                showcase1_instance.delete()
                instance.showcase1 = None
            
            if showcase2_instance:
                showcase2_instance.delete()
                instance.showcase2 = None

            if showcase3_instance:
                showcase3_instance.delete()
                instance.showcase3 = None

            if showcase4_instance:
                showcase4_instance.delete()
                instance.showcase4 = None

            self.perform_destroy(instance)
        return Response(status=status.HTTP_204_NO_CONTENT)

class RelatedProductView(viewsets.ModelViewSet):
    queryset = RelatedProduct.objects.all()
    serializer_class = RelatedProductSerializer
    parser_classes = [MultiPartParser, RequestParser]

class VariationView(viewsets.ModelViewSet):
    queryset = Variation.objects.all()
    serializer_class = VariationSerializer
    parser_classes = [MultiPartParser, RequestParser]

    @transaction.atomic
    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        instance.delete()
        interchanged_instance = Variation.objects.filter(parent_product=instance.child_product, child_product=instance.parent_product).first()
        if interchanged_instance:
            interchanged_instance.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class UpdateProductAttributeView(APIView):
    @transaction.atomic
    def post(self, request, pk):
        product = Product.objects.get(pk=pk)
        sanitized_data = Sanitize.update_product_attribute(request=request)

        add_attribute_ids = sanitized_data.get('add_attribute_ids', [])
        remove_attribute_ids = sanitized_data.get('remove_attribute_ids', [])
        
        if add_attribute_ids is not []:
            attributes_to_add = AttributeValue.objects.filter(id__in=add_attribute_ids)
            product.attributes.add(*attributes_to_add)
        
        if remove_attribute_ids is not []:
            attributes_to_remove = product.attributes.filter(id__in=remove_attribute_ids)
            product.attributes.remove(*attributes_to_remove)

        return Response(status=status.HTTP_200_OK)

class SpecificationView(viewsets.ModelViewSet):
    queryset = Specification.objects.all()
    serializer_class = SpecificationSerializer
    parser_classes = [MultiPartParser, RequestParser]
    