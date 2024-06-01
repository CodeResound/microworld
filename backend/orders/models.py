from django.db import models
from customers.models import Customers
from inventory.models import Product
from microcentral.models import DateTimeModel

class Orders(DateTimeModel):
    STATUS_CHOICES = (
        ('Pending','Pending'),
        ('Processing', 'Processing'),
        ('Shipped','Shipped'),
        ('Delivered','Delivered'),
        ('Cancelled','Cancelled'),
        ('Returned','Returned')
    )

    PAYMENT_STATUS = (
        ('Unpaid','Unpaid'),
        ('Advance','Advance'),
        ('Partial','Partial'),
        ('Paid','Paid')
    )

    customer = models.ForeignKey(Customers, on_delete=models.CASCADE)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES)
    net_amount = models.DecimalField(max_digits=15, decimal_places=2)
    tax = models.DecimalField(max_digits=15, decimal_places=2)
    total = models.DecimalField(max_digits=15, decimal_places=2)
    remarks = models.CharField(max_length=255)
    payment_status = models.CharField(max_length=7, choices=PAYMENT_STATUS, default='Unpaid')
    shipping_address = models.CharField(max_length=100)
    payment_made = models.DecimalField(max_digits=15, decimal_places=2, default=0.0)
    
    class Meta:
        db_table = 'orders'


class OrderDetails(models.Model):
    order = models.ForeignKey(Orders, on_delete=models.CASCADE)
    product = models.ForeignKey(Product, on_delete=models.CASCADE)
    quantity = models.PositiveIntegerField()
    price = models.DecimalField(max_digits=15, decimal_places=2)

    def subtotal(self):
        return self.quantity * self.price

    def __str__(self) -> str:
        return f"{self.quantity} - {self.product.name} - {self.order}"
    
    class Meta:
        db_table = 'order_details'


class PaymentHistory(DateTimeModel):
    order = models.ForeignKey(Orders, on_delete=models.CASCADE)
    method = models.CharField(max_length=100)
    transaction_id = models.CharField(max_length=100)
    amount = models.DecimalField(max_digits=15, decimal_places=2)

    def __str__(self) -> str:
        return f'Payment for {self.order} - {self.amount}'

    class Meta:
        db_table = 'payment_history'

