from django.urls import path
from . import views

app_name = 'power_user'

urlpatterns = [
    path('signup/', views.SignUpView.as_view(), name='signup'),
    path('confirm/', views.ConfirmSignUpView.as_view(), name='confirm_signup'),
    path('', views.SignInView.as_view(), name='signin'),
    path('profile/', views.ProfileView.as_view(), name='profile'),
    path('logout/', views.LogoutView.as_view(), name='logout'),
]
