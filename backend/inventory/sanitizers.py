import json
import bleach
from microcentral.utility.helpers import SanitizeFields
from microcentral.handlers.errorHandler.api_exceptions import SanitizerException

class Sanitize:
    @staticmethod
    def create_product(request):
        expected_fields = [
            'shortname',
            'meta_keyphrase',
            'meta_description',
            'name',
            'description',
            'price',
            'discount',
            'in_stock',
            'status',
            'type',
            'brand',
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
            'rating',
            'mark',
            'attributes',
            'release_date',
            'has_warranty',
            'warranty',
            'has_guarantee',
            'guarantee',
            'threshold',
            'notify_onlow',
            'specifications',
        ]

        filtered_data = SanitizeFields.filter(request=request, expected_fields=expected_fields)

        tags = filtered_data.pop('tags', None)
        if tags is not None:
            try:
                tags_list = json.loads(tags)
                if not isinstance(tags_list, list):
                    raise SanitizerException('Invalid Data Format. Expected a List for Tags')
                
                if not all(isinstance(item, str) for item in tags_list):
                    raise SanitizerException('Invalid Data Format. Expected a String for Each Tags Instance')
            except (json.JSONDecodeError, TypeError) as e:
                raise SanitizerException(f'Invalid Tags Format For Product Create. Please Contact Support.- {e}')
            filtered_data['tags'] = tags_list
        
        attributes = filtered_data.pop('attributes', None)
        if attributes is not None:
            try:
                attribute_list = json.loads(attributes)
                if not isinstance(attribute_list, list):
                    raise SanitizerException('Invalid Data Format. Expected a List for Attributes.')
                if not all(isinstance(item, dict) for item in attribute_list):
                    raise SanitizerException('Invalid Data Format. Expected a Dictionary for Each Attribute Instance')
            except (json.JSONDecodeError, TypeError) as e:
                raise SanitizerException('Invalid Attributes Format For Product Create. Please Contact Support')
            filtered_data['attributes'] = attribute_list
        
        specifications = filtered_data.pop('specifications', None)
        if specifications is not None:
            try:
                specifications_dict = json.loads(specifications)
                if not isinstance(specifications_dict, dict):
                    raise SanitizerException('Invalid Data Format. Expected a Dictionary for Specifications.')
                
                template_content = specifications_dict.get('template', None)
                if template_content is None:
                    raise SanitizerException('Invalid Data Format. Expected a Dictionary for Specifications.')
                cleaned_template = bleach.clean(template_content)
                specifications_dict['template'] = cleaned_template
            except (json.JSONDecodeError, TypeError) as e:
                raise SanitizerException(f'Invalid Specification Format For Product Create. Please Contact Support - {e}')
            filtered_data['specifications'] = specifications_dict
        
        return filtered_data
    
    @staticmethod
    def update_product_attribute(request):
        expected_fields = [
            'add_attribute_ids',
            'remove_attribute_ids'
        ]

        filtered_data = SanitizeFields.filter(request=request, expected_fields=expected_fields)

        add_attribute_ids = filtered_data.pop('add_attribute_ids', None)
        if add_attribute_ids is not None:
            try:
                add_attribute_list = json.loads(add_attribute_ids)
                if not isinstance(add_attribute_list, list):
                    raise SanitizerException('Invalid Format. Expected a List For Attribute Ids.')
                
                try:
                    add_attribute_list_int = [int(item) for item in add_attribute_list]
                except ValueError:
                    raise SanitizerException('Invalid Data. Expected Type Castable Value. Contact Support.')
                
            except (json.JSONDecodeError, TypeError) as e:
                raise SanitizerException(f'Invalid Format. Attribute Ids Create. Please Contact Support-{str(e)}')

            filtered_data['add_attribute_ids'] = add_attribute_list_int
        
        remove_attribute_ids = filtered_data.pop('remove_attribute_ids', None)
        if remove_attribute_ids is not None:
            try:
                remove_attribute_list = json.loads(remove_attribute_ids)
                if not isinstance(remove_attribute_list, list):
                    raise SanitizerException('Invalid Format. Expected a List For Attribute Ids.')
                try:
                    remove_attribute_list_int = [int(item) for item in remove_attribute_list]
                except ValueError:
                    raise SanitizerException('Invalid Data. Expected Type Castable Value. Please Contact Support')
            except (json.JSONDecodeError, TypeError) as e:
                raise SanitizerException(f'Invalid Format. Attribute Ids Remove. Please Contact Support')
            
            filtered_data['remove_attribute_ids'] = remove_attribute_list_int
        
        return filtered_data
