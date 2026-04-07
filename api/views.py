# api/views.py
from django.db.models import Sum, Count, Q, F
from django.utils import timezone
from datetime import timedelta
from rest_framework import viewsets, status
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.permissions import IsAuthenticated, BasePermission, DjangoModelPermissions, IsAdminUser
from rest_framework.response import Response
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework.filters import SearchFilter, OrderingFilter
from rest_framework.views import APIView

from pharmacy.models import Medicine, Customer, Sale, SaleItem, InventoryTransaction
from .serializers import (
    MedicineSerializer, CustomerSerializer, SaleSerializer, InventoryTransactionSerializer
)

from django.contrib.auth import get_user_model
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.models import User
from rest_framework import status
from django.contrib.auth.hashers import make_password


@api_view(['POST'])
@permission_classes([IsAdminUser])
def create_user(request):
    User = get_user_model()
    username = request.data.get('username')
    password = request.data.get('password')
    email = request.data.get('email', '')
    user_type = request.data.get('user_type', 'cashier')
    phone = request.data.get('phone', '')
    
    if not username or not password:
        return Response({'error': 'Username and password required'}, status=status.HTTP_400_BAD_REQUEST)
    
    if User.objects.filter(username=username).exists():
        return Response({'error': 'Username already exists'}, status=status.HTTP_400_BAD_REQUEST)
    
    # Use create_user which properly hashes the password
    user = User.objects.create_user(
        username=username,
        email=email,
        password=password,
    )
    # Set custom fields
    user.user_type = user_type
    user.phone = phone
    user.save()
    
    return Response({'message': 'User created', 'username': user.username}, status=status.HTTP_201_CREATED)



@api_view(['POST'])
@permission_classes([IsAuthenticated])
def change_password(request):
    user = request.user
    old_password = request.data.get('old_password')
    new_password = request.data.get('new_password')
    
    if not user.check_password(old_password):
        return Response({'error': 'Old password is incorrect'}, status=status.HTTP_400_BAD_REQUEST)
    
    user.set_password(new_password)
    user.save()
    update_session_auth_hash(request, user)  # keep user logged in
    return Response({'message': 'Password changed successfully'})



class CurrentUserView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        user = request.user
        return Response({
            'username': user.username,
            'user_type': user.user_type,
            'is_superuser': user.is_superuser,
            'permissions': list(user.get_all_permissions()),
        })

# Custom permission for reports
class HasReportPermission(BasePermission):
    def has_permission(self, request, view):
        return request.user.has_perm('pharmacy.can_view_reports')


# -------------------- Medicine ViewSet --------------------
class MedicineViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated, DjangoModelPermissions]
    queryset = Medicine.objects.all()
    serializer_class = MedicineSerializer
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ['category', 'form', 'is_active', 'manufacturer']
    search_fields = ['name', 'generic_name', 'barcode', 'brand']
    ordering_fields = ['name', 'selling_price', 'expiry_date', 'stock_quantity']
    ordering = ['name']

    @action(detail=False, methods=['get'], url_path='pos-search')
    def pos_search(self, request):
        """
        Search medicines for POS: only non-expired, in stock, active.
        """
        query = request.query_params.get('q', '')
        medicines = self.get_queryset().filter(
            is_active=True,
            stock_quantity__gt=0
        ).exclude(
            expiry_date__lt=timezone.now().date()
        )
        if query:
            medicines = medicines.filter(
                Q(name__icontains=query) |
                Q(generic_name__icontains=query) |
                Q(barcode__icontains=query) |
                Q(brand__icontains=query)
            )
        medicines = medicines[:20]
        serializer = self.get_serializer(medicines, many=True)
        return Response(serializer.data)

    @action(detail=True, methods=['post'], url_path='adjust-stock')
    def adjust_stock(self, request, pk=None):
        """
        Manually adjust stock quantity and record transaction.
        """
        medicine = self.get_object()
        new_quantity = request.data.get('quantity')
        if new_quantity is None:
            return Response({'error': 'quantity required'}, status=400)

        try:
            new_quantity = int(new_quantity)
        except ValueError:
            return Response({'error': 'quantity must be integer'}, status=400)

        old_quantity = medicine.stock_quantity
        difference = new_quantity - old_quantity

        if difference != 0:
            medicine.stock_quantity = new_quantity
            medicine.save()
            InventoryTransaction.objects.create(
                medicine=medicine,
                transaction_type='adjustment',
                quantity=difference,
                notes=request.data.get('notes', 'Manual adjustment')
            )
            return Response({'status': 'stock updated', 'new_quantity': new_quantity})
        return Response({'status': 'no change'})


# -------------------- Customer ViewSet --------------------
class CustomerViewSet(viewsets.ModelViewSet):
    queryset = Customer.objects.all()
    serializer_class = CustomerSerializer
    filter_backends = [SearchFilter, OrderingFilter]
    search_fields = ['name', 'phone', 'email']
    ordering_fields = ['name', 'outstanding_balance']


# -------------------- Sale ViewSet --------------------
class SaleViewSet(viewsets.ModelViewSet):
    queryset = Sale.objects.all()
    serializer_class = SaleSerializer

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        self.perform_create(serializer)
        headers = self.get_success_headers(serializer.data)
        return Response(serializer.data, status=status.HTTP_201_CREATED, headers=headers)


# -------------------- InventoryTransaction ViewSet --------------------
class InventoryTransactionViewSet(viewsets.ModelViewSet):
    queryset = InventoryTransaction.objects.all()
    serializer_class = InventoryTransactionSerializer
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ['medicine', 'transaction_type']


# -------------------- Dashboard Endpoints --------------------
@api_view(['GET'])
@permission_classes([IsAuthenticated])
def dashboard_summary(request):
    """
    Simple dashboard summary (sales, low stock, expired).
    """
    # Last 30 days sales
    end_date = timezone.now()
    start_date = end_date - timedelta(days=30)
    sales = Sale.objects.filter(sale_date__gte=start_date)
    total_sales = sales.aggregate(total=Sum('net_amount'))['total'] or 0
    total_transactions = sales.count()

    # Top 10 selling medicines
    top_medicines = SaleItem.objects.filter(
        sale__sale_date__gte=start_date
    ).values('medicine__name').annotate(
        total_quantity=Sum('quantity')
    ).order_by('-total_quantity')[:10]

    # Low stock alerts
    low_stock = Medicine.objects.filter(
        stock_quantity__lte=F('reorder_level'),
        is_active=True
    ).values('name', 'stock_quantity', 'reorder_level')

    # Expired medicines
    expired = Medicine.objects.filter(
        expiry_date__lt=timezone.now().date(),
        is_active=True
    ).values('name', 'expiry_date', 'stock_quantity')

    return Response({
        'total_sales': total_sales,
        'total_transactions': total_transactions,
        'top_medicines': list(top_medicines),
        'low_stock': list(low_stock),
        'expired': list(expired),
    })


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def owner_dashboard(request):
    """
    Full business intelligence dashboard (owner only).
    """
    if not request.user.is_superuser:
        return Response({'error': 'Not authorized'}, status=403)

    # --- Basic inventory metrics (using Python loops) ---
    medicines = Medicine.objects.all()
    total_products = medicines.count()
    
    total_units = 0
    total_value = 0
    total_cost = 0
    all_meds = []
    for med in medicines:
        qty = med.stock_quantity or 0
        sell_price = med.selling_price or 0
        buy_price = med.purchase_price or 0
        total_units += qty
        total_value += qty * sell_price
        total_cost += qty * buy_price
        all_meds.append({
            'id': med.id,
            'name': med.name,
            'stock_quantity': qty,
            'reorder_level': med.reorder_level or 0,
            'selling_price': sell_price,
            'purchase_price': buy_price,
            'expiry_date': med.expiry_date,
        })

    potential_profit = total_value - total_cost
    profit_margin = (potential_profit / total_value * 100) if total_value > 0 else 0

    # --- Sales metrics ---
    sales = Sale.objects.all()
    total_revenue = sales.aggregate(total=Sum('net_amount'))['total'] or 0
    total_transactions = sales.count()

    today = timezone.now().date()
    today_sales = sales.filter(sale_date__date=today)
    today_revenue = today_sales.aggregate(total=Sum('net_amount'))['total'] or 0
    today_transactions = today_sales.count()

    # --- Inventory health classification ---
    today_date = timezone.now().date()
    health = {
        'healthy': {'count': 0, 'units': 0, 'value': 0},
        'low_stock': {'count': 0, 'units': 0, 'value': 0},
        'expiring': {'count': 0, 'units': 0, 'value': 0},
        'expired': {'count': 0, 'units': 0, 'value': 0, 'loss': 0}
    }

    for med in all_meds:
        qty = med['stock_quantity']
        sell_price = med['selling_price']
        buy_price = med['purchase_price']
        value = qty * sell_price
        cost = qty * buy_price

        is_expired = False
        is_expiring = False

        expiry = med['expiry_date']
        if expiry:
            if expiry < today_date:
                health['expired']['count'] += 1
                health['expired']['units'] += qty
                health['expired']['value'] += value
                health['expired']['loss'] += cost
                is_expired = True
            elif (expiry - today_date).days <= 30:
                health['expiring']['count'] += 1
                health['expiring']['units'] += qty
                health['expiring']['value'] += value
                is_expiring = True

        if not is_expired and not is_expiring:
            if qty <= med['reorder_level']:
                health['low_stock']['count'] += 1
                health['low_stock']['units'] += qty
                health['low_stock']['value'] += value
            else:
                health['healthy']['count'] += 1
                health['healthy']['units'] += qty
                health['healthy']['value'] += value

    # --- Risk assessment ---
    cash_in_inventory = total_cost
    expired_loss = health['expired']['loss']
    at_risk_value = float(health['expiring']['value']) * 0.3
    total_potential_loss = expired_loss + at_risk_value

    # --- Turnover and inventory days ---
    turnover = total_revenue / total_value if total_value > 0 else 0
    days_inventory = total_value / (total_revenue / 30) if total_revenue > 0 else 0

    # --- Top 10 selling medicines ---
    top_medicines = SaleItem.objects.values('medicine__name').annotate(
        total_quantity=Sum('quantity')
    ).order_by('-total_quantity')[:10]
    top_medicines_list = [
        {'name': item['medicine__name'], 'total_quantity': item['total_quantity']}
        for item in top_medicines if item['medicine__name']
    ]

    # --- Category distribution ---
    categories = medicines.exclude(category='').values('category').annotate(
        count=Count('id')
    ).order_by('-count')[:5]
    categories_list = [
        {'category': cat['category'], 'count': cat['count']}
        for cat in categories
    ]

    # --- Low stock list ---
    low_stock_items = medicines.filter(
        stock_quantity__lte=F('reorder_level'),
        is_active=True
    ).values('name', 'stock_quantity', 'reorder_level', 'selling_price')[:20]
    low_stock_items = list(low_stock_items)

    # --- Expired list ---
    expired_items = medicines.filter(
        expiry_date__lt=today_date,
        is_active=True
    ).values('name', 'expiry_date', 'stock_quantity', 'selling_price')[:20]
    expired_items = list(expired_items)

    # --- Recommendations ---
    recommendations = []
    if health['low_stock']['count'] > 0:
        recommendations.append(f"🔴 Restock {health['low_stock']['count']} low items")
    if health['expiring']['count'] > 0:
        recommendations.append(f"🟡 Run sale on {health['expiring']['count']} expiring items")
    if health['expired']['count'] > 0:
        recommendations.append(f"❌ Remove {health['expired']['count']} expired items")
    if turnover < 2:
        recommendations.append("📉 Slow turnover - consider promotions")
    elif turnover > 6:
        recommendations.append("📈 High demand - increase stock")

    # --- Health score ---
    health_score = 100
    health_score -= health['expired']['count'] * 5
    health_score -= health['expiring']['count'] * 2
    health_score -= health['low_stock']['count'] * 3
    health_score = max(0, min(100, health_score))

    # --- Executive summary ---
    summary = (f"Your pharmacy has {total_products} products worth {total_value:,.0f} Birr. "
               f"Profit margin is {profit_margin:.1f}%. "
               f"Total revenue to date: {total_revenue:,.0f} Birr. "
               f"Today's sales: {today_revenue:,.0f} Birr. "
               f"Inventory health score: {health_score}/100.")
    if expired_loss > 0:
        summary += f" Lost {expired_loss:,.0f} Birr to expired items."

    dashboard_data = {
        'total_products': total_products,
        'total_units': total_units,
        'total_value': total_value,
        'total_cost': total_cost,
        'potential_profit': potential_profit,
        'profit_margin': profit_margin,
        'total_revenue': total_revenue,
        'total_transactions': total_transactions,
        'today_revenue': today_revenue,
        'today_transactions': today_transactions,
        'turnover': turnover,
        'days_inventory': days_inventory,
        'inventory_health': health,
        'risk_assessment': {
            'cash_in_inventory': cash_in_inventory,
            'expired_loss': expired_loss,
            'at_risk_value': at_risk_value,
            'total_potential_loss': total_potential_loss,
        },
        'top_medicines': top_medicines_list,
        'categories': categories_list,
        'low_stock_items': low_stock_items,
        'expired_items': expired_items,
        'recommendations': recommendations,
        'health_score': health_score,
        'executive_summary': summary,
    }

    return Response(dashboard_data)