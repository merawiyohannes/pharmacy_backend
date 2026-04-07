from django.contrib import admin

from .models import Medicine, Customer, Sale, SaleItem, Prescription, InventoryTransaction

admin.site.register(Medicine)
admin.site.register(Customer)
admin.site.register(Sale)
admin.site.register(SaleItem)
admin.site.register(Prescription)
admin.site.register(InventoryTransaction)