from rest_framework import serializers
from pharmacy.models import Medicine, Customer, Sale, SaleItem, InventoryTransaction
from django.conf import settings

class MedicineSerializer(serializers.ModelSerializer):
    class Meta:
        model = Medicine
        fields = '__all__'

class CustomerSerializer(serializers.ModelSerializer):
    class Meta:
        model = Customer
        fields = '__all__'

class SaleItemSerializer(serializers.ModelSerializer):
    medicine_name = serializers.CharField(source='medicine.name', read_only=True)
    class Meta:
        model = SaleItem
        fields = '__all__'

class SaleSerializer(serializers.ModelSerializer):
    items = SaleItemSerializer(many=True, read_only=True)
    items_data = serializers.ListField(write_only=True, required=True, child=serializers.DictField())
    user_username = serializers.CharField(source='user.username', read_only=True)

    class Meta:
        model = Sale
        fields = '__all__'
        read_only_fields = ('invoice_number', 'sale_date', 'total_amount', 'net_amount', 'user')

    def create(self, validated_data):
        items_data = validated_data.pop('items_data')
        user = self.context['request'].user
        sale = Sale.objects.create(user=user, **validated_data)
        
        total_amount = 0
        total_discount = 0

        for item_data in items_data:
            medicine_id = item_data.get('medicine')
            quantity = item_data.get('quantity')
            unit_price = item_data.get('unit_price')
            discount = item_data.get('discount', 0)

            medicine = Medicine.objects.get(id=medicine_id)
            # stock validation
            if medicine.stock_quantity < quantity:
                raise serializers.ValidationError(f"Insufficient stock for {medicine.name}")
            
            subtotal = (unit_price * quantity) - discount
            total_amount += subtotal
            total_discount += discount

            SaleItem.objects.create(
                sale=sale,
                medicine=medicine,
                quantity=quantity,
                unit_price=unit_price,
                discount=discount,
                subtotal=subtotal
            )
            # reduce stock
            InventoryTransaction.objects.create(
                medicine=medicine,
                transaction_type='sale',
                quantity=-quantity,
                reference=sale.invoice_number,
                notes=f"Sale to {sale.customer_name or 'walk-in'}"
            )
            medicine.stock_quantity -= quantity
            medicine.save()
        
        # Calculate tax based on sale type
        tax_rate = getattr(settings, 'SALES_TAX_RATE', 15)
        tax = total_amount * (tax_rate / 100)
        
        sale.total_amount = total_amount
        sale.discount = total_discount
        sale.tax = tax
        sale.net_amount = total_amount + tax
        sale.save()
        
        return sale


class InventoryTransactionSerializer(serializers.ModelSerializer):
    medicine_name = serializers.CharField(source='medicine.name', read_only=True)
    class Meta:
        model = InventoryTransaction
        fields = '__all__'
        read_only_fields = ('transaction_date',)