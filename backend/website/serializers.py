from rest_framework import serializers

from inventory.models import (
    Product,
    Attribute,
    AttributeValue
)

from inventory.serializers import (
    SpecificationRetrieveSerializer,
    VariationRetrieveSerializer,
    RelatedProductRetrieveSerializer,
    BrandSerializer,
    CategorySerializer,
    SubCategorySerializer
)


class ProductPageSerializer(serializers.ModelSerializer):
    specifications = SpecificationRetrieveSerializer(many=True, read_only=True)
    variations = VariationRetrieveSerializer(many=True, read_only=True)
    related_product = RelatedProductRetrieveSerializer(many=True, read_only=True)
    category = CategorySerializer(read_only=True)
    subcategory = SubCategorySerializer(read_only=True)
    brand = BrandSerializer(read_only=True)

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
            'type',
            'category',
            'subcategory',
            'brand',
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
            'specifications',
            'variations',
            'related_product',
            'release_date',
            'has_warranty',
            'warranty',
            'has_guarantee',
            'guarantee',
        ]
    
    def to_representation(self, instance):
        if not instance.status:
            return {'type':'UnAuthorized Error','message':'This Product is Unauthorized For Sale.'}
        return super().to_representation(instance)


class ProductGeneralPageSerializer(serializers.ModelSerializer):
    class Meta:
        model = Product
        fields = [
            'id',
            'shortname',
            'thumbnail',
            'name',
            'price',
            'discount',
            'discount_percent',
            'rating',
            'views'
        ]


class AttributeSerializer(serializers.ModelSerializer):
    class Meta:
        model = Attribute
        fields = '__all__'


class AttributeValueSerializer(serializers.ModelSerializer):
    attribute = AttributeSerializer()
    class Meta:
        model = AttributeValue
        fields = '__all__'