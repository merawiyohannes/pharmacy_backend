import uuid
from django.db import models
from django.conf import settings
from core.models import TimeStampedModel

class Medicine(TimeStampedModel):
    """Medicine/drug information."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=255)
    generic_name = models.CharField(max_length=255, blank=True)
    brand = models.CharField(max_length=255, blank=True)
    category = models.CharField(max_length=100, blank=True)
    strength = models.CharField(max_length=100, blank=True)  # e.g., 500mg
    form = models.CharField(max_length=100, blank=True)      # tablet, syrup, etc.
    manufacturer = models.CharField(max_length=255, blank=True)
    purchase_price = models.DecimalField(max_digits=10, decimal_places=2)
    selling_price = models.DecimalField(max_digits=10, decimal_places=2)
    stock_quantity = models.PositiveIntegerField(default=0)
    reorder_level = models.PositiveIntegerField(default=0)
    expiry_date = models.DateField(null=True, blank=True)
    barcode = models.CharField(max_length=100, blank=True)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    deleted_at = models.DateTimeField(null=True, blank=True)  # soft delete

    class Meta:
        permissions = [
            ("can_manage_medicines", "Can manage medicines (add/edit/delete)"),
            ("can_view_sales", "Can view sales"),
            ("can_create_sale", "Can create sale"),
            ("can_manage_inventory", "Can manage inventory"),
            ("can_view_reports", "Can view reports"),
        ]
        ordering = ['name']
        indexes = [
            models.Index(fields=['name']),
            models.Index(fields=['barcode']),
        ]

    def __str__(self):
        return self.name

    @property
    def in_stock(self):
        return self.stock_quantity > 0

    def reduce_stock(self, quantity):
        if self.stock_quantity >= quantity:
            self.stock_quantity -= quantity
            self.save()
            return True
        return False


class Customer(TimeStampedModel):
    """Customer information (useful for both retail and wholesale)."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=255)
    phone = models.CharField(max_length=20, blank=True)
    email = models.EmailField(blank=True)
    address = models.TextField(blank=True)
    tax_id = models.CharField(max_length=50, blank=True)  # for wholesale
    is_wholesale = models.BooleanField(default=False)
    credit_limit = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    outstanding_balance = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    notes = models.TextField(blank=True)
    deleted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name


class Sale(TimeStampedModel):
    """Sale transaction header."""
    SALE_TYPE_CHOICES = (
        ('private', 'Private'),
        ('gov', 'Government'),
    )
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    invoice_number = models.CharField(max_length=50, unique=True)
    customer = models.ForeignKey(Customer, on_delete=models.SET_NULL, null=True, blank=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)  # cashier
    sale_date = models.DateTimeField(auto_now_add=True)
    total_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    discount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    tax = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    net_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    payment_method = models.CharField(max_length=50, choices=[
        ('cash', 'Cash'),
        ('card', 'Card'),
        ('credit', 'Credit'),
    ], default='cash')
    payment_status = models.CharField(max_length=20, choices=[
        ('paid', 'Paid'),
        ('pending', 'Pending'),
        ('partial', 'Partial'),
    ], default='paid')
    notes = models.TextField(blank=True)
    deleted_at = models.DateTimeField(null=True, blank=True)
    sale_type = models.CharField(max_length=10, choices=SALE_TYPE_CHOICES, default='private')
    customer_name = models.CharField(max_length=255, blank=True)
    customer_tin = models.CharField(max_length=50, blank=True)

    class Meta:
        ordering = ['-sale_date']
        indexes = [
            models.Index(fields=['invoice_number']),
            models.Index(fields=['sale_date']),
        ]

    def __str__(self):
        return f"Sale {self.invoice_number}"

    def save(self, *args, **kwargs):
        if not self.invoice_number:
            # Generate a simple invoice number: SALE-YYYYMMDD-XXXX
            from django.utils import timezone
            date_str = timezone.now().strftime('%Y%m%d')
            last_sale = Sale.objects.filter(invoice_number__startswith=f'SALE-{date_str}').order_by('invoice_number').last()
            if last_sale:
                last_num = int(last_sale.invoice_number.split('-')[-1])
                next_num = last_num + 1
            else:
                next_num = 1
            self.invoice_number = f'SALE-{date_str}-{next_num:04d}'
        super().save(*args, **kwargs)


class SaleItem(TimeStampedModel):
    """Line items of a sale."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    sale = models.ForeignKey(Sale, on_delete=models.CASCADE, related_name='items')
    medicine = models.ForeignKey(Medicine, on_delete=models.PROTECT)
    quantity = models.PositiveIntegerField()
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)
    discount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    subtotal = models.DecimalField(max_digits=10, decimal_places=2)

    def save(self, *args, **kwargs):
        # Calculate subtotal if not set
        if not self.subtotal:
            self.subtotal = (self.unit_price * self.quantity) - self.discount
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.quantity} x {self.medicine.name}"


class Prescription(TimeStampedModel):
    """Customer prescriptions attached to a sale."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    sale = models.ForeignKey(Sale, on_delete=models.CASCADE, related_name='prescriptions')
    customer = models.ForeignKey(Customer, on_delete=models.SET_NULL, null=True, blank=True)
    doctor_name = models.CharField(max_length=255, blank=True)
    prescription_date = models.DateField()
    notes = models.TextField(blank=True)
    file = models.FileField(upload_to='prescriptions/', blank=True, null=True)  # optional scan
    deleted_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"Prescription for {self.customer} on {self.prescription_date}"
    
    
class InventoryTransaction(TimeStampedModel):
    TRANSACTION_TYPES = (
        ('purchase', 'Purchase'),
        ('sale', 'Sale'),
        ('return', 'Return'),
        ('adjustment', 'Adjustment'),
        ('opening', 'Opening Stock'),
    )

    medicine = models.ForeignKey(Medicine, on_delete=models.PROTECT, related_name='transactions')
    transaction_type = models.CharField(max_length=20, choices=TRANSACTION_TYPES)
    quantity = models.IntegerField()  # positive for increase, negative for decrease
    reference = models.CharField(max_length=100, blank=True)  # e.g., invoice number
    notes = models.TextField(blank=True)
    transaction_date = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-transaction_date']