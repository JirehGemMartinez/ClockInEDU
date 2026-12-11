
"""
OJT MANAGER — DASHBOARD API CONTRACT TESTS

PURPOSE
    Validate the integrated HTTP contract for the four role-specific
    dashboards and the shared role-aware chart endpoint.

COVERAGE
    - Success envelope and authenticated identity.
    - Dashboard role-access matrix.
    - Authentication and valid OJT profile requirements.
    - GET-only behavior.
    - Private, non-cacheable success and access-denied responses.
    - Chart-data contract for all four supported OJT roles.

GLOSSARY
    API contract:
        Expected request method, response structure, HTTP status, and
        access behavior of an endpoint.
    RBAC:
        Role-Based Access Control; access is decided from the authenticated
        user's OJT role and the permissions registered for that role.
    Response envelope:
        The outer JSON object containing either success/result or
        success/detail.
    No-store:
        Cache-Control directive that tells clients and shared caches not
        to store the account-specific response.

TEST DESIGN
    Test accounts have no placements. Detailed business-data calculations
    and ownership boundaries remain covered by the dedicated dashboard and
    chart tests. This module focuses on cross-endpoint integration contracts.
"""

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import UserProfile
from .roles import (
    ROLE_FACULTY_ADVISER,
    ROLE_INDUSTRY_MENTOR,
    ROLE_STUDENT,
    ROLE_SYSTEM_ADMIN,
)


User = get_user_model()


class DashboardAPIContractTests(TestCase):
    """Cross-check the HTTP contract of all Phase 7 dashboard endpoints."""

    PASSWORD = "Dashboard_Contract_TestPassword_2026!"
    CHART_ENDPOINT = "api_dashboard_chart_data"

    # route name, user attribute, role identifier, response identity key
    DASHBOARD_ENDPOINTS = (
        ("api_student_dashboard", "student", ROLE_STUDENT, "student"),
        ("api_mentor_dashboard", "mentor", ROLE_INDUSTRY_MENTOR, "mentor"),
        (
            "api_faculty_adviser_dashboard",
            "adviser",
            ROLE_FACULTY_ADVISER,
            "faculty_adviser",
        ),
        (
            "api_system_admin_dashboard",
            "admin",
            ROLE_SYSTEM_ADMIN,
            "administrator",
        ),
    )

    @classmethod
    def setUpTestData(cls):
        """Create one account per supported role and one account without a profile."""

        cls.student = cls.create_role_user("contract_student", ROLE_STUDENT)
        cls.mentor = cls.create_role_user("contract_mentor", ROLE_INDUSTRY_MENTOR)
        cls.adviser = cls.create_role_user("contract_adviser", ROLE_FACULTY_ADVISER)
        cls.admin = cls.create_role_user("contract_admin", ROLE_SYSTEM_ADMIN)
        cls.user_without_profile = User.objects.create_user(
            username="contract_user_without_profile",
            password=cls.PASSWORD,
        )

    @classmethod
    def create_role_user(cls, username, role):
        """Create a Django user and attach the supplied OJT role profile."""

        user = User.objects.create_user(
            username=username,
            password=cls.PASSWORD,
        )
        UserProfile.objects.create(user=user, role=role)
        return user

    def assert_private_json_response(self, response):
        """Assert JSON content type and private, no-store cache directives."""

        self.assertTrue(response["Content-Type"].startswith("application/json"))
        cache_control = response.get("Cache-Control", "").lower()
        self.assertIn("private", cache_control)
        self.assertIn("no-store", cache_control)

    def test_each_dashboard_returns_its_role_specific_success_contract(self):
        """Each valid role receives a success envelope containing its own identity."""

        for route_name, user_attribute, _role, identity_key in self.DASHBOARD_ENDPOINTS:
            with self.subTest(endpoint=route_name):
                user = getattr(self, user_attribute)
                self.client.force_login(user)
                response = self.client.get(reverse(route_name))

                self.assertEqual(response.status_code, 200)
                self.assert_private_json_response(response)

                body = response.json()
                self.assertIs(body.get("success"), True)
                self.assertIsInstance(body.get("result"), dict)
                self.assertIn("generated_at", body["result"])
                self.assertEqual(body["result"][identity_key]["id"], user.pk)

    def test_dashboard_endpoints_enforce_the_role_access_matrix(self):
        """Each role is denied access to the other three role-specific dashboards."""

        accounts = (
            ("student", self.student),
            ("mentor", self.mentor),
            ("adviser", self.adviser),
            ("admin", self.admin),
        )

        for route_name, allowed_user_attribute, _role, _identity_key in self.DASHBOARD_ENDPOINTS:
            for user_label, user in accounts:
                if user_label == allowed_user_attribute:
                    continue

                with self.subTest(endpoint=route_name, user=user_label):
                    self.client.force_login(user)
                    response = self.client.get(reverse(route_name))

                    self.assertEqual(response.status_code, 403)
                    self.assert_private_json_response(response)
                    self.assertIs(response.json().get("success"), False)
                    self.assertIn("detail", response.json())

    def test_all_dashboard_and_chart_endpoints_require_authentication(self):
        """Unauthenticated requests receive a private JSON 401 response."""

        route_names = [
            route_name
            for route_name, _user_attribute, _role, _identity_key
            in self.DASHBOARD_ENDPOINTS
        ] + [self.CHART_ENDPOINT]

        for route_name in route_names:
            with self.subTest(endpoint=route_name):
                response = self.client.get(reverse(route_name))
                self.assertEqual(response.status_code, 401)
                self.assert_private_json_response(response)
                self.assertIs(response.json().get("success"), False)

    def test_user_without_an_ojt_profile_is_rejected(self):
        """A logged-in account without a valid OJT role cannot use protected dashboards."""

        self.client.force_login(self.user_without_profile)

        for route_name in ("api_student_dashboard", self.CHART_ENDPOINT):
            with self.subTest(endpoint=route_name):
                response = self.client.get(reverse(route_name))
                self.assertEqual(response.status_code, 403)
                self.assert_private_json_response(response)
                self.assertIs(response.json().get("success"), False)

    def test_dashboard_and_chart_endpoints_reject_post_requests(self):
        """Dashboard and chart endpoints are read-only GET endpoints."""

        endpoints_and_users = [
            (route_name, getattr(self, user_attribute))
            for route_name, user_attribute, _role, _identity_key
            in self.DASHBOARD_ENDPOINTS
        ] + [(self.CHART_ENDPOINT, self.student)]

        for route_name, user in endpoints_and_users:
            with self.subTest(endpoint=route_name):
                self.client.force_login(user)
                response = self.client.post(reverse(route_name), data={})
                self.assertEqual(response.status_code, 405)

    def test_each_role_receives_the_chart_data_contract(self):
        """All roles receive a role-matched Chart.js data envelope with aligned labels."""

        accounts = (
            (ROLE_STUDENT, self.student),
            (ROLE_INDUSTRY_MENTOR, self.mentor),
            (ROLE_FACULTY_ADVISER, self.adviser),
            (ROLE_SYSTEM_ADMIN, self.admin),
        )

        for expected_role, user in accounts:
            with self.subTest(role=expected_role):
                self.client.force_login(user)
                response = self.client.get(reverse(self.CHART_ENDPOINT))

                self.assertEqual(response.status_code, 200)
                self.assert_private_json_response(response)

                body = response.json()
                self.assertIs(body.get("success"), True)

                result = body.get("result")
                self.assertIsInstance(result, dict)
                self.assertEqual(result.get("role"), expected_role)
                self.assertEqual(result.get("chart_format"), "chartjs_data_v1")
                self.assertIn("generated_at", result)
                self.assertIsInstance(result.get("charts"), list)

                for chart in result["charts"]:
                    self.assertIn("id", chart)
                    self.assertIn("title", chart)
                    self.assertIn("type", chart)

                    chart_data = chart.get("data")
                    self.assertIsInstance(chart_data, dict)
                    self.assertIsInstance(chart_data.get("labels"), list)
                    self.assertIsInstance(chart_data.get("datasets"), list)

                    label_count = len(chart_data["labels"])
                    for dataset in chart_data["datasets"]:
                        self.assertEqual(len(dataset.get("data", [])), label_count)
