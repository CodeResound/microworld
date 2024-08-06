import uuid
from django.db import models

class Users(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=100)
    mobile = models.CharField(max_length=15, unique=True)
    username = models.CharField(max_length=100, unique=True)
    email = models.EmailField(unique=True)
    password = models.CharField(max_length=255, blank=False, null=False)
    last_login = models.DateTimeField(blank=True, null=True)
    sessionat = models.DateTimeField(blank=True, null=True)
    login_attempts = models.SmallIntegerField(default=0, blank=True, null=True)
    cooldown_time = models.DateTimeField(blank=True, null=True)
    status = models.BooleanField(default=True, blank=True)
    status_reason = models.CharField(max_length=100, blank=True, null=True)

    class Meta:
        db_table = 'users'


