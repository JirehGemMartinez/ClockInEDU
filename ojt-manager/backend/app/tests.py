import json

from datetime import date
from decimal import Decimal

from django.contrib.auth.models import AnonymousUser, User
from django.core.cache import cache
from django.http import JsonResponse
from django.test import Client, RequestFactory, TestCase
from django.urls import reverse

from .middleware import RBACMiddleware
from .models import (
    Attendance,
    AttendanceCorrection,
    DailyLog,
    InternshipPlacement,
    Organization,
    UserProfile,
)
from .ownership import (
    can_access_record,
    filter_queryset_for_user,
    get_accessible_placements,
    get_record_placement,
)
from .permissions import (
    ALL_PERMISSIONS,
    ROLE_PERMISSIONS,
    has_permission,
    permission_required,
    role_required,
)
from .roles import (
    ROLE_STUDENT,
    ROLE_INDUSTRY_MENTOR,
    ROLE_FACULTY_ADVISER,
    ROLE_SYSTEM_ADMIN,
    VALID_ROLES,
    get_role_display,
    get_user_role,
    has_role,
    is_valid_role,
)


class AuthenticationEndpointTests(TestCase):

    def setUp(self):
        self.password = "OJT_TestPassword_2026!"

        self.user = User.objects.create_user(
            username="student_test",
            email="student@example.com",
            password=self.password,
            first_name="Test",
            last_name="Student",
        )

        UserProfile.objects.create(
            user=self.user,
            role="student",
        )

    def post_json(self, endpoint, data):
        return self.client.post(
            reverse(endpoint),
            data=json.dumps(data),
            content_type="application/json",
        )

    def test_successful_login(self):
        response = self.post_json(
            "api_login",
            {
                "username": "student_test",
                "password": self.password,
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["success"])

        self.assertEqual(
            response.json()["user"]["role"],
            "student",
        )

    def test_invalid_credentials(self):
        response = self.post_json(
            "api_login",
            {
                "username": "student_test",
                "password": "WrongPassword",
            },
        )

        self.assertEqual(response.status_code, 401)

    def test_missing_profile_cannot_login(self):
        user = User.objects.create_user(
            username="unassigned_test",
            password=self.password,
        )

        response = self.post_json(
            "api_login",
            {
                "username": user.username,
                "password": self.password,
            },
        )

        self.assertEqual(response.status_code, 403)

    def test_current_user_requires_authentication(self):
        response = self.client.get(
            reverse("api_current_user")
        )

        self.assertEqual(response.status_code, 401)

    def test_current_user_after_login(self):
        self.post_json(
            "api_login",
            {
                "username": "student_test",
                "password": self.password,
            },
        )

        response = self.client.get(
            reverse("api_current_user")
        )

        self.assertEqual(response.status_code, 200)

        self.assertEqual(
            response.json()["user"]["username"],
            "student_test",
        )

    def test_logout(self):
        self.post_json(
            "api_login",
            {
                "username": "student_test",
                "password": self.password,
            },
        )

        response = self.client.post(
            reverse("api_logout")
        )

        self.assertEqual(response.status_code, 200)

        response = self.client.get(
            reverse("api_current_user")
        )

        self.assertEqual(response.status_code, 401)

    def test_password_is_hashed(self):
        self.assertNotEqual(
            self.user.password,
            self.password,
        )

        self.assertTrue(
            self.user.check_password(self.password)
        )


class AuthenticationCSRFSecurityTests(TestCase):

    def test_login_requires_csrf_token(self):
        client = Client(enforce_csrf_checks=True)

        csrf_response = client.get(
            reverse("api_csrf")
        )

        self.assertEqual(csrf_response.status_code, 200)

        csrf_token = csrf_response.json()["csrfToken"]

        response = client.post(
            reverse("api_login"),
            data=json.dumps({
                "username": "student_test",
                "password": "OJT_TestPassword_2026!",
            }),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=csrf_token,
        )

        # The request passes CSRF validation.
        # Invalid credentials are expected because this
        # independent CSRF test client has no test user.
        self.assertEqual(response.status_code, 401)


class PasswordSecurityTests(TestCase):

    def setUp(self):
        # Clear throttling data between tests.
        cache.clear()

        self.password = "OJT_TestPassword_2026!"

        self.user = User.objects.create_user(
            username="student_test",
            email="student@example.com",
            password=self.password,
        )

        UserProfile.objects.create(
            user=self.user,
            role="student",
        )

    def post_json(self, endpoint, data, client=None):
        active_client = client or self.client

        return active_client.post(
            reverse(endpoint),
            data=json.dumps(data),
            content_type="application/json",
        )

    def test_password_change_requires_authentication(self):
        response = self.post_json(
            "api_password_change",
            {
                "old_password": self.password,
                "new_password1": "New_OJT_Password_2026!",
                "new_password2": "New_OJT_Password_2026!",
            },
        )

        self.assertEqual(response.status_code, 401)

    def test_successful_password_change_preserves_session(self):
        self.client.force_login(self.user)

        new_password = "New_OJT_Password_2026!"

        response = self.post_json(
            "api_password_change",
            {
                "old_password": self.password,
                "new_password1": new_password,
                "new_password2": new_password,
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["success"])

        self.user.refresh_from_db()

        self.assertTrue(
            self.user.check_password(new_password)
        )

        self.assertFalse(
            self.user.check_password(self.password)
        )

        # update_session_auth_hash should keep the user logged in.
        current_user_response = self.client.get(
            reverse("api_current_user")
        )

        self.assertEqual(current_user_response.status_code, 200)

    def test_password_change_rejects_wrong_old_password(self):
        self.client.force_login(self.user)

        response = self.post_json(
            "api_password_change",
            {
                "old_password": "DefinitelyWrongPassword!",
                "new_password1": "New_OJT_Password_2026!",
                "new_password2": "New_OJT_Password_2026!",
            },
        )

        self.assertEqual(response.status_code, 400)

        self.assertIn(
            "old_password",
            response.json()["errors"],
        )

    def test_password_change_rejects_mismatched_new_passwords(self):
        self.client.force_login(self.user)

        response = self.post_json(
            "api_password_change",
            {
                "old_password": self.password,
                "new_password1": "New_OJT_Password_2026!",
                "new_password2": "Different_OJT_Password_2026!",
            },
        )

        self.assertEqual(response.status_code, 400)

        self.assertIn(
            "new_password2",
            response.json()["errors"],
        )

    def test_password_change_rejects_weak_password(self):
        self.client.force_login(self.user)

        response = self.post_json(
            "api_password_change",
            {
                "old_password": self.password,
                "new_password1": "12345678",
                "new_password2": "12345678",
            },
        )

        self.assertEqual(response.status_code, 400)
        self.assertTrue(response.json()["errors"])

    def test_login_is_throttled_after_five_failed_attempts(self):
        for _ in range(5):
            response = self.post_json(
                "api_login",
                {
                    "username": "student_test",
                    "password": "WrongPassword!",
                },
            )

            self.assertEqual(response.status_code, 401)

        # A subsequent login attempt is blocked,
        # even when the correct password is supplied.
        response = self.post_json(
            "api_login",
            {
                "username": "student_test",
                "password": self.password,
            },
        )

        self.assertEqual(response.status_code, 429)

        self.assertEqual(
            response["Retry-After"],
            "900",
        )

    def test_successful_login_clears_failed_attempt_counter(self):
        for _ in range(2):
            response = self.post_json(
                "api_login",
                {
                    "username": "student_test",
                    "password": "WrongPassword!",
                },
            )

            self.assertEqual(response.status_code, 401)

        # Correct credentials should clear the failed-login counter.
        response = self.post_json(
            "api_login",
            {
                "username": "student_test",
                "password": self.password,
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["success"])

class RoleIdentificationTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            username="role_test_student",
            password="TestPassword_2026!",
        )

        UserProfile.objects.create(
            user=self.user,
            role="student",
        )

    def test_identify_student_role(self):
        role = get_user_role(self.user)

        self.assertEqual(role, "student")

    def test_identify_role_display_name(self):
        display_name = get_role_display("student")

        self.assertEqual(
            display_name,
            "Student Trainee",
        )

    def test_identify_industry_mentor_role(self):
        self.assertTrue(
            is_valid_role("industry_mentor")
        )

        self.assertEqual(
            get_role_display("industry_mentor"),
            "Industry Mentor",
        )

    def test_identify_faculty_adviser_role(self):
        self.assertTrue(
            is_valid_role("faculty_adviser")
        )

        self.assertEqual(
            get_role_display("faculty_adviser"),
            "Faculty Adviser",
        )

    def test_identify_system_admin_role(self):
        self.assertTrue(
            is_valid_role("system_admin")
        )

        self.assertEqual(
            get_role_display("system_admin"),
            "System Administrator",
        )

    def test_reject_invalid_role(self):
        self.assertFalse(
            is_valid_role("unknown_role")
        )

    def test_check_user_role(self):
        self.assertTrue(
            has_role(self.user, "student")
        )

        self.assertFalse(
            has_role(self.user, "industry_mentor")
        )

    def test_unauthenticated_user_has_no_role(self):
        anonymous_user = User.objects.none()

        self.assertIsNone(
            get_user_role(None)
        )

class RBACMiddlewareTests(TestCase):

    def setUp(self):
        self.factory = RequestFactory()

        self.middleware = RBACMiddleware(
            lambda request: JsonResponse({"success": True})
        )

        self.student = self.create_user(
            "rbac_student",
            "student",
        )

        self.mentor = self.create_user(
            "rbac_mentor",
            "industry_mentor",
        )

        self.adviser = self.create_user(
            "rbac_adviser",
            "faculty_adviser",
        )

        self.admin = self.create_user(
            "rbac_admin",
            "system_admin",
        )

    def create_user(self, username, role):
        user = User.objects.create_user(
            username=username,
            password="OJT_TestPassword_2026!",
        )

        UserProfile.objects.create(
            user=user,
            role=role,
        )

        return user

    def check_access(self, user, protected_view):
        request = self.factory.get("/protected/")
        request.user = user

        return self.middleware.process_view(
            request,
            protected_view,
            (),
            {},
        )

    def test_anonymous_user_is_denied(self):

        @role_required("student")
        def protected_view(request):
            return JsonResponse({"success": True})

        response = self.check_access(
            AnonymousUser(),
            protected_view,
        )

        self.assertEqual(response.status_code, 401)

    def test_user_without_profile_is_denied(self):
        user = User.objects.create_user(
            username="rbac_unassigned",
            password="OJT_TestPassword_2026!",
        )

        @role_required("student")
        def protected_view(request):
            return JsonResponse({"success": True})

        response = self.check_access(
            user,
            protected_view,
        )

        self.assertEqual(response.status_code, 403)

    def test_wrong_role_is_denied(self):

        @role_required("industry_mentor")
        def mentor_view(request):
            return JsonResponse({"success": True})

        response = self.check_access(
            self.student,
            mentor_view,
        )

        self.assertEqual(response.status_code, 403)

    def test_correct_role_is_allowed(self):

        @role_required("student")
        def student_view(request):
            return JsonResponse({"success": True})

        response = self.check_access(
            self.student,
            student_view,
        )

        self.assertIsNone(response)

    def test_multiple_allowed_roles(self):

        @role_required("industry_mentor", "faculty_adviser")
        def review_view(request):
            return JsonResponse({"success": True})

        mentor_response = self.check_access(
            self.mentor,
            review_view,
        )

        adviser_response = self.check_access(
            self.adviser,
            review_view,
        )

        student_response = self.check_access(
            self.student,
            review_view,
        )

        self.assertIsNone(mentor_response)
        self.assertIsNone(adviser_response)
        self.assertEqual(student_response.status_code, 403)

    def test_mentor_can_approve_attendance(self):

        @permission_required("attendance.approve")
        def approve_attendance(request):
            return JsonResponse({"success": True})

        response = self.check_access(
            self.mentor,
            approve_attendance,
        )

        self.assertIsNone(response)

    def test_student_cannot_approve_attendance(self):

        @permission_required("attendance.approve")
        def approve_attendance(request):
            return JsonResponse({"success": True})

        response = self.check_access(
            self.student,
            approve_attendance,
        )

        self.assertEqual(response.status_code, 403)

    def test_permission_lookup(self):
        self.assertTrue(
            has_permission(
                self.student,
                "attendance.submit",
            )
        )

        self.assertFalse(
            has_permission(
                self.student,
                "attendance.approve",
            )
        )

        self.assertTrue(
            has_permission(
                self.adviser,
                "milestone.grade",
            )
        )

        self.assertTrue(
            has_permission(
                self.admin,
                "user.manage",
            )
        )

    def test_invalid_role_declaration_raises_error(self):
        with self.assertRaises(ValueError):
            role_required("invalid_role")

    def test_invalid_permission_declaration_raises_error(self):
        with self.assertRaises(ValueError):
            permission_required("invalid.permission")

#  RECORD OWNERSHIP TESTS
class RecordOwnershipTests(TestCase):

    def setUp(self):
        self.organization = Organization.objects.create(
            name="Task 3.5 Test Organization",
            address="Test Address",
        )

        # Create users for each OJT role.
        self.student_a = self.create_user(
            "ownership_student_a",
            ROLE_STUDENT,
        )

        self.student_b = self.create_user(
            "ownership_student_b",
            ROLE_STUDENT,
        )

        self.mentor_a = self.create_user(
            "ownership_mentor_a",
            ROLE_INDUSTRY_MENTOR,
        )

        self.mentor_b = self.create_user(
            "ownership_mentor_b",
            ROLE_INDUSTRY_MENTOR,
        )

        self.adviser_a = self.create_user(
            "ownership_adviser_a",
            ROLE_FACULTY_ADVISER,
        )

        self.adviser_b = self.create_user(
            "ownership_adviser_b",
            ROLE_FACULTY_ADVISER,
        )

        self.admin = self.create_user(
            "ownership_admin",
            ROLE_SYSTEM_ADMIN,
        )

        # Placement A belongs to Student A.
        self.placement_a = self.create_placement(
            student=self.student_a,
            mentor=self.mentor_a,
            adviser=self.adviser_a,
        )

        # Placement B belongs to Student B.
        self.placement_b = self.create_placement(
            student=self.student_b,
            mentor=self.mentor_b,
            adviser=self.adviser_b,
        )

        # Attendance records for both placements.
        self.attendance_a = Attendance.objects.create(
            placement=self.placement_a,
            work_date=date(2026, 12, 1),
        )

        self.attendance_b = Attendance.objects.create(
            placement=self.placement_b,
            work_date=date(2026, 12, 1),
        )

        # Daily logs for both placements.
        self.daily_log_a = DailyLog.objects.create(
            placement=self.placement_a,
            attendance=self.attendance_a,
            work_date=date(2026, 12, 1),
            task_description="Student A daily work.",
        )

        self.daily_log_b = DailyLog.objects.create(
            placement=self.placement_b,
            attendance=self.attendance_b,  # ADD THIS
            work_date=date(2026, 12, 1),
            task_description="Student B daily work.",
        )

        # Attendance correction linked to Student A's attendance.
        self.correction_a = AttendanceCorrection.objects.create(
            attendance=self.attendance_a,
            requested_by=self.student_a,
            reason="Test attendance correction.",
        )

    def create_user(self, username, role):
        user = User.objects.create_user(
            username=username,
            password="OJT_TestPassword_2026!",
        )

        UserProfile.objects.create(
            user=user,
            role=role,
        )

        return user

    def create_placement(self, student, mentor, adviser):
        return InternshipPlacement.objects.create(
            student=student,
            organization=self.organization,
            industry_mentor=mentor,
            faculty_adviser=adviser,
            required_hours=Decimal("500.00"),
            start_date=date(2026, 12, 1),
        )

    # --------------------------------------------------------
    # AUTHENTICATION AND ROLE VALIDATION
    # --------------------------------------------------------

    def test_anonymous_user_has_no_accessible_placements(self):
        placements = get_accessible_placements(
            AnonymousUser()
        )

        self.assertEqual(placements.count(), 0)

    def test_user_without_profile_has_no_accessible_placements(self):
        user = User.objects.create_user(
            username="ownership_unassigned",
            password="OJT_TestPassword_2026!",
        )

        placements = get_accessible_placements(user)

        self.assertEqual(placements.count(), 0)

    # --------------------------------------------------------
    # PLACEMENT OWNERSHIP
    # --------------------------------------------------------

    def test_student_only_accesses_own_placements(self):
        placements = get_accessible_placements(
            self.student_a
        )

        self.assertQuerySetEqual(
            placements.order_by("pk"),
            [self.placement_a],
            transform=lambda placement: placement,
        )

    def test_mentor_only_accesses_assigned_placements(self):
        placements = get_accessible_placements(
            self.mentor_a
        )

        self.assertQuerySetEqual(
            placements.order_by("pk"),
            [self.placement_a],
            transform=lambda placement: placement,
        )

    def test_adviser_only_accesses_advised_placements(self):
        placements = get_accessible_placements(
            self.adviser_a
        )

        self.assertQuerySetEqual(
            placements.order_by("pk"),
            [self.placement_a],
            transform=lambda placement: placement,
        )

    def test_admin_can_access_all_placement_records(self):
        placements = get_accessible_placements(
            self.admin
        )

        self.assertEqual(placements.count(), 2)

    def test_student_placement_queryset_is_filtered(self):
        placements = filter_queryset_for_user(
            InternshipPlacement.objects.all(),
            self.student_a,
        )

        self.assertEqual(placements.count(), 1)
        self.assertTrue(
            placements.filter(pk=self.placement_a.pk).exists()
        )

        self.assertFalse(
            placements.filter(pk=self.placement_b.pk).exists()
        )

    # --------------------------------------------------------
    # ATTENDANCE OWNERSHIP
    # --------------------------------------------------------

    def test_student_attendance_queryset_is_filtered(self):
        attendance = filter_queryset_for_user(
            Attendance.objects.all(),
            self.student_a,
        )

        self.assertEqual(attendance.count(), 1)
        self.assertTrue(
            attendance.filter(pk=self.attendance_a.pk).exists()
        )

        self.assertFalse(
            attendance.filter(pk=self.attendance_b.pk).exists()
        )

    def test_student_cannot_access_another_students_attendance(self):
        self.assertTrue(
            can_access_record(
                self.student_a,
                self.attendance_a,
            )
        )

        self.assertFalse(
            can_access_record(
                self.student_a,
                self.attendance_b,
            )
        )

    def test_mentor_can_access_assigned_student_attendance(self):
        self.assertTrue(
            can_access_record(
                self.mentor_a,
                self.attendance_a,
            )
        )

        self.assertFalse(
            can_access_record(
                self.mentor_a,
                self.attendance_b,
            )
        )

    def test_adviser_can_access_advised_student_attendance(self):
        self.assertTrue(
            can_access_record(
                self.adviser_a,
                self.attendance_a,
            )
        )

        self.assertFalse(
            can_access_record(
                self.adviser_a,
                self.attendance_b,
            )
        )

    # --------------------------------------------------------
    # INDIRECT RECORD OWNERSHIP
    # --------------------------------------------------------

    def test_attendance_correction_follows_parent_ownership(self):
        placement = get_record_placement(
            self.correction_a
        )

        self.assertEqual(
            placement,
            self.placement_a,
        )

        self.assertTrue(
            can_access_record(
                self.student_a,
                self.correction_a,
            )
        )

        self.assertFalse(
            can_access_record(
                self.student_b,
                self.correction_a,
            )
        )

    def test_daily_log_queryset_follows_placement_ownership(self):
        daily_logs = filter_queryset_for_user(
            DailyLog.objects.all(),
            self.student_a,
        )

        self.assertEqual(daily_logs.count(), 1)

        self.assertTrue(
            daily_logs.filter(pk=self.daily_log_a.pk).exists()
        )

        self.assertFalse(
            daily_logs.filter(pk=self.daily_log_b.pk).exists()
        )

    # --------------------------------------------------------
    # SYSTEM ADMINISTRATOR RESTRICTIONS
    # --------------------------------------------------------

    def test_admin_cannot_automatically_access_operational_records(self):
        self.assertTrue(
            can_access_record(
                self.admin,
                self.placement_a,
            )
        )

        self.assertFalse(
            can_access_record(
                self.admin,
                self.attendance_a,
            )
        )

        self.assertEqual(
            filter_queryset_for_user(
                Attendance.objects.all(),
                self.admin,
            ).count(),
            0,
        )

    # --------------------------------------------------------
    # DEFAULT DENY
    # --------------------------------------------------------

    def test_unsupported_model_queryset_is_denied(self):
        organizations = filter_queryset_for_user(
            Organization.objects.all(),
            self.student_a,
        )

        self.assertEqual(organizations.count(), 0)

# ============================================================
# PROTECTED ENDPOINT TESTS
# ============================================================

class ProtectedResourceEndpointTests(TestCase):

    def setUp(self):
        self.organization = Organization.objects.create(
            name="Task 3.6 Test Organization",
            address="Test Address",
        )

        self.student_a = self.create_user(
            "endpoint_student_a",
            "student",
        )

        self.student_b = self.create_user(
            "endpoint_student_b",
            "student",
        )

        self.mentor_a = self.create_user(
            "endpoint_mentor_a",
            "industry_mentor",
        )

        self.mentor_b = self.create_user(
            "endpoint_mentor_b",
            "industry_mentor",
        )

        self.adviser_a = self.create_user(
            "endpoint_adviser_a",
            "faculty_adviser",
        )

        self.adviser_b = self.create_user(
            "endpoint_adviser_b",
            "faculty_adviser",
        )

        self.admin = self.create_user(
            "endpoint_admin",
            "system_admin",
        )

        self.placement_a = self.create_placement(
            self.student_a,
            self.mentor_a,
            self.adviser_a,
        )

        self.placement_b = self.create_placement(
            self.student_b,
            self.mentor_b,
            self.adviser_b,
        )

        self.attendance_a = Attendance.objects.create(
            placement=self.placement_a,
            work_date=date(2026, 12, 1),
        )

        self.attendance_b = Attendance.objects.create(
            placement=self.placement_b,
            work_date=date(2026, 12, 1),
        )

        self.daily_log_a = DailyLog.objects.create(
            placement=self.placement_a,
            attendance=self.attendance_a,
            work_date=date(2026, 12, 1),
            task_description="Student A endpoint test work.",
        )

        self.daily_log_b = DailyLog.objects.create(
            placement=self.placement_b,
            attendance=self.attendance_b,
            work_date=date(2026, 12, 1),
            task_description="Student B endpoint test work.",
        )

    def create_user(self, username, role):
        user = User.objects.create_user(
            username=username,
            password="OJT_TestPassword_2026!",
        )

        UserProfile.objects.create(
            user=user,
            role=role,
        )

        return user

    def create_placement(self, student, mentor, adviser):
        return InternshipPlacement.objects.create(
            student=student,
            organization=self.organization,
            industry_mentor=mentor,
            faculty_adviser=adviser,
            required_hours=500,
            start_date=date(2026, 12, 1),
        )

    # --------------------------------------------------------
    # AUTHENTICATION
    # --------------------------------------------------------

    def test_anonymous_user_cannot_access_placements(self):
        response = self.client.get(
            reverse("api_placement_list")
        )

        self.assertEqual(response.status_code, 401)

    def test_user_without_profile_cannot_access_placements(self):
        user = User.objects.create_user(
            username="endpoint_unassigned",
            password="OJT_TestPassword_2026!",
        )

        self.client.force_login(user)

        response = self.client.get(
            reverse("api_placement_list")
        )

        self.assertEqual(response.status_code, 403)

    # --------------------------------------------------------
    # PLACEMENT ENDPOINTS
    # --------------------------------------------------------

    def test_student_sees_only_own_placements(self):
        self.client.force_login(self.student_a)

        response = self.client.get(
            reverse("api_placement_list")
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["count"], 1)

        returned_ids = [
            item["id"]
            for item in response.json()["results"]
        ]

        self.assertIn(self.placement_a.pk, returned_ids)
        self.assertNotIn(self.placement_b.pk, returned_ids)

    def test_mentor_sees_only_assigned_placements(self):
        self.client.force_login(self.mentor_a)

        response = self.client.get(
            reverse("api_placement_list")
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["count"], 1)

        self.assertEqual(
            response.json()["results"][0]["id"],
            self.placement_a.pk,
        )

    def test_adviser_sees_only_advised_placements(self):
        self.client.force_login(self.adviser_a)

        response = self.client.get(
            reverse("api_placement_list")
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["count"], 1)

        self.assertEqual(
            response.json()["results"][0]["id"],
            self.placement_a.pk,
        )

    def test_admin_can_manage_all_placement_records(self):
        self.client.force_login(self.admin)

        response = self.client.get(
            reverse("api_placement_list")
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["count"], 2)

    def test_student_cannot_read_another_placement_by_id(self):
        self.client.force_login(self.student_a)

        response = self.client.get(
            reverse(
                "api_placement_detail",
                args=[self.placement_b.pk],
            )
        )

        self.assertEqual(response.status_code, 404)

    # --------------------------------------------------------
    # ATTENDANCE ENDPOINTS
    # --------------------------------------------------------

    def test_student_sees_only_own_attendance(self):
        self.client.force_login(self.student_a)

        response = self.client.get(
            reverse("api_attendance_list")
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["count"], 1)

        self.assertEqual(
            response.json()["results"][0]["id"],
            self.attendance_a.pk,
        )

    def test_mentor_sees_assigned_students_attendance(self):
        self.client.force_login(self.mentor_a)

        response = self.client.get(
            reverse("api_attendance_list")
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["count"], 1)

        self.assertEqual(
            response.json()["results"][0]["id"],
            self.attendance_a.pk,
        )

    def test_adviser_sees_advised_students_attendance(self):
        self.client.force_login(self.adviser_a)

        response = self.client.get(
            reverse("api_attendance_list")
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["count"], 1)

        self.assertEqual(
            response.json()["results"][0]["id"],
            self.attendance_a.pk,
        )

    def test_student_cannot_access_another_attendance_by_id(self):
        self.client.force_login(self.student_a)

        response = self.client.get(
            reverse(
                "api_attendance_detail",
                args=[self.attendance_b.pk],
            )
        )

        self.assertEqual(response.status_code, 404)

    def test_admin_cannot_access_attendance_endpoint(self):
        self.client.force_login(self.admin)

        response = self.client.get(
            reverse("api_attendance_list")
        )

        self.assertEqual(response.status_code, 403)

    # --------------------------------------------------------
    # DAILY LOG ENDPOINTS
    # --------------------------------------------------------

    def test_student_sees_only_own_daily_logs(self):
        self.client.force_login(self.student_a)

        response = self.client.get(
            reverse("api_daily_log_list")
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["count"], 1)

        self.assertEqual(
            response.json()["results"][0]["id"],
            self.daily_log_a.pk,
        )

    def test_mentor_sees_assigned_students_daily_logs(self):
        self.client.force_login(self.mentor_a)

        response = self.client.get(
            reverse("api_daily_log_list")
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["count"], 1)

        self.assertEqual(
            response.json()["results"][0]["id"],
            self.daily_log_a.pk,
        )

    def test_adviser_cannot_access_daily_log_endpoint(self):
        self.client.force_login(self.adviser_a)

        response = self.client.get(
            reverse("api_daily_log_list")
        )

        self.assertEqual(response.status_code, 403)

    def test_student_cannot_access_another_daily_log_by_id(self):
        self.client.force_login(self.student_a)

        response = self.client.get(
            reverse(
                "api_daily_log_detail",
                args=[self.daily_log_b.pk],
            )
        )

        self.assertEqual(response.status_code, 404)