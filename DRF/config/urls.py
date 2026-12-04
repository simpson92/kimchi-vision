from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

from inspections import views as inspection_views

urlpatterns = [
    path('', inspection_views.main_page, name='main-page'),   # 메인 화면 (= 검사 화면)
    path('admin/', admin.site.urls),
    path('accounts/', include('accounts.urls')),               # 회원가입 / 로그인
    path('inspections/', include('inspections.urls')),         # 검사 API
    path('dashboard/', include('dashboard.urls')),
]

# 개발(DEBUG) 중에만 업로드 이미지를 /media/... 주소로 볼 수 있게 함 (운영에서는 웹서버가 담당)
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
