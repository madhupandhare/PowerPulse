from django.urls import path
from . import views

app_name = 'power_backup'

urlpatterns = [
   
    path('', views.CreateBackupView.as_view(), name='create_backup'),
    
    
    # Device image management
    path('device-images/', views.DeviceImagesView.as_view(), name='device_images'),
    path('upload-image/', views.UploadDeviceImageView.as_view(), name='upload_device_image'),
    path('delete-image/', views.DeleteDeviceImageView.as_view(), name='delete_device_image'),
    
    # Payment tracking
    path('payments/', views.PaymentListView.as_view(), name='payment_list'),
    path('add-payment/', views.AddPaymentView.as_view(), name='add_payment'),
    path('delete-payment/', views.DeletePaymentView.as_view(), name='delete_payment'),
]
