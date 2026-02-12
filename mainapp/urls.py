from django.urls import path
from django.contrib.auth import views as auth_views
from . import views

urlpatterns = [
    path('', views.index, name='index'),
    path('login/', auth_views.LoginView.as_view(template_name='registration/login.html'), name='login'),
    path('logout/', auth_views.LogoutView.as_view(), name='logout'),
    path('register/', views.register, name='register'),
    # Eski yo'llarni saqlab qolamiz (redirect qilamiz) — linklar sinmasin
    path('kitoblar/', views.redirect_fan_resurslari, name='books'),
    path('tests/', views.redirect_uyga_vazifa, name='test_list'),
]


