from django.db import models
from microcentral.models import DateTimeModel
from django.db.models import F

class Type(models.Model):
    name = models.CharField(max_length=50, unique=True)
    image = models.ImageField(upload_to='type/')

    class Meta:
        db_table = 'type'


class Brand(models.Model):
    name = models.CharField(max_length=50, unique=True)
    image = models.ImageField(upload_to='brand/')

    class Meta:
        db_table = 'brand'


class Category(models.Model):
    type = models.ForeignKey(Type, on_delete=models.RESTRICT)
    brand = models.ForeignKey(Brand, on_delete=models.RESTRICT)
    name = models.CharField(max_length=50)

    class Meta:
        db_table = 'category'
        unique_together = [('type','name')]


class SubCategory(models.Model):
    category = models.ForeignKey(Category, on_delete=models.RESTRICT, related_name='subcategory')
    name = models.CharField(max_length=50)

    class Meta:
        db_table = 'subcategory'
        unique_together = [{'category','name'}]


class Attribute(models.Model):
    name = models.CharField(max_length=100, unique=True)
    
    class Meta:
        db_table = 'attribute'


class AttributeValue(models.Model):
    attribute = models.ForeignKey(Attribute, on_delete=models.RESTRICT, related_name='attrval')
    value = models.CharField(max_length=100)

    class Meta:
        db_table = 'attribute_value'
        unique_together = [{'attribute','value'}]


class FilterGroup(models.Model):
    type = models.OneToOneField(Type, on_delete=models.RESTRICT)
    attribute = models.ManyToManyField(Attribute, through='FilterAttribute')
    attribute_value = models.ManyToManyField(AttributeValue, through='FilterOption')

    class Meta:
        db_table = 'filter_group'


class FilterAttribute(models.Model):
    filter_group = models.ForeignKey(FilterGroup, on_delete=models.RESTRICT)
    attribute = models.ForeignKey(Attribute, on_delete=models.RESTRICT)
    status = models.BooleanField(default=True)

    class Meta:
        db_table = 'filter_attribute'


class FilterOption(models.Model):
    filter_group = models.ForeignKey(FilterGroup, on_delete=models.RESTRICT)
    attribute_value = models.ForeignKey(AttributeValue, on_delete=models.RESTRICT)
    priority = models.PositiveSmallIntegerField(default=0)
    status = models.BooleanField(default=True)

    class Meta:
        db_table = 'filter_option'


from django.db import models
from microcentral.models import DateTimeModel
from django.db.models import F

class Type(models.Model):
    name = models.CharField(max_length=50, unique=True)
    image = models.ImageField(upload_to='type/')

    class Meta:
        db_table = 'type'


class Brand(models.Model):
    name = models.CharField(max_length=50, unique=True)
    image = models.ImageField(upload_to='brand/')
    
    class Meta:
        db_table = "brand"


class Category(models.Model):
    type = models.ForeignKey(Type, on_delete=models.RESTRICT)
    brand = models.ForeignKey(Brand, on_delete=models.RESTRICT)
    name = models.CharField(max_length=50)
    
    class Meta:
        db_table = 'category'
        unique_together = [("type","brand","name")]


class SubCategory(models.Model):
    category = models.ForeignKey(Category, on_delete=models.RESTRICT, related_name='subcategory')
    name = models.CharField(max_length=50)

    class Meta:
        db_table = "subcategory"
        unique_together = [("category","name")]


class Attribute(models.Model):
    name = models.CharField(max_length=100, unique=True)
    class Meta:
        db_table = "attribute"


class AttributeValue(models.Model):
    attribute = models.ForeignKey(Attribute, on_delete=models.RESTRICT, related_name='attrval')
    value = models.CharField(max_length=100)
    
    class Meta:
        db_table = 'attribute_value'
        unique_together = [("attribute","value")]


class FilterGroup(models.Model):
    type = models.OneToOneField(Type, on_delete=models.RESTRICT)
    attribute = models.ManyToManyField(Attribute, through='FilterAttribute')
    attribute_value = models.ManyToManyField(AttributeValue, through='FilterOption')

    class Meta:
        db_table = "filter_group"


class FilterAttribute(models.Model):
    filter_group = models.ForeignKey(FilterGroup, on_delete=models.RESTRICT)
    attribute = models.ForeignKey(Attribute, on_delete=models.RESTRICT)
    status = models.BooleanField(db_column='status', default=True)

    class Meta:
        db_table = "filter_attribute"


class FilterOption(models.Model):
    filter_group = models.ForeignKey(FilterGroup, on_delete=models.RESTRICT)
    attribute_value = models.ForeignKey(AttributeValue, on_delete=models.RESTRICT)
    priority = models.PositiveSmallIntegerField(default=0)
    status = models.BooleanField(db_column='status', default=True)

    class Meta:
        db_table = "filter_option"


class Product(DateTimeModel):
    shortname = models.CharField(max_length=100)
    meta_keyphrase = models.CharField(max_length=100, blank=True, null=True)
    meta_description = models.CharField(max_length=2047, blank=True, null=True)
    name = models.CharField(max_length=255, unique=True)
    description = models.CharField(max_length=2047)
    price = models.DecimalField(max_digits=15, decimal_places=2)
    discount = models.DecimalField(max_digits=15, decimal_places=2, blank=True, null=True)
    discount_percent = models.GeneratedField(
        expression = (F("discount") / F("price")) * 100,
        output_field = models.DecimalField(max_digits=15, decimal_places=2),
        db_persist = True 
    )
    in_stock = models.PositiveSmallIntegerField(default=1)
    status = models.BooleanField(default=True)
    type = models.ForeignKey(Type, on_delete=models.RESTRICT)
    brand = models.ForeignKey(Brand, on_delete=models.RESTRICT)
    category = models.ForeignKey(Category, on_delete=models.RESTRICT)
    subcategory = models.ForeignKey(SubCategory, on_delete=models.RESTRICT)
    youtubelink = models.CharField(max_length=2083)
    thumbnail = models.ImageField(upload_to="product/")
    meta_thumbnail = models.CharField(max_length=50, blank=True, null=True)
    showcase1 = models.ImageField(upload_to="product/")
    meta_showcase1 = models.CharField(max_length=50, blank=True, null=True)
    showcase2 = models.ImageField(upload_to="product/")
    meta_showcase2 = models.CharField(max_length=50, blank=True, null=True)
    showcase3 = models.ImageField(upload_to="product/")
    meta_showcase3 = models.CharField(max_length=50, blank=True, null=True)
    showcase4 = models.ImageField(upload_to="product/")
    meta_showcase4 = models.CharField(max_length=50, blank=True, null=True)
    tags = models.JSONField()
    views = models.IntegerField(blank=True, null=True, default= 0)
    rating = models.DecimalField(max_digits=2, decimal_places=1, blank=True, null=True, default=0)
    mark = models.BooleanField(db_column='mark', default=True)
    attributes = models.ManyToManyField(AttributeValue, through="ProductAttribute")
    release_date = models.CharField(max_length=4)
    has_warranty = models.BooleanField()
    warranty = models.CharField(max_length=10)
    has_guarantee = models.BooleanField()
    guarantee = models.CharField(max_length=10)
    total_sold = models.PositiveSmallIntegerField(default=0)
    threshold = models.PositiveIntegerField(default=5)
    notify_onlow = models.BooleanField(default=False)
    
    class Meta:
        db_table = 'product'


class ProductAttribute(models.Model):
    product= models.ForeignKey(Product, on_delete = models.RESTRICT)
    attribute_value = models.ForeignKey(AttributeValue, on_delete= models.RESTRICT)
    class Meta:
        db_table = "product_attribute"


class Variation(models.Model):
    parent_product = models.ForeignKey(Product, on_delete=models.RESTRICT, related_name="variations")
    attribute = models.ForeignKey(Attribute, on_delete=models.RESTRICT)
    attribute_value = models.ForeignKey(AttributeValue, on_delete =models.RESTRICT)
    child_product = models.ForeignKey(Product, on_delete=models.RESTRICT)

    class Meta:
        db_table = "product_variation"
        unique_together = [('parent_product','attribute_value','child_product')]  


class Specification(models.Model):
    id = models.BigAutoField(primary_key=True)
    product = models.ForeignKey(Product, on_delete=models.RESTRICT, related_name='specifications')
    template = models.TextField()

    class Meta:
        db_table = "specification"

class RelatedProduct(models.Model):
    id = models.BigAutoField(primary_key=True)
    parent_product = models.ForeignKey(Product, on_delete= models.RESTRICT, related_name="related_product")
    child_product = models.ForeignKey(Product, on_delete=models.RESTRICT, related_name='related_child_product')
    
    class Meta:
        db_table = "related_product"