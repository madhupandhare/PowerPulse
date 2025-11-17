from django.urls import path
from . import views

app_name = 'power_dashboard'

urlpatterns = [
    path('', views.DashboardIndexView.as_view(), name='index'),
    path('analytics/', views.EnergyAnalyticsView.as_view(), name='analytics'),
]
