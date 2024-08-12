from rest_framework import serializers

from .models import (
    Company,
    BusinessTime
)

from microcentral.utility.helpers import ImageSanitizer

class CompanySerializer(serializers.ModelSerializer):
    ceo_image = serializers.ImageField(required=False)
    logo_white = serializers.ImageField(required=False)
    logo_black = serializers.ImageField(required=False)
    logo = serializers.ImageField(required=False)
    store_image = serializers.ImageField(required=False)

    def validate_ceo_image(self, image):
        image_sanitizer = ImageSanitizer()
        new_name = image_sanitizer.generate_unique_name(file_name=image.name)
        image_sanitizer.validate_image(image)
        image.name = new_name
        return image
    
    def validate_logo_white(self, image):
        image_sanitizer = ImageSanitizer()
        new_name = image_sanitizer.generate_unique_name(file_name=image.name)
        image_sanitizer.validate_image(image)
        image.name = new_name
        return image
    
    def validate_logo_black(self, image):
        image_sanitizer = ImageSanitizer()
        new_name = image_sanitizer.generate_unique_name(file_name=image.name)
        image_sanitizer.validate_image(image)
        image.name = new_name
        return image
    
    def validate_logo(self, image):
        image_sanitizer = ImageSanitizer()
        new_name = image_sanitizer.generate_unique_name(file_name=image.name)
        image_sanitizer.validate_image(image)
        image.name = new_name
        return image
    
    def validate_store_image(self, image):
        image_sanitizer = ImageSanitizer()
        new_name = image_sanitizer.generate_unique_name(file_name=image.name)
        image_sanitizer.validate_image(image)
        image.name = new_name
        return image
    
    class Meta:
        model = Company
        fields = '__all__'
    

    def update(self, instance, validated_data):
        ceo_image = validated_data.pop('ceo_image', None)
        logo_black = validated_data.pop('logo_black', None)
        logo_white = validated_data.pop('logo_white', None)
        logo = validated_data.pop('logo', None)
        store_image = validated_data.pop('store_image', None)

        if ceo_image is not None:
            instance.ceo_image.delete()
            instance.ceo_image = ceo_image
            instance.save()
 
        if logo_black is not None:
            instance.logo_black.delete()
            instance.logo_black = logo_black
            instance.save()
        
        if logo_white is not None:
            instance.logo_white.delete()
            instance.logo_white = logo_white
            instance.save()
        
        if logo is not None:
            instance.logo.delete()
            instance.logo = logo
            instance.save()
        
        if store_image is not None:
            instance.store_image.delete()
            instance.store_image = store_image
            instance.save()
            
        return super().update(instance, validated_data)


class BusinessTimeSerializer(serializers.ModelSerializer):
    class Meta:
        model = BusinessTime
        fields = '__all__'