from django.urls import path
from . import views

urlpatterns = [
    path('dashboard/', views.dashboard, name='dashboard'),
    path('dashboard/pro/', views.dashboard_pro, name='dashboard_pro'),
    path('reports/', views.reports_page, name='reports'),
]