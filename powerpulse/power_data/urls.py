from django.urls import path
from . import views

app_name = 'power_data'

urlpatterns = [
    path('ingest/', views.IngestReadingView.as_view(), name='ingest'),
    path('readings/', views.ReadingsListView.as_view(), name='readings_list'),
    path('devices/', views.IoTDevicesView.as_view(), name='devices'),
    path('simulate/', views.SimulateReadingView.as_view(), name='simulate'),
    path('update-device/', views.UpdateDeviceSettingsView.as_view(), name='update_device'),
    path("generate-report/", views.GenerateReportView.as_view(), name="generate_report"),

]
