from django.contrib import admin
from django.urls import path, include
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from lms.views import course_list_baseline, course_list_prefetch, course_list_optimized
from lms.api_views import (
    CourseViewSet,
    EnrollmentViewSet,
    LessonViewSet,
    AssignmentViewSet,
    SubmissionViewSet,
)

router = DefaultRouter()
router.register(r'courses', CourseViewSet)
router.register(r'enrollments', EnrollmentViewSet)
router.register(r'lessons', LessonViewSet)
router.register(r'assignments', AssignmentViewSet)
router.register(r'submissions', SubmissionViewSet)

urlpatterns = [
    path('admin/', admin.site.urls),

    # Endpoint Modul 5 (tetap disimpan)
    path('baseline/', course_list_baseline, name='course_list_baseline'),
    path('prefetch/', course_list_prefetch, name='course_list_prefetch'),
    path('optimized/', course_list_optimized, name='course_list_optimized'),

    # Endpoint REST API Modul 8
    path('api/', include(router.urls)),

    # Endpoint Login JWT
    path('api/token/', TokenObtainPairView.as_view(), name='token_obtain_pair'),
    path('api/token/refresh/', TokenRefreshView.as_view(), name='token_refresh'),

    # Dokumentasi Swagger UI
    path('api/schema/', SpectacularAPIView.as_view(), name='schema'),
    path('api/docs/', SpectacularSwaggerView.as_view(url_name='schema'), name='swagger-ui'),
]