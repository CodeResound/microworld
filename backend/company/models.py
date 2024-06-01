import uuid
from django.db import models
from microcentral.models import DateTimeModel



class Users(DateTimeModel):
    
    GENDER_CHOICES = [
        ('M','Male'),
        ('F', 'Female'),
        ('NA','Not Specified')
    ]
    
    ID_TYPE = [
        ('D','Driving License'),
        ('C','Citizenship'),
        ('P','Pan Number'),
        ('PP','Passport')
    ]
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=100)
    image = models.ImageField(upload_to='company/', blank=True, null=True)
    dob = models.DateField(blank=True, null=True)
    gender = models.CharField(max_length=2, choices=GENDER_CHOICES)
    is_married = models.BooleanField(blank=True, null=True)
    address = models.CharField(max_length=100, blank=True, null=True)
    mobile = models.CharField(max_length=15, unique=True)
    email = models.EmailField(unique=True)
    gov_id = models.CharField(max_length=50, blank=True, null=True)
    gov_id_type = models.CharField(max_length=2, choices=ID_TYPE, blank=True, null=True)
    has_account = models.BooleanField(default=False)
    
    class Meta:
        db_table = 'users'


class Company(models.Model):
    name = models.CharField(max_length=100, unique=True)
    capital = models.DecimalField(max_digits=15, decimal_places=2, blank=True, null=True)
    start_date = models.CharField(max_length=4, blank=True, null=True)
    ceo = models.CharField(max_length=100, blank=True, null=True)
    ceo_image = models.ImageField(upload_to='company/', blank=True, null=True)
    address = models.CharField(max_length=100, blank=True, null=True)
    description = models.CharField(max_length=1024, null=True, blank=True)
    pan = models.CharField(max_length=10, blank=True, null=True)
    contact_email = models.EmailField(blank=True)
    support_email = models.EmailField(blank=True)
    mail_email = models.EmailField(blank=True)
    contact1 = models.CharField(max_length=15, blank=True, null=True)
    contact2 = models.CharField(max_length=15, blank=True, null=True)
    logo_white = models.ImageField(upload_to='company/')
    logo_black = models.ImageField(upload_to='company/')
    logo = models.ImageField(upload_to='company/')
    traffic_access = models.TextField(blank=True, null=True)
    parking_access = models.TextField(blank=True, null=True)
    latitude = models.DecimalField(max_digits=9, decimal_places=6, blank=True, null=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, blank=True, null=True)
    store_image = models.ImageField(upload_to='company/')     
    
    class Meta:
        db_table = 'company' 


class BusinessTime(models.Model):
    day = models.CharField(max_length=9)
    opentime = models.CharField(max_length=20, blank=True, null=True, db_default=None)
    closetime = models.CharField(max_length=20, blank=True, null=True, db_default=None)

    class Meta:
        db_table = "business_time"

