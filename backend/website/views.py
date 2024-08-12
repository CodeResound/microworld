import json
from rest_framework import viewsets
from rest_framework.response import Response
from rest_framework import status

from django.db.models import Q
from decimal import Decimal
from collections import defaultdict

from inventory.models import (
    Product,
    ProductAttribute,
    Type,
    Brand,
    AttributeValue
    )

from .serializers import (
    ProductPageSerializer,
    ProductGeneralPageSerializer,
    AttributeValueSerializer
    )

from inventory.serializers import (
    TypeSerializer,
    BrandSerializer
)

from microcentral.middlewares.pagination import CustomPagination

class ProductPageView(viewsets.ModelViewSet):
    queryset = Product.objects.all()
    serializer_class = ProductPageSerializer
    authentication_classes = []


class SearchView(viewsets.ModelViewSet):
    pagination_class = CustomPagination
    authentication_classes = []

    def auto_complete(self, request, *args, **kwargs):
        queryset = Product.objects.filter(status=True).values_list('shortname', flat=True)
        shortname = list(queryset)
        return Response(shortname, status=status.HTTP_200_OK)
    
    def get_filter_options(self, request, *args,**kwargs):
        query = request.query_params.get('query','')
        sort_param = request.query_params.get('sort','default')

        if not query:
            return Response({}, status=status.HTTP_200_OK)


        sort_options = {
            'release_date_desc' : '-release_date',
            'release_date_asc' : 'release_date',
            'rating' : '-rating',
            'price_desc' : '-price',
            'price_asc' : 'price',
            'default' : 'id'
        }

        sort_field = sort_options.get(sort_param,'id')
        
        queryset = Product.objects.filter(
            Q(status=True) |
            Q(name__icontains=query) |
            Q(shortname__icontains=query) |
            Q(tags__contains=query.lower())
        ).distinct().order_by(sort_field)

        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = ProductGeneralPageSerializer(page, many=True)
            headers = self.get_success_headers(serializer.data)
            return self.get_paginated_response(serializer.data)

        serializer = ProductGeneralPageSerializer(queryset, many=True)
        headers = self.get_success_headers(serializer.data)
        return Response(serializer.data, status=status.HTTP_200_OK, headers=headers)

    def search(self, request, *args, **kwargs):
        query = request.query_params.get('query', '')
        type_param = request.query_params.get('type', None)
        brand_param = request.query_params.get('brand', None)
        min_price = request.query_params.get('min_price', None)
        max_price = request.query_params.get('max_price', None)
        rating = request.query_params.get('rating', None)
        filter = request.query_params.get('filter', None)
        sort_param = request.query_params.get('sort','default')

        if not query:
            return Response({}, status=status.HTTP_200_OK)


        sort_options = {
            'release_date_desc' : '-release_date',
            'release_date_asc' : 'release_date',
            'rating' : '-rating',
            'price_desc' : '-price',
            'price_asc' : 'price',
            'default' : 'id'
        }

        sort_field = sort_options.get(sort_param,'id')
        
        product_queryset = Product.objects.filter(
            Q(status=True) |
            Q(name__icontains=query) |
            Q(shortname__icontains=query) |
            Q(tags__contains=query.lower())
        ).distinct().order_by(sort_field)

        if type_param is not None and type_param != '':
            product_queryset = product_queryset.filter(Q(type=type_param))
        
        if brand_param is not None and brand_param != '':
            product_queryset = product_queryset.filter(Q(brand=brand_param))

        if min_price is not None and min_price != '':
            try:
                min_price = Decimal(min_price)
            except Exception as e:
                return Response({}, status=status.HTTP_200_OK)
        
        if max_price is not None and max_price != '':
            try:
                max_price = Decimal(max_price)
            except Exception as e:
                return Response({}, status=status.HTTP_200_OK)

        if rating is not None and rating !='':
            try:
                rating = float(rating)
            except Exception as e:
                return Response({}, status=status.HTTP_200_OK)

        if min_price is not None and max_price is not None:
            product_queryset = product_queryset.filter(Q(price__gte=min_price) & Q(price__lte=max_price))
        
        if rating is not None and rating != '':
            product_queryset = product_queryset.filter(Q(rating__gte=rating))
        

        if filter is not None:
            try:
                filter_list = json.loads(filter)
                if not isinstance(filter_list, list):
                    return Response({}, status=status.HTTP_200_OK)
                for index , item in enumerate(filter_list):
                    try:
                        filter_list[index] = int(item)
                    except Exception as e:
                        return Response({}, status=status.HTTP_200_OK)
            except Exception as e:
                return Response({}, status=status.HTTP_200_OK)

            compare_distinct_product_id = set(product_queryset.values_list('id', flat=True))

            for item in filter_list:
                filtered_products = ProductAttribute.objects.filter(attribute_value=item)
                distinct_filtered_product_id = set(filtered_products.values_list('product', flat=True))
                compare_distinct_product_id = compare_distinct_product_id.intersection(distinct_filtered_product_id)
            list_merged_filtered_product = list(compare_distinct_product_id)     
            product_queryset = product_queryset.filter(Q(id__in=list_merged_filtered_product))

        page = self.paginate_queryset(product_queryset)
        pagination_data = None
        if page is not None:
            product_serializer = ProductGeneralPageSerializer(page, many=True)
            paginated_response = self.get_paginated_response(product_serializer.data)
            pagination_data = paginated_response.data['pagination']
        else:
            product_serializer = ProductGeneralPageSerializer(product_queryset, many=True)
            
        distinct_type = set(product_queryset.values_list('type', flat=True))
        list_distinct_type = list(distinct_type)

        distinct_brand = set(product_queryset.values_list('brand', flat=True))
        list_distinct_brand = list(distinct_brand)

        distinct_product_id = list(product_queryset.values_list('id', flat=True))

        type_panel = Type.objects.filter(id__in=list_distinct_type)
        type_serializer = TypeSerializer(type_panel, many=True)

        brand_panel = Brand.objects.filter(id__in=list_distinct_brand)
        brand_serializer = BrandSerializer(brand_panel, many=True)

        merged_attribute_value = ProductAttribute.objects.none()

        for item in distinct_product_id:
            product_attribute_value =ProductAttribute.objects.filter(
                product = item
            )
            merged_attribute_value = product_attribute_value.union(merged_attribute_value)

        attribute_value = list(merged_attribute_value.values_list('attribute_value', flat=True))
        attribute_value_queryset = AttributeValue.objects.filter(id__in=attribute_value)
        attribute_value_serializer = AttributeValueSerializer(attribute_value_queryset, many=True)

        grouped_attribute_values = defaultdict(lambda: {'values':[]})
        for attribute_value in attribute_value_serializer.data:
            attribute_details = attribute_value.pop('attribute')
            attribute_id = attribute_details['id']
            grouped_attribute_values[attribute_id]['attribute'] = attribute_details
            grouped_attribute_values[attribute_id]['values'].append(attribute_value)
        
        grouped_attribute_values_list = [{'id': key, **value} for key, value in grouped_attribute_values.items()]
        headers = self.get_success_headers(product_serializer.data)
    
        response_data = {
            'pagination' : pagination_data if pagination_data else None,
            'results' : product_serializer.data,
            'type_panel' : type_serializer.data,
            'filter_panel' : grouped_attribute_values_list,
            'brand_panel' : brand_serializer.data
        }

        return Response(response_data, status=status.HTTP_200_OK, headers=headers)

