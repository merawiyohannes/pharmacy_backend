from django.db.models import Sum, Count
from django.utils import timezone
from datetime import timedelta, datetime
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated, BasePermission
from rest_framework.response import Response
from pharmacy.models import Sale, SaleItem

class HasReportPermission(BasePermission):
    def has_permission(self, request, view):
        return request.user.has_perm('pharmacy.can_view_reports')

@api_view(['GET'])
@permission_classes([IsAuthenticated, HasReportPermission])
def daily_sales_report(request):
    date_str = request.query_params.get('date')
    if date_str:
        date_obj = datetime.strptime(date_str, '%Y-%m-%d').date()
        sales = Sale.objects.filter(sale_date__date=date_obj)
    else:
        sales = Sale.objects.filter(sale_date__date=timezone.now().date())
    
    total_revenue = sales.aggregate(total=Sum('net_amount'))['total'] or 0
    total_transactions = sales.count()
    total_tax = sales.aggregate(total_tax=Sum('tax'))['total_tax'] or 0
    payment_methods = sales.values('payment_method').annotate(total=Sum('net_amount'), count=Count('id'))
    
    return Response({
        'date': date_str or str(timezone.now().date()),
        'total_revenue': total_revenue,
        'total_transactions': total_transactions,
        'total_tax': total_tax,
        'payment_methods': list(payment_methods),
        'sales': list(sales.values('invoice_number', 'sale_date', 'net_amount', 'customer_name'))
    })

@api_view(['GET'])
@permission_classes([IsAuthenticated, HasReportPermission])
def tax_report(request):
    period = request.query_params.get('period', 'month')
    year = request.query_params.get('year', timezone.now().year)
    month = request.query_params.get('month')
    sales = Sale.objects.all()
    if period == 'day':
        date_str = request.query_params.get('date')
        if date_str:
            sales = sales.filter(sale_date__date=date_str)
        else:
            sales = sales.filter(sale_date__date=timezone.now().date())
    elif period == 'month':
        if month:
            sales = sales.filter(sale_date__year=year, sale_date__month=month)
        else:
            sales = sales.filter(sale_date__year=year, sale_date__month=timezone.now().month)
    elif period == 'year':
        sales = sales.filter(sale_date__year=year)
    else:
        return Response({'error': 'Invalid period'}, status=400)
    
    total_tax = sales.aggregate(total=Sum('tax'))['total'] or 0
    total_sales = sales.aggregate(total=Sum('net_amount'))['total'] or 0
    tax_rate = (total_tax / total_sales * 100) if total_sales else 0
    by_type = sales.values('sale_type').annotate(tax=Sum('tax'), sales_amount=Sum('net_amount'))
    return Response({
        'period': period,
        'total_tax': total_tax,
        'total_sales': total_sales,
        'tax_rate': tax_rate,
        'breakdown': list(by_type)
    })

@api_view(['GET'])
@permission_classes([IsAuthenticated, HasReportPermission])
def profit_loss_report(request):
    start_str = request.query_params.get('start')
    end_str = request.query_params.get('end')
    if not start_str or not end_str:
        end = timezone.now().date()
        start = end - timedelta(days=30)
    else:
        start = datetime.strptime(start_str, '%Y-%m-%d').date()
        end = datetime.strptime(end_str, '%Y-%m-%d').date()
    sales = Sale.objects.filter(sale_date__date__gte=start, sale_date__date__lte=end)
    revenue = sales.aggregate(total=Sum('net_amount'))['total'] or 0
    sale_items = SaleItem.objects.filter(sale__in=sales)
    cogs = sum(item.quantity * (item.medicine.purchase_price or 0) for item in sale_items)
    profit = revenue - cogs
    profit_margin = (profit / revenue * 100) if revenue else 0
    return Response({
        'start_date': start,
        'end_date': end,
        'revenue': revenue,
        'cogs': cogs,
        'profit': profit,
        'profit_margin': profit_margin,
    })