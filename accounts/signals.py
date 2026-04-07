from django.db.models.signals import post_save
from django.dispatch import receiver
from django.contrib.auth.models import Group, Permission
from .models import User

@receiver(post_save, sender=User)
def assign_user_permissions(sender, instance, created, **kwargs):
    if created:
        # Get permission groups based on user_type
        if instance.user_type == 'owner':
            # Owner gets all permissions
            permissions = Permission.objects.all()
            instance.user_permissions.set(permissions)
        elif instance.user_type == 'manager':
            # Manager gets most but not all (e.g., cannot delete users)
            codenames = ['can_manage_medicines', 'can_view_sales', 'can_create_sale', 
                         'can_manage_inventory', 'can_view_reports']
            permissions = Permission.objects.filter(codename__in=codenames)
            instance.user_permissions.set(permissions)
        elif instance.user_type == 'pharmacist':
            codenames = ['can_manage_medicines', 'can_view_sales', 'can_manage_inventory', 'can_view_reports']
            permissions = Permission.objects.filter(codename__in=codenames)
            instance.user_permissions.set(permissions)
        elif instance.user_type == 'cashier':
            codenames = ['can_view_sales', 'can_create_sale']
            permissions = Permission.objects.filter(codename__in=codenames)
            instance.user_permissions.set(permissions)