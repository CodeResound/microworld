from django.db import models
from company.models import Users

class AuthUsers(models.Model):
    user = models.ForeignKey(Users, on_delete=models.CASCADE)
    username = models.CharField(max_length=100, unique=True)
    password = models.CharField(max_length=255, blank=False, null=False)
    last_login = models.DateTimeField(blank=True, null=True)
    sessionat = models.DateTimeField(blank=True, null=True)
    login_attempts = models.SmallIntegerField(default=0, blank=True, null=True)
    ipv4 = models.CharField(max_length=16, blank=True, null=True)
    ipv6 = models.CharField(max_length=40, blank=True, null=True)
    mac = models.CharField(max_length=17, blank=True, null=True)
    cooldown_time = models.DateTimeField(blank=True, null=True)
    status = models.BooleanField(db_column='status', default=True)
    first_login = models.BooleanField(default=True)
    verify_otp = models.BooleanField(default=False)
    otp = models.CharField(max_length=5, blank=True, null=True)
    otp_at = models.DateTimeField(blank=True, null=True)
    is_admin = models.BooleanField(default=False)
    status_reason = models.CharField(max_length=100, blank=True, null=True)

    class Meta:
        db_table = 'auth_users'


