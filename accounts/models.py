from django.db import models
from django.contrib.auth.models import AbstractUser

class User(AbstractUser):
    phone = models.CharField(max_length=20, blank=True)
    user_type = models.CharField(
        max_length=20,
        choices=[
            ('owner', 'Owner'),
            ('pharmacist', 'Pharmacist'),
            ('cashier', 'Cashier'),
            ('manager', 'Manager'),
        ],
        default='cashier'
    )
    last_sync = models.DateTimeField(null=True, blank=True)
    
    def __str__(self):
        return self.username