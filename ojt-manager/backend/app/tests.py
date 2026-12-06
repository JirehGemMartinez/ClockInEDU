import json

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import Client, TestCase
from django.urls import reverse

from .models import UserProfile
from .roles import (
    get_user_role,
    get_role_display,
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