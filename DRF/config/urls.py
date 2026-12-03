from django.contrib import admin
from django.urls import include, path

from inspections import views as inspection_views

urlpatterns = [
    path('', inspection_views.main_page, name='main-page'),   # 메인 화면 (= 검사 화면)
    path('admin/', admin.site.urls),
    path('accounts/', include('accounts.urls')),               # 회원가입 / 로그인
    path('inspections/', include('inspections.urls')),         # 검사 API
]