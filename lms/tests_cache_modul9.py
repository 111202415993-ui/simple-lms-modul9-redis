from django.core.cache import cache
from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIClient

from lms.models import Lecturer, Student, Course, Lesson, Enrollment, Assignment


class LessonAssignmentCacheTest(TestCase):
    def setUp(self):
        self.client = APIClient()

        # Setup Dosen 1 (pemilik Course 1) & Dosen 2 (dosen lain)
        self.u_lec1 = User.objects.create_user(username="lec1", password="password123")
        self.lec1 = Lecturer.objects.create(user=self.u_lec1, name="Dosen 1", email="lec1@test.com")

        self.u_lec2 = User.objects.create_user(username="lec2", password="password123")
        self.lec2 = Lecturer.objects.create(user=self.u_lec2, name="Dosen 2", email="lec2@test.com")

        # Setup Mahasiswa 1 (terdaftar) & Mahasiswa 2 (tidak terdaftar)
        self.u_mhs1 = User.objects.create_user(username="mhs1", password="password123")
        self.mhs1 = Student.objects.create(user=self.u_mhs1, name="Mhs 1", email="mhs1@test.com")

        self.u_mhs2 = User.objects.create_user(username="mhs2", password="password123")
        self.mhs2 = Student.objects.create(user=self.u_mhs2, name="Mhs 2", email="mhs2@test.com")

        # Setup 2 Course
        self.course1 = Course.objects.create(title="Course 1", code="C101", lecturer=self.lec1)
        self.course2 = Course.objects.create(title="Course 2", code="C102", lecturer=self.lec1)

        # Enroll Mahasiswa 1 ke Course 1
        self.enrollment = Enrollment.objects.create(student=self.mhs1, course=self.course1)

        # Setup Lesson & Assignment di Course 1
        self.lesson = Lesson.objects.create(course=self.course1, title="Lesson Awal", order=1)
        self.assignment = Assignment.objects.create(course=self.course1, title="Tugas Awal")

        self.lessons_key1 = f"course:lessons:{self.course1.pk}"
        self.lessons_key2 = f"course:lessons:{self.course2.pk}"
        self.assignments_key1 = f"course:assignments:{self.course1.pk}"
        self.assignments_key2 = f"course:assignments:{self.course2.pk}"

        self.lessons_url = f"/api/courses/{self.course1.pk}/lessons/"
        self.assignments_url = f"/api/courses/{self.course1.pk}/assignments/"

        cache.delete_many([
            self.lessons_key1, self.lessons_key2,
            self.assignments_key1, self.assignments_key2
        ])

    def test_unauthenticated_returns_401(self):
        self.assertEqual(self.client.get(self.lessons_url).status_code, 401)
        self.assertEqual(self.client.get(self.assignments_url).status_code, 401)

    def test_lessons_miss_then_hit(self):
        self.client.force_authenticate(user=self.u_mhs1)
        self.assertIsNone(cache.get(self.lessons_key1))

        r1 = self.client.get(self.lessons_url)
        self.assertEqual(r1.status_code, 200)
        self.assertIsNotNone(cache.get(self.lessons_key1))

        r2 = self.client.get(self.lessons_url)
        self.assertEqual(r2.status_code, 200)
        self.assertEqual(r2.json(), r1.json())

    def test_assignments_miss_then_hit(self):
        self.client.force_authenticate(user=self.u_mhs1)
        self.assertIsNone(cache.get(self.assignments_key1))

        r1 = self.client.get(self.assignments_url)
        self.assertEqual(r1.status_code, 200)
        self.assertIsNotNone(cache.get(self.assignments_key1))

        r2 = self.client.get(self.assignments_url)
        self.assertEqual(r2.status_code, 200)
        self.assertEqual(r2.json(), r1.json())

    def test_forbidden_even_when_cache_exists(self):
        # Bentuk cache dulu dengan user yang berhak
        self.client.force_authenticate(user=self.u_mhs1)
        self.client.get(self.lessons_url)
        self.client.get(self.assignments_url)
        self.assertIsNotNone(cache.get(self.lessons_key1))
        self.assertIsNotNone(cache.get(self.assignments_key1))

        # Mahasiswa lain (tidak enrolled) tetap harus 403
        self.client.force_authenticate(user=self.u_mhs2)
        self.assertEqual(self.client.get(self.lessons_url).status_code, 403)
        self.assertEqual(self.client.get(self.assignments_url).status_code, 403)

    def test_forbidden_after_enrollment_revoked(self):
        self.client.force_authenticate(user=self.u_mhs1)
        self.assertEqual(self.client.get(self.lessons_url).status_code, 200)
        self.assertIsNotNone(cache.get(self.lessons_key1))

        # Cabut keanggotaan
        self.enrollment.delete()

        # Tetap harus 403 meskipun cache masih ada
        self.assertEqual(self.client.get(self.lessons_url).status_code, 403)
        self.assertEqual(self.client.get(self.assignments_url).status_code, 403)

    def test_lesson_invalidation_on_update_and_move(self):
        self.client.force_authenticate(user=self.u_lec1)
        self.client.get(self.lessons_url)
        self.client.get(f"/api/courses/{self.course2.pk}/lessons/")
        self.assertIsNotNone(cache.get(self.lessons_key1))
        self.assertIsNotNone(cache.get(self.lessons_key2))

        with self.captureOnCommitCallbacks(execute=True):
            r = self.client.patch(
                f"/api/lessons/{self.lesson.pk}/",
                {"title": "Lesson Pindah", "course": self.course2.pk},
                format="json"
            )
        self.assertEqual(r.status_code, 200)
        self.assertIsNone(cache.get(self.lessons_key1))
        self.assertIsNone(cache.get(self.lessons_key2))

    def test_assignment_invalidation_on_delete(self):
        self.client.force_authenticate(user=self.u_lec1)
        self.client.get(self.assignments_url)
        self.assertIsNotNone(cache.get(self.assignments_key1))

        with self.captureOnCommitCallbacks(execute=True):
            r = self.client.delete(f"/api/assignments/{self.assignment.pk}/")
        self.assertEqual(r.status_code, 204)
        self.assertIsNone(cache.get(self.assignments_key1))