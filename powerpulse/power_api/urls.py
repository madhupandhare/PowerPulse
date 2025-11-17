from django.urls import path
from . import views

app_name = 'power_api'

urlpatterns = [
    # REST API endpoints
    path('readings/', views.APIReadingsView.as_view(), name='readings'),
    path('alerts/', views.APIAlertsView.as_view(), name='alerts'),
    path('backups/', views.APIBackupsView.as_view(), name='backups'),
    
    # Utility endpoints
    path('health/', views.APIHealthView.as_view(), name='health'),
    path('docs/', views.APIDocsView.as_view(), name='docs'),
    path('', views.APIDocsView.as_view(), name='index'),
]
