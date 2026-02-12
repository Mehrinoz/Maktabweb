from django.contrib import admin
from django.urls import path, include

from django.conf import settings
from django.conf.urls.static import static

urlpatterns = [
    path('', include('mainapp.urls')),
    path('admin/', admin.site.urls),
    # testsapp asosiy funksiyalarini rootga chiqaramiz
    path('', include('testsapp.urls')),
]
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)


