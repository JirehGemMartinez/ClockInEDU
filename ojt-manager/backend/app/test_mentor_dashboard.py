
"""
OJT MANAGER — PHASE 7.4
INDUSTRY MENTOR DASHBOARD API TESTS

TEST COVERAGE

1. Authentication.
2. Mentor role authorization.
3. Permission enforcement.
4. Assigned-placement isolation.
5. Attendance review queue.
6. Incomplete attendance exclusion.
7. Daily-log review queue.
8. Progress integration.
9. Risk classification integration.
10. Workplace evaluation ownership.
11. Academic evaluation exclusion.
12. Empty dashboard behavior.
13. Non-active placement handling.
14. Private response headers.
15. Review queue limits.

All records are generated inside Django's test database.
"""

from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from app.models import (
    Attendance,
    DailyLog,
    Evaluation,
    EvaluationCriterion,
    InternshipPlacement,
    Organization,
    SystemSetting,
    UserProfile,
)


User = get_user_model()


class MentorDashboardAPITests(TestCase):
    """
    HTTP-level tests for the Phase 7.4 Mentor dashboard.
    """

    PASSWORD = "MentorDashboard_TestPassword_2026!"

    def setUp(self):
        """Create test accounts and initial assigned placement."""

        self.mentor = self.create_user(
            "mentor_dashboard",
            "industry_mentor",
        )

        self.other_mentor = self.create_user(
            "other_dashboard_mentor",
            "industry_mentor",
        )

        self.student = self.create_user(
            "mentor_dashboard_student",
            "student",
        )

        self.other_student = self.create_user(
            "other_mentor_student",
            "student",
        )

        self.adviser = self.create_user(
            "mentor_dashboard_adviser",
            "faculty_adviser",
        )

        self.admin = self.create_user(
            "mentor_dashboard_admin",
            "system_admin",
        )

        self.organization = Organization.objects.create(
            name="Mentor Dashboard Test Organization",
        )

        self.today = timezone.localdate()

        self.placement = self.create_placement(
            student=self.student,
            mentor=self.mentor,
            status="active",
        )

        self.other_placement = self.create_placement(
            student=self.other_student,
            mentor=self.other_mentor,
            status="active",
        )

        self.dashboard_url = reverse(
            "api_mentor_dashboard"
        )

    # ========================================================
    # TEST FIXTURE HELPERS
    # ========================================================

    def create_user(self, username, role):
        """
        PURPOSE:
            Create a test account with an OJT role.

        PARAMETERS:
            username:
                Unique test username.

            role:
                Value from UserProfile.ROLE_CHOICES.

        RETURNS:
            Django User instance.
        """

        user = User.objects.create_user(
            username=username,
            password=self.PASSWORD,
        )

        UserProfile.objects.create(
            user=user,
            role=role,
        )

        return user

    def create_placement(
        self,
        *,
        student,
        mentor,
        status="active",
        required_hours="100.00",
    ):
        """
        Create an internship placement assigned to a specific Mentor.
        """

        return InternshipPlacement.objects.create(
            student=student,
            organization=self.organization,
            industry_mentor=mentor,
            faculty_adviser=self.adviser,
            required_hours=Decimal(required_hours),
            start_date=self.today - timedelta(days=30),
            end_date=self.today + timedelta(days=30),
            status=status,
        )

    def create_attendance(
        self,
        *,
        placement=None,
        status="pending",
        completed=True,
        daily_log_status=None,
        hours=8,
        day_offset=1,
    ):
        """
        Create an attendance record and optionally its DailyLog.

        Incomplete records deliberately have no clock-out timestamp.
        """

        placement = placement or self.placement

        work_date = (
            self.today - timedelta(days=day_offset)
        )

        clock_in = timezone.now() - timedelta(hours=10)

        clock_out = (
            clock_in + timedelta(hours=hours)
            if completed else None
        )

        attendance = Attendance.objects.create(
            placement=placement,
            work_date=work_date,
            clock_in=clock_in,
            clock_out=clock_out,
            break_deduction_minutes=0,
            status=status,
        )

        daily_log = None

        if daily_log_status is not None:

            daily_log = DailyLog.objects.create(
                attendance=attendance,
                placement=placement,
                work_date=work_date,
                task_description=(
                    "Completed assigned workplace activities."
                ),
                status=daily_log_status,
            )

        return attendance, daily_log

    def create_workplace_evaluation(
        self,
        *,
        placement=None,
        mentor=None,
        status="draft",
        grade=None,
        period_offset=0,
    ):
        """
        Create a test workplace evaluation.

        The evaluator must be explicitly provided to test ownership.
        """

        placement = placement or self.placement
        mentor = mentor or self.mentor

        period_start = (
            self.today
            - timedelta(days=30 + period_offset)
        )

        period_end = (
            self.today
            - timedelta(days=period_offset)
        )

        return Evaluation.objects.create(
            placement=placement,
            evaluator=mentor,
            evaluation_type="workplace",
            period_start=period_start,
            period_end=period_end,
            final_grade=grade,
            comments="Workplace performance assessment.",
            status=status,
        )

    def authenticate_mentor(self):
        """Log in the primary Industry Mentor."""

        self.client.force_login(self.mentor)

    def get_dashboard(self):
        """Send a GET request to the Mentor dashboard endpoint."""

        return self.client.get(
            self.dashboard_url
        )

    # ========================================================
    # 1. AUTHENTICATION AND AUTHORIZATION
    # ========================================================

    def test_dashboard_requires_authentication(self):
        """Unauthenticated requests cannot retrieve Mentor information."""

        response = self.get_dashboard()

        self.assertEqual(
            response.status_code,
            401,
        )

    def test_assigned_mentor_can_access_dashboard(self):
        """The assigned Industry Mentor receives a successful response."""

        self.authenticate_mentor()

        response = self.get_dashboard()

        self.assertEqual(
            response.status_code,
            200,
            response.content,
        )

        self.assertTrue(
            response.json()["success"]
        )

    def test_student_cannot_access_mentor_dashboard(self):
        """Student role must not access supervisory dashboard information."""

        self.client.force_login(self.student)

        response = self.get_dashboard()

        self.assertEqual(
            response.status_code,
            403,
        )

    def test_faculty_adviser_cannot_access_mentor_dashboard(self):
        """Faculty Advisers must use their own dashboard endpoint."""

        self.client.force_login(self.adviser)

        response = self.get_dashboard()

        self.assertEqual(
            response.status_code,
            403,
        )

    def test_system_admin_cannot_access_mentor_dashboard(self):
        """System Administrator does not inherit Mentor permissions."""

        self.client.force_login(self.admin)

        response = self.get_dashboard()

        self.assertEqual(
            response.status_code,
            403,
        )

    def test_dashboard_rejects_non_get_requests(self):
        """The dashboard cannot be modified through POST."""

        self.authenticate_mentor()

        response = self.client.post(
            self.dashboard_url,
        )

        self.assertEqual(
            response.status_code,
            405,
        )

    # ========================================================
    # 2. PLACEMENT OWNERSHIP
    # ========================================================

    def test_dashboard_returns_only_assigned_placements(self):
        """The Mentor sees their own assigned Student placements only."""

        self.authenticate_mentor()

        response = self.get_dashboard()

        self.assertEqual(
            response.status_code,
            200,
        )

        returned_ids = {
            item["placement"]["id"]
            for item in response.json()["result"]["placements"]
        }

        self.assertEqual(
            returned_ids,
            {self.placement.pk},
        )

        self.assertNotIn(
            self.other_placement.pk,
            returned_ids,
        )

    def test_client_cannot_select_another_mentors_dashboard(self):
        """Client-supplied Mentor IDs must not override request.user."""

        self.authenticate_mentor()

        response = self.client.get(
            self.dashboard_url,
            {
                "mentor_id": self.other_mentor.pk,
            },
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        returned_ids = {
            item["placement"]["id"]
            for item in response.json()["result"]["placements"]
        }

        self.assertEqual(
            returned_ids,
            {self.placement.pk},
        )

    # ========================================================
    # 3. ATTENDANCE REVIEW QUEUE
    # ========================================================

    def test_attendance_summary_distinguishes_reviewable_and_incomplete(self):
        """
        Pending attendance is separated from valid actionable records.
        """

        self.create_attendance(
            status="pending",
            completed=True,
            day_offset=1,
        )

        self.create_attendance(
            status="pending",
            completed=False,
            day_offset=2,
        )

        self.authenticate_mentor()

        response = self.get_dashboard()

        summary = (
            response.json()["result"]["summary"]["attendance"]
        )

        self.assertEqual(
            summary["pending_total"],
            2,
        )

        self.assertEqual(
            summary["pending_reviewable"],
            1,
        )

        self.assertEqual(
            summary["pending_incomplete"],
            1,
        )

    def test_attendance_queue_contains_only_valid_pending_records(self):
        """Incomplete attendance cannot appear as an actionable review."""

        self.create_attendance(
            status="pending",
            completed=True,
            day_offset=1,
        )

        self.create_attendance(
            status="pending",
            completed=False,
            day_offset=2,
        )

        self.authenticate_mentor()

        result = self.get_dashboard().json()["result"]

        queue = result["review_queues"]["attendance"]

        self.assertEqual(
            queue["total"],
            1,
        )

        self.assertEqual(
            len(queue["items"]),
            1,
        )

        self.assertEqual(
            queue["items"][0]["status"],
            "pending",
        )

        self.assertIn(
            "/review/",
            queue["items"][0]["review_endpoint"],
        )

    # ========================================================
    # 4. DAILY-LOG REVIEW QUEUE
    # ========================================================

    def test_daily_log_summary_distinguishes_reviewable_records(self):
        """Daily-log counts distinguish pending logs from actionable logs."""

        self.create_attendance(
            status="pending",
            completed=True,
            daily_log_status="pending",
            day_offset=1,
        )

        self.create_attendance(
            status="pending",
            completed=False,
            daily_log_status="pending",
            day_offset=2,
        )

        self.authenticate_mentor()

        result = self.get_dashboard().json()["result"]

        summary = result["summary"]["daily_logs"]

        self.assertEqual(
            summary["pending_total"],
            2,
        )

        self.assertEqual(
            summary["pending_reviewable"],
            1,
        )

    def test_daily_log_queue_excludes_incomplete_attendance(self):
        """Only logs linked to completed valid attendance are reviewable."""

        self.create_attendance(
            status="pending",
            completed=True,
            daily_log_status="pending",
            day_offset=1,
        )

        self.create_attendance(
            status="pending",
            completed=False,
            daily_log_status="pending",
            day_offset=2,
        )

        self.authenticate_mentor()

        result = self.get_dashboard().json()["result"]

        queue = result["review_queues"]["daily_logs"]

        self.assertEqual(
            queue["total"],
            1,
        )

        self.assertEqual(
            len(queue["items"]),
            1,
        )

        self.assertEqual(
            queue["items"][0]["status"],
            "pending",
        )

    # ========================================================
    # 5. PROGRESS AND RISK INTEGRATION
    # ========================================================

    def test_dashboard_reuses_authoritative_progress_service(self):
        """Approved progress must use the Phase 4 service."""

        self.create_attendance(
            status="approved",
            completed=True,
            daily_log_status="approved",
            hours=4,
            day_offset=1,
        )

        self.authenticate_mentor()

        result = self.get_dashboard().json()["result"]

        placement = result["placements"][0]

        progress = placement["progress"]

        self.assertEqual(
            progress["required_hours"],
            "100.00",
        )

        self.assertEqual(
            progress["approved_hours"],
            "4.00",
        )

        self.assertEqual(
            progress["completion_percentage"],
            "4.00",
        )

    def test_unconfigured_risk_thresholds_are_not_invented(self):
        """Missing institutional configuration remains explicit."""

        self.authenticate_mentor()

        result = self.get_dashboard().json()["result"]

        risk = result["placements"][0]["risk_assessment"]

        self.assertEqual(
            risk["threshold_configuration_status"],
            "missing",
        )

        self.assertEqual(
            risk["classification"],
            "not_configured",
        )

    def test_configured_risk_thresholds_are_used(self):
        """Mentor dashboard consumes the existing Phase 7.2 calculation."""

        SystemSetting.objects.create(
            key="risk_classification_thresholds",
            value={
                "on_track_max_gap_percentage_points": 5,
                "critical_gap_percentage_points": 20,
            },
            description="Temporary test thresholds.",
        )

        self.create_attendance(
            status="approved",
            completed=True,
            daily_log_status="approved",
            hours=4,
            day_offset=1,
        )

        self.authenticate_mentor()

        result = self.get_dashboard().json()["result"]

        risk = result["placements"][0]["risk_assessment"]

        self.assertEqual(
            risk["classification"],
            "critical",
        )

        self.assertEqual(
            result["summary"]["risk_classifications"]["critical"],
            1,
        )

    # ========================================================
    # 6. WORKPLACE EVALUATION OWNERSHIP
    # ========================================================

    def test_dashboard_lists_mentor_owned_workplace_evaluations(self):
        """Mentor sees their own workplace evaluation workflow."""

        self.create_workplace_evaluation(
            status="draft",
            period_offset=0,
        )

        self.create_workplace_evaluation(
            status="submitted",
            grade=Decimal("85.50"),
            period_offset=100,
        )

        self.authenticate_mentor()

        result = self.get_dashboard().json()["result"]

        placement = result["placements"][0]

        summary = placement["workplace_evaluation_summary"]

        self.assertEqual(
            summary["total"],
            2,
        )

        self.assertEqual(
            summary["draft"],
            1,
        )

        self.assertEqual(
            summary["submitted"],
            1,
        )

        draft = next(
            item
            for item in placement["workplace_evaluations"]
            if item["status"] == "draft"
        )

        self.assertTrue(
            draft["can_edit"]
        )

        self.assertTrue(
            draft["can_submit"]
        )

    def test_dashboard_excludes_other_mentors_and_academic_evaluations(self):
        """
        Evaluations must match both Mentor ownership and workplace type.
        """

        own_evaluation = self.create_workplace_evaluation(
            status="draft",
        )

        self.create_workplace_evaluation(
            placement=self.other_placement,
            mentor=self.other_mentor,
            status="submitted",
        )

        Evaluation.objects.create(
            placement=self.placement,
            evaluator=self.adviser,
            evaluation_type="academic",
            status="finalized",
            final_grade=Decimal("95.00"),
        )

        self.authenticate_mentor()

        result = self.get_dashboard().json()["result"]

        returned_evaluations = (
            result["placements"][0]["workplace_evaluations"]
        )

        self.assertEqual(
            len(returned_evaluations),
            1,
        )

        self.assertEqual(
            returned_evaluations[0]["id"],
            own_evaluation.pk,
        )

        self.assertEqual(
            returned_evaluations[0]["evaluation_type"],
            "workplace",
        )

    def test_unconfigured_mentor_rubric_is_reported(self):
        """The service must not invent workplace evaluation criteria."""

        self.authenticate_mentor()

        result = self.get_dashboard().json()["result"]

        evaluation_summary = (
            result["summary"]["workplace_evaluations"]
        )

        self.assertFalse(
            evaluation_summary["rubric_configured"]
        )

        self.assertEqual(
            evaluation_summary["active_rubric_criteria"],
            0,
        )

    # ========================================================
    # 7. PLACEMENT STATUS AND EMPTY DASHBOARD
    # ========================================================

    def test_completed_placement_remains_visible(self):
        """Historical assigned placements remain available to their Mentor."""

        self.placement.status = "completed"

        self.placement.save(
            update_fields=["status"]
        )

        self.authenticate_mentor()

        result = self.get_dashboard().json()["result"]

        self.assertEqual(
            len(result["placements"]),
            1,
        )

        self.assertEqual(
            result["placements"][0]["placement"]["status"],
            "completed",
        )

        self.assertEqual(
            result["placements"][0]["risk_assessment"]["classification"],
            "not_applicable",
        )

    def test_mentor_without_assignments_receives_empty_dashboard(self):
        """A Mentor without assigned placements receives valid empty data."""

        unassigned_mentor = self.create_user(
            "mentor_without_students",
            "industry_mentor",
        )

        self.client.force_login(unassigned_mentor)

        response = self.get_dashboard()

        self.assertEqual(
            response.status_code,
            200,
        )

        result = response.json()["result"]

        self.assertEqual(
            result["placements"],
            [],
        )

        self.assertEqual(
            result["summary"]["assigned_placements"],
            0,
        )

        self.assertEqual(
            result["summary"]["attendance"]["pending_reviewable"],
            0,
        )

    # ========================================================
    # 8. QUEUE LIMIT AND RESPONSE PRIVACY
    # ========================================================

    def test_review_queue_is_limited_to_configured_item_count(self):
        """Dashboard queue responses are capped at ten items."""

        for offset in range(1, 13):

            self.create_attendance(
                status="pending",
                completed=True,
                day_offset=offset,
            )

        self.authenticate_mentor()

        result = self.get_dashboard().json()["result"]

        queue = result["review_queues"]["attendance"]

        self.assertEqual(
            queue["total"],
            12,
        )

        self.assertEqual(
            len(queue["items"]),
            10,
        )

        self.assertTrue(
            queue["items_truncated"]
        )

    def test_dashboard_response_is_private_and_not_cacheable(self):
        """Sensitive supervisory dashboard data must not be publicly cached."""

        self.authenticate_mentor()

        response = self.get_dashboard()

        self.assertEqual(
            response.status_code,
            200,
        )

        self.assertEqual(
            response["Cache-Control"],
            "private, no-store",
        )
