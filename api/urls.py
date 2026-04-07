# api/urls.py
from django.urls import include, path
from rest_framework.routers import DefaultRouter
from .views import MedicineViewSet, CustomerViewSet, SaleViewSet, InventoryTransactionViewSet, owner_dashboard, CurrentUserView, change_password, create_user
from .report_views import daily_sales_report, tax_report, profit_loss_report
from .sync_views import sync_data

router = DefaultRouter()
router.register(r'medicines', MedicineViewSet)
router.register(r'customers', CustomerViewSet)
router.register(r'sales', SaleViewSet)
router.register(r'inventory-transactions', InventoryTransactionViewSet)


urlpatterns = [
    path('', include(router.urls)),
    path('dashboard/owner/', owner_dashboard, name='owner-dashboard'),
    path('reports/daily-sales/', daily_sales_report, name='daily-sales-report'),
    path('reports/tax/', tax_report, name='tax-report'),
    path('reports/profit-loss/', profit_loss_report, name='profit-loss-report'),
    path('sync/', sync_data, name='sync'),
    path('user/', CurrentUserView.as_view(), name='current-user'),
    path('user/change-password/', change_password, name='change-password'),
    path('user/create/', create_user, name='create-user'),
]

