from django.core.cache import cache
from django.shortcuts import get_object_or_404
from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework.exceptions import PermissionDenied

from .models import Course, Lesson, Enrollment, Assignment, Submission
from .serializers import (
    CourseSerializer, LessonSerializer, EnrollmentSerializer,
    AssignmentSerializer, SubmissionSerializer
)
from .cache_utils import (
    get_lessons_cache_key,
    get_assignments_cache_key,
    invalidate_lessons_cache,
    invalidate_assignments_cache,
    invalidate_course_related_cache,
)


def is_admin(user):
    return user.is_superuser or user.is_staff


def is_lecturer(user):
    return hasattr(user, 'lecturer_profile')


def is_student(user):
    return hasattr(user, 'student_profile')


def check_course_read_access(user, course):
    """Wajib dipanggil SEBELUM membaca cache Lesson/Assignment."""
    if is_admin(user):
        return
    if is_lecturer(user):
        if course.lecturer != user.lecturer_profile:
            raise PermissionDenied("Anda bukan dosen pengampu Course ini.")
        return
    if is_student(user):
        enrolled = Enrollment.objects.filter(
            student=user.student_profile,
            course=course
        ).exists()
        if not enrolled:
            raise PermissionDenied("Anda tidak terdaftar pada Course ini.")
        return
    raise PermissionDenied("Akses ditolak.")


class CourseViewSet(viewsets.ModelViewSet):
    queryset = Course.objects.all()
    serializer_class = CourseSerializer
    permission_classes = [IsAuthenticated]

    def perform_destroy(self, instance):
        course_id = instance.pk
        instance.delete()
        invalidate_course_related_cache(course_id)

    @action(detail=True, methods=['get'], url_path='lessons')
    def lessons(self, request, pk=None):
        course = get_object_or_404(Course, pk=pk)

        # 1. Periksa hak akses SEBELUM membaca cache
        check_course_read_access(request.user, course)

        # 2. Baca cache (TTL 300 detik)
        key = get_lessons_cache_key(course.pk)
        data = cache.get(key)
        if data is not None:
            return Response(data, status=status.HTTP_200_OK)

        # 3. Cache MISS -> query PostgreSQL lalu simpan ke Redis
        qs = Lesson.objects.filter(course=course).order_by('order')
        data = LessonSerializer(qs, many=True).data
        cache.set(key, data, timeout=300)
        return Response(data, status=status.HTTP_200_OK)

    @action(detail=True, methods=['get'], url_path='assignments')
    def assignments(self, request, pk=None):
        course = get_object_or_404(Course, pk=pk)

        # 1. Periksa hak akses SEBELUM membaca cache
        check_course_read_access(request.user, course)

        # 2. Baca cache (TTL 120 detik)
        key = get_assignments_cache_key(course.pk)
        data = cache.get(key)
        if data is not None:
            return Response(data, status=status.HTTP_200_OK)

        # 3. Cache MISS -> query PostgreSQL lalu simpan ke Redis
        qs = Assignment.objects.filter(course=course).order_by('id')
        data = AssignmentSerializer(qs, many=True).data
        cache.set(key, data, timeout=120)
        return Response(data, status=status.HTTP_200_OK)


class EnrollmentViewSet(viewsets.ModelViewSet):
    queryset = Enrollment.objects.all()
    serializer_class = EnrollmentSerializer
    permission_classes = [IsAuthenticated]

    def create(self, request, *args, **kwargs):
        user = request.user
        student_id = request.data.get('student')
        course_id = request.data.get('course')

        if is_student(user) and int(student_id) != user.student_profile.id:
            return Response(
                {"detail": "Mahasiswa tidak boleh mendaftarkan mahasiswa lain."},
                status=status.HTTP_403_FORBIDDEN
            )

        if Enrollment.objects.filter(student_id=student_id, course_id=course_id).exists():
            return Response(
                {"detail": "Mahasiswa sudah terdaftar pada Course ini."},
                status=status.HTTP_409_CONFLICT
            )

        return super().create(request, *args, **kwargs)


class LessonViewSet(viewsets.ModelViewSet):
    queryset = Lesson.objects.all()
    serializer_class = LessonSerializer
    permission_classes = [IsAuthenticated]

    def retrieve(self, request, *args, **kwargs):
        lesson = self.get_object()
        check_course_read_access(request.user, lesson.course)
        return super().retrieve(request, *args, **kwargs)

    def create(self, request, *args, **kwargs):
        user = request.user
        course_id = request.data.get('course')

        if is_lecturer(user):
            try:
                course = Course.objects.get(id=course_id)
            except Course.DoesNotExist:
                return Response({"detail": "Course tidak ditemukan."}, status=status.HTTP_404_NOT_FOUND)
            if course.lecturer != user.lecturer_profile:
                raise PermissionDenied("Anda bukan dosen pengampu Course ini.")
            return super().create(request, *args, **kwargs)

        if is_admin(user):
            return super().create(request, *args, **kwargs)

        raise PermissionDenied("Hanya dosen pengampu atau admin yang dapat menambah Lesson.")

    def perform_create(self, serializer):
        lesson = serializer.save()
        invalidate_lessons_cache(lesson.course_id)

    def perform_update(self, serializer):
        old_course_id = serializer.instance.course_id
        lesson = serializer.save()
        # Hapus cache Course asal dan tujuan jika dipindahkan
        invalidate_lessons_cache(old_course_id, lesson.course_id)

    def perform_destroy(self, instance):
        course_id = instance.course_id
        instance.delete()
        invalidate_lessons_cache(course_id)


class AssignmentViewSet(viewsets.ModelViewSet):
    queryset = Assignment.objects.all()
    serializer_class = AssignmentSerializer
    permission_classes = [IsAuthenticated]

    def retrieve(self, request, *args, **kwargs):
        assignment = self.get_object()
        check_course_read_access(request.user, assignment.course)
        return super().retrieve(request, *args, **kwargs)

    def create(self, request, *args, **kwargs):
        user = request.user
        course_id = request.data.get('course')

        if is_student(user):
            raise PermissionDenied("Mahasiswa tidak diperbolehkan membuat Assignment.")

        if is_lecturer(user):
            try:
                course = Course.objects.get(id=course_id)
            except Course.DoesNotExist:
                return Response({"detail": "Course tidak ditemukan."}, status=status.HTTP_404_NOT_FOUND)
            if course.lecturer != user.lecturer_profile:
                raise PermissionDenied("Anda bukan dosen pengampu Course ini.")
            return super().create(request, *args, **kwargs)

        if is_admin(user):
            return super().create(request, *args, **kwargs)

        raise PermissionDenied("Akses ditolak.")

    def perform_create(self, serializer):
        assignment = serializer.save()
        invalidate_assignments_cache(assignment.course_id)

    def perform_update(self, serializer):
        old_course_id = serializer.instance.course_id
        assignment = serializer.save()
        # Hapus cache Course asal dan tujuan jika dipindahkan
        invalidate_assignments_cache(old_course_id, assignment.course_id)

    def perform_destroy(self, instance):
        course_id = instance.course_id
        instance.delete()
        invalidate_assignments_cache(course_id)


class SubmissionViewSet(viewsets.ModelViewSet):
    queryset = Submission.objects.all()
    serializer_class = SubmissionSerializer
    permission_classes = [IsAuthenticated]

    def create(self, request, *args, **kwargs):
        user = request.user
        if is_student(user):
            if request.data.get('score') is not None:
                raise PermissionDenied("Mahasiswa tidak diperbolehkan memberikan nilai.")
            data = request.data.copy()
            data['student'] = user.student_profile.id
            serializer = self.get_serializer(data=data)
            serializer.is_valid(raise_exception=True)
            self.perform_create(serializer)
            return Response(serializer.data, status=status.HTTP_201_CREATED)

        return super().create(request, *args, **kwargs)

    def partial_update(self, request, *args, **kwargs):
        submission = self.get_object()
        user = request.user

        if is_student(user):
            if submission.student != user.student_profile:
                raise PermissionDenied("Anda tidak boleh mengubah tugas mahasiswa lain.")
            if submission.score is not None:
                raise PermissionDenied("Jawaban sudah dinilai dan tidak dapat diubah.")
            if 'score' in request.data:
                raise PermissionDenied("Mahasiswa tidak diperbolehkan memberikan nilai.")
            return super().partial_update(request, *args, **kwargs)

        if is_lecturer(user):
            if submission.assignment.course.lecturer != user.lecturer_profile:
                raise PermissionDenied("Anda bukan dosen pengampu Course ini.")
            return super().partial_update(request, *args, **kwargs)

        return super().partial_update(request, *args, **kwargs)