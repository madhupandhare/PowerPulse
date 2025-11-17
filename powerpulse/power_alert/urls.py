from django.urls import path
from . import views

app_name = 'power_alert'

urlpatterns = [
    path('', views.AlertsListView.as_view(), name='alerts_list'),
    path('create/', views.CreateAlertView.as_view(), name='create_alert'),
    path('process/', views.ProcessAlertsView.as_view(), name='process_alerts'),
    path('manage/', views.ManageAlertsView.as_view(), name='manage'),
]
