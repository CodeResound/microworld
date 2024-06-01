import uuid

from django.db import models
from microcentral.models import DateTimeModel
from inventory.models import Product

class Customers(DateTimeModel):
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
    
    COMMUNICATION_CHOICES = (
        ('S','SMS'),
        ('E','Email'),
        ('C','Call'),
    )

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    has_account = models.BooleanField(default=False)
    sub = models.CharField(max_length=100, unique=True, blank=True, null=True)
    email = models.EmailField(unique=True, blank=True, null=True)
    password = models.CharField(max_length=255, blank=True, null=True)
    mobile = models.CharField(max_length=15, blank=True, null=True, unique=True)
    status = models.BooleanField(default=True)
    otp = models.CharField(max_length=6, blank=True, null=True)
    otp_datetime = models.DateTimeField(blank=True, null=True)
    otp_status = models.BooleanField(db_default=False)
    login_attempts = models.PositiveSmallIntegerField(default=0)
    login_cooldown = models.DateTimeField(blank=True, null=True)
    credential_cooldown = models.DateTimeField(blank=True, null=True)
    
    name = models.CharField(max_length=200)
    gender = models.CharField(max_length=6, choices=GENDER_CHOICES, default='NA')
    dob = models.DateField(blank=True, null=True)
    profile_pic = models.ImageField(upload_to='customers/')

    address = models.CharField(max_length=100, blank=True, null=True)
    contact1 = models.CharField(max_length=20, blank=True, null=True)
    contact2 = models.CharField(max_length=20, blank=True, null=True)
    shipping_address = models.CharField(max_length=200, blank=True, null=True)
    billing_address = models.CharField(max_length=200, blank=True, null=True)

    newsletter = models.BooleanField(db_default=False, blank=True, null=True)
    preferred_communication = models.CharField(max_length=5, choices=COMMUNICATION_CHOICES)
    opt_in_marketting = models.BooleanField(db_default=False, blank=True, null=True)
    wishlists = models.ManyToManyField(Product, through="Wishlist")

    remarks = models.CharField(max_length=100, blank=True,null=True)
    class Meta:
        db_table = 'customers'


class CustomerInvoices(DateTimeModel):
    customer = models.ForeignKey(Customers, on_delete=models.CASCADE)
    invoice = models.ImageField(upload_to='invoices/')
    status = models.BooleanField(db_column='status', default=False)

    class Meta:
        db_table = 'customer_invoices'


class Wishlist(models.Model):
    customer = models.ForeignKey(Customers, on_delete=models.CASCADE)
    product = models.ForeignKey(Product, on_delete=models.CASCADE)
    
    class Meta:
        db_table ='wishlist'
        unique_together = [('customers','product')]


class Comment(models.Model):
    id = models.BigAutoField(primary_key=True)
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='parent-review')
    customer = models.ForeignKey(Customers, on_delete=models.CASCADE, related_name='parent_review_customer')
    review = models.TextField()
    is_edited = models.BooleanField(default=False)
    pinned = models.BooleanField(default=False)
    status = models.BooleanField(db_column='status', default=True)
    rating = models.DecimalField(max_digits=2, decimal_places=1)
    likes = models.ManyToManyField(Customers, through='CommentLike', related_name='comment_like')
    dislikes = models.ManyToManyField(Customers, through='CommentDislike', related_name='comment_dislike')
    like_count = models.PositiveIntegerField(default=0)
    dislike_count = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = 'comment'
        unique_together = [('product','customer')]


class CommentLike(DateTimeModel):
    customer = models.ForeignKey(Customers, on_delete=models.CASCADE)
    comment = models.ForeignKey(Comment, on_delete=models.CASCADE)

    class Meta:
        db_table = 'comment_like'
        unique_together = [('customer', 'comment')]


class CommentDislike(DateTimeModel):
    customer = models.ForeignKey(Customers, on_delete=models.CASCADE, related_name='dislike_logs')
    comment = models.ForeignKey(Comment, on_delete=models.CASCADE)

    class Meta:
        db_table = 'customer_dislike'
        unique_together = [('customer','comment')]


class Reply(DateTimeModel):
    id = models.BigAutoField(primary_key=True)
    comment = models.ForeignKey(Comment, on_delete=models.CASCADE, related_name='reply_comment')
    customer = models.ForeignKey(Customers, on_delete=models.CASCADE, related_name='child_review')
    review = models.TextField(blank=True, null=True)
    is_edited = models.BooleanField(default=False)
    pinned = models.BooleanField(default=False)
    status = models.BooleanField(db_default=True)

    likes = models.ManyToManyField(Customers, through='ReplyLike', related_name='reply_likes')
    dislikes = models.ManyToManyField(Customers, through='ReplyDislike', related_name='reply_dislike')
    like_count = models.PositiveIntegerField(default=0)
    dislike_count =models.PositiveIntegerField(default=0)

    class Meta:
        db_table = 'child_review'


class ReplyLike(DateTimeModel):
    customer = models.ForeignKey(Customers, on_delete=models.ForeignKey)
    reply = models.ForeignKey(Reply, on_delete=models.CASCADE) 

    class Meta:
        db_table = 'reply_like'
        unique_together = ('customer','reply')


class ReplyDislike(DateTimeModel):
    customer = models.ForeignKey(Customers, on_delete=models.CASCADE)
    reply = models.ForeignKey(Reply, on_delete=models.CASCADE)

    class Meta:
        db_table = 'reply_dislike'
        unique_together = ('customer','reply')

