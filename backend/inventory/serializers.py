import re

from rest_framework import serializers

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

from microcentral.utility.helpers import ImageSanitizer

class TypeSerializer(serializers.ModelSerializer):
    image = serializers.ImageField(required=False)
    class Meta:
        model = Type
        fields = '__all__'

    def validate_image(self, image):
        image_sanitizer = ImageSanitizer()
        new_name = image_sanitizer.generate_unique_name(file_name=image.name)
        image_sanitizer.validate_image(image)
        image.name = new_name
        return image

    def update(self, instance, validated_data):
        image = validated_data.pop('image', None)
        if image is not None:
            instance.image.delete()
            instance.image = image
            instance.save()
        return super().update(instance, validated_data)


class BrandSerializer(serializers.ModelSerializer):
    image = serializers.ImageField(required=False)
    class Meta:
        model = Brand
        fields = '__all__'
    
    def validate_image(self, image):
        image_sanitizer = ImageSanitizer()
        new_name = image_sanitizer.generate_unique_name(file_name=image.name)
        image_sanitizer.validate_image(image)
        image.name = new_name
        return image

    def update(self, instance, validated_data):
        image = validated_data.pop('image', None)
        if image is not None:
            instance.image.delete()
            instance.image = image
            instance.save()
        return super().update(instance, validated_data)


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = '__all__'


class SubCategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = SubCategory
        fields = '__all__'


#--------------------------------------------------------
#Category List Serializer

class SubCategoryListSerializer(serializers.ModelSerializer):
    class Meta:
        model = SubCategory
        fields = ['id', 'name']

class CategoryListSerializer(serializers.ModelSerializer):
    subcategory = SubCategoryListSerializer(many=True, read_only=True)
    class Meta:
        model = Category
        fields = ['id', 'type','brand', 'name', 'subcategory']

#--------------------------------------------------------


class AttributeSerializer(serializers.ModelSerializer):
    class Meta:
        model = Attribute
        fields = '__all__'


class AttributeValueSerializer(serializers.ModelSerializer):
    class Meta:
        model = AttributeValue
        fields = '__all__'


#---------------------------------------------------------
class AttributeListSerializer(serializers.ModelSerializer):
    attribute_values = AttributeValueSerializer(many=True, read_only=True)
    class Meta:
        model = Attribute
        fields = ['id', 'name', 'attribute_values']
#---------------------------------------------------------