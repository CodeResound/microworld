import re

from rest_framework import serializers
from django.db import transaction
from collections import defaultdict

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

#-----------------------------------------------------------------------------------
#Filter Option List Serializer
class FilterOptionListSerializer(serializers.ModelSerializer):
    attribute_value = AttributeValueSerializer(read_only=True)

    class Meta:
        model = FilterOption
        fields = '__all__'

#-----------------------------------------------------------------------------------

class SpecificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Specification
        fields = ['template']


class ProductAttributeSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProductAttribute
        fields = ['attribute_value']


class ProductSerializer(serializers.ModelSerializer):
    specifications = SpecificationSerializer(write_only=True, required=False)
    attributes = ProductAttributeSerializer(many=True, write_only=True, required=False)

    thumbnail = serializers.ImageField(required=False)
    showcase1 = serializers.ImageField(required=False)
    showcase2 = serializers.ImageField(required=False)
    showcase3 = serializers.ImageField(required=False)
    showcase4 = serializers.ImageField(required=False)

    def validate_thumbnail(self, image):
        image_sanitizer = ImageSanitizer()
        new_name = image_sanitizer.generate_unique_name(file_name=image.name)
        image_sanitizer.validate_image(image)
        image.name = new_name
        return image

    def validate_showcase1(self, image):
        image_sanitizer = ImageSanitizer()
        new_name = image_sanitizer.generate_unique_name(file_name=image.name)
        image_sanitizer.validate_image(image)
        image.name = new_name
        return image

    def validate_showcase2(self, image):
        image_sanitizer = ImageSanitizer()
        new_name = image_sanitizer.generate_unique_name(file_name=image.name)
        image_sanitizer.validate_image(image)
        image.name = new_name
        return image

    def validate_showcase3(self, image):
        image_sanitizer = ImageSanitizer()
        new_name = image_sanitizer.generate_unique_name(file_name=image.name)
        image_sanitizer.validate_image(image)
        image.name = new_name
        return image

    def validate_showcase4(self, image):
        image_sanitizer = ImageSanitizer()
        new_name = image_sanitizer.generate_unique_name(file_name=image.name)
        image_sanitizer.validate_image(image)
        image.name = new_name
        return image
    
    def validate_youtubelink(self, value):
        regex = re.compile(
            r"(?:https?://)?(?:www\.)?(?:youtube\.com|youtu\.be)/"
            r"(?:watch\?(?:\S*?&)?v=|embed/|v/|.+\?v=)?([\w-]{11})(?:\S*)?"
        )
        if re.match(regex, value):
            return value
        raise serializers.ValidationError(
            {"youtubelink": "Invalid URL. This Youtube Link is not Share Friendly."}
        )
    
    class Meta:
        model = Product
        fields = '__all__'
    
    def validate(self, attrs):
        discount = attrs.get('discount', None)
        if discount is None:
            attrs['discount'] = 0
        return super().validate(attrs)

    @transaction.atomic
    def create(self, validated_data):
        specifications_data = validated_data.pop('specifications', None)
        attribute_data = validated_data.pop('attributes', None)
        product = Product.objects.create(**validated_data)
        if specifications_data is not None:
            Specification.objects.create(product=product, **specifications_data)
        if attribute_data is not None:
            for attr_data in attribute_data:
                ProductAttribute.objects.create(product=product, **attr_data)
        return product

#---------------------------------------------------------------------------------
#Product List and Retrieve Serializer
#Product Toggle, Mark Toggle, Base Info Update, Image Update Serializer

class ProductListSerializer(serializers.ModelSerializer):
    class Meta:
        model = Product
        fields = (
            'id',
            'shortname',
            'price',
            'discount',
            'in_stock',
            'status',
            'type',
            'views',
            'rating',
            'mark',
        )

class SpecificationRetrieveSerializer(serializers.ModelSerializer):
    class Meta:
        model = Specification
        fields = ['id', 'template']

class ChildProductSerializer(serializers.ModelSerializer):
    class Meta:
        model = Product
        fields = (
            'id',
            'thumbnail',
            'shortname',
            'price',
            'discount',
            'in_stock',
            'status',
            'type',
            'views',
            'rating',
        )


class VariationRetrieveSerializer(serializers.ModelSerializer):
    attribute = AttributeSerializer(read_only=True)
    attribute_value = AttributeValueSerializer(read_only=True)
    child_product = ChildProductSerializer(read_only=True)
    class Meta:
        model = Variation
        fields = ['id','attribute','attribute_value','child_product']


class RelatedProductRetrieveSerializer(serializers.ModelSerializer):
    child_product = ChildProductSerializer(read_only=True)
    class Meta:
        model = RelatedProduct
        fields = ['id','parent_product','child_product']


class BrandRetrieveSerializer(serializers.ModelSerializer):
    class Meta:
        model = Brand
        fields  = '__all__'

class CategoryRetrieveSerializer(serializers.ModelSerializer):
    brand = BrandRetrieveSerializer(read_only=True)
    class Meta:
        model = Category
        fields = ['id','brand']

class ProductRetrieveSerializer(serializers.ModelSerializer):
    specifications = SpecificationRetrieveSerializer(many=True, read_only=True)
    grouped_attributes = serializers.SerializerMethodField()
    variations = VariationRetrieveSerializer(many=True, read_only=True)
    related_product = RelatedProductRetrieveSerializer(many=True, read_only=True)
    category = CategoryRetrieveSerializer(read_only=True)

    class Meta:
        model = Product
        fields = [
            'id',
            'shortname',
            'meta_keyphrase',
            'meta_description',
            'name',
            'description',
            'price',
            'discount',
            'discount_percent',
            'in_stock',
            'status',
            'type',
            'category',
            'subcategory',
            'youtubelink',
            'thumbnail',
            'meta_thumbnail',
            'showcase1',
            'meta_showcase1',
            'showcase2',
            'meta_showcase2',
            'showcase3',
            'meta_showcase3',
            'showcase4',
            'meta_showcase4',
            'tags',
            'views',
            'rating',
            'mark',
            'specifications',
            'grouped_attributes',
            'variations',
            'related_product',
            'release_date',
            'has_warranty',
            'warranty',
            'has_guarantee',
            'guarantee',
            'total_sold',
            'threshold',
            'notify_onlow'
        ]
    
    def get_grouped_attributes(self, obj):
        attribute_values = obj.attributes.all()
        grouped_attributes = defaultdict(list)

        for attribute_value in attribute_values:
            attribute_data = {
                "id": attribute_value.id,
                "value": attribute_value.value,
            }
            grouped_attributes[attribute_value.attribute.id].append(attribute_data)

        grouped_attributes_list = []
        for attribute_id, values_list in grouped_attributes.items():
            grouped_attributes_list.append(
                {
                    "attribute": attribute_id,
                    "values": values_list,
                }
            )
        return grouped_attributes_list

class ToggleStatusSerializer(serializers.ModelSerializer):
    class Meta:
        model = Product
        fields = ["status"]


class ToggleMarkSerializer(serializers.ModelSerializer):
    class Meta:
        model = Product
        fields = ['mark']


class BaseInfoUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = Product
        fields = [
            "shortname",
            "meta_keyphrase",
            "meta_description",
            "name",
            "description",
            "price",
            "discount",
            "in_stock",
            "status",
            "type",
            "brand",
            "category",
            "subcategory",
            "youtubelink",
            "tags",
            "mark",
            "release_date"
        ]

class ImageUpdateSerializer(serializers.ModelSerializer):
    thumbnail = serializers.ImageField(required=False)
    showcase1 = serializers.ImageField(required=False)
    showcase2 = serializers.ImageField(required=False)
    showcase3 = serializers.ImageField(required=False)
    showcase4 = serializers.ImageField(required=False)

    def validate_thumbnail(self, image):
        image_sanitizer = ImageSanitizer()
        new_name = image_sanitizer.generate_unique_name(file_name=image.name)
        image_sanitizer.validate_image(image)
        image.name = new_name
        return image

    def validate_showcase1(self, image):
        image_sanitizer = ImageSanitizer()
        new_name = image_sanitizer.generate_unique_name(file_name=image.name)
        image_sanitizer.validate_image(image)
        image.name = new_name
        return image

    def validate_showcase2(self, image):
        image_sanitizer = ImageSanitizer()
        new_name = image_sanitizer.generate_unique_name(file_name=image.name)
        image_sanitizer.validate_image(image)
        image.name = new_name
        return image

    def validate_showcase3(self, image):
        image_sanitizer = ImageSanitizer()
        new_name = image_sanitizer.generate_unique_name(file_name=image.name)
        image_sanitizer.validate_image(image)
        image.name = new_name
        return image

    def validate_showcase4(self, image):
        image_sanitizer = ImageSanitizer()
        new_name = image_sanitizer.generate_unique_name(file_name=image.name)
        image_sanitizer.validate_image(image)
        image.name = new_name
        return image

    class Meta:
        model = Product
        fields = ['thumbnail','showcase1','showcase2','showcase3','showcase4']
    
    def update(self, instance, validated_data):
        thumbnail = validated_data.pop('thumbnail', None)
        showcase1 = validated_data.pop('showcase1', None)
        showcase2 = validated_data.pop('showcase2', None)
        showcase3 = validated_data.pop('showcase3', None)
        showcase4 = validated_data.pop('showcase4', None)

        if thumbnail is not None:
            instance.thumbnail.delete()
            instance.thumbnail = thumbnail
            instance.save()
        
        if showcase1 is not None:
            instance.showcase1.delete()
            instance.showcase1 = showcase1
            instance.save()
        
        if showcase2 is not None:
            instance.showcase2.delete()
            instance.showcase2 = showcase2
            instance.save()
        
        if showcase3 is not None:
            instance.showcase3.delete()
            instance.showcase3 = showcase3
            instance.save()

        if showcase4 is not None:
            instance.showcase4.delete()
            instance.showcase4 = showcase4
            instance.save()

        return super().update(instance, validated_data)
#-----------------------------------------------------------------------------------

class RelatedProductSerializer(serializers.ModelSerializer):
    class Meta:
        model = RelatedProduct
        fields = "__all__"


class VariationSerializer(serializers.ModelSerializer):
    second_child_attribute = serializers.PrimaryKeyRelatedField(queryset=AttributeValue.objects.all(), required=False)
    class Meta:
        model = Variation
        fields = "__all__"
    
    def create(self, validated_data):
        second_child_attribute = validated_data.pop('second_child_attribute', None)
        variation = super().create(validated_data)
        if second_child_attribute:
            child_product = variation.child_product
            parent_product = variation.parent_product

            Variation.objects.create(
                parent_product=child_product,
                attribute=variation.attribute,
                attribute_value=second_child_attribute,
                child_product=parent_product
            )
        
        return variation




    
