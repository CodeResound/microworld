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


#------------------------------------------------------------------------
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

#-------------------------------------------------------------------------


class AttributeSerializer(serializers.ModelSerializer):
    class Meta:
        model = Attribute
        fields = '__all__'


class AttributeValueSerializer(serializers.ModelSerializer):
    class Meta:
        model = AttributeValue
        fields = '__all__'


#--------------------------------------------------------------------------
#Attribute List Serializer

class AttributeListSerializer(serializers.ModelSerializer):
    attribute_values = AttributeValueSerializer(many=True, read_only=True)
    class Meta:
        model = Attribute
        fields = ['id', 'name', 'attribute_values']

#---------------------------------------------------------------------------

class FilterGroupSerializer(serializers.ModelSerializer):
    class Meta:
        model = FilterGroup
        fields = '__all__'


class FilterAttributeSerializer(serializers.ModelSerializer):
    class Meta:
        model = FilterAttribute
        fields = '__all__'

    def create(self, validated_data):
        filter_group = validated_data.get('filter_group')
        attribute = validated_data.get('attribute')
        status = validated_data.get('status')
        obj, created = FilterAttribute.objects.update_or_create(
            filter_group=filter_group, attribute=attribute, status=status
        )
        return obj

#----------------------------------------------------------------------------
# FilterAttribute and FilterGroup Custom Serializer

class FilterGroupGeneralListSerializer(serializers.ModelSerializer):
    type = serializers.SerializerMethodField(read_only=True)

    class Meta:
        model = FilterGroup
        fields = ['id', 'type']
    
    def get_type(self, obj):
        return {"id": obj.type.id, "name": obj.type.name}


class FilterAttributeListSerializer(serializers.ModelSerializer):
    attribute = AttributeSerializer(read_only=True)

    class Meta:
        model = FilterAttribute
        fields = "__all__"


class FilterGroupListSerializer(serializers.ModelSerializer):
    type = TypeSerializer(read_only=True)
    attribute = serializers.SerializerMethodField()
    attribute_value = serializers.SerializerMethodField()

    class Meta:
        model = FilterGroup
        fields = '__all__'
    
    def get_attribute(self, instance):
        filtered_attribute = FilterAttribute.objects.filter(filter_group=instance)
        return FilterAttributeListSerializer(filtered_attribute, many=True).data

    def get_attribute_value(self, instance):
        filtered_attribute_value = FilterOption.objects.filter(
            filter_group = instance
        )
        return FilterOptionListSerializer(filtered_attribute_value, many=True).data

#--------------------------------------------------------------------------------

class FilterOptionSerializer(serializers.ModelSerializer):
    class Meta:
        model = FilterOption
        fields = '__all__'
    
    def create(self, validated_data):
        filter_group = validated_data.get('filter_group')
        attribute_value = validated_data.get('attribute_value')
        priority = validated_data.get('priority', 0)
        obj, created = FilterOption.objects.update_or_create(
            filter_group = filter_group,
            attribute_value = attribute_value,
            priority = priority,
            defaults= {'status': True},
        )
        return obj

#-----------------------------------------------------------------------------------

class FilterOptionListSerializer(serializers.ModelSerializer):
    attribute_value = AttributeValueSerializer(read_only=True)

    class Meta:
        model = FilterOption
        fields = '__all__'

#-----------------------------------------------------------------------------------