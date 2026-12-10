
"""
OJT MANAGER — PHASE 7.6
CHART DATA API TESTS

PURPOSE
    Verify that chart-ready datasets are numeric, role-scoped,
    and based on existing backend business rules.

GLOSSARY
    Chart contract:
        A chart object containing type, labels, and datasets.

    Role scope:
        The records permitted to the authenticated OJT role.

    Platform aggregate:
        A count or trend across system-level records without exposing
        individual operational student records.

TEST AREAS
    Authentication and HTTP method restrictions.
    Role-specific chart availability.
    Placement ownership and data isolation.
    Existing progress and risk service reuse.
    Chart.js-compatible structure.
    Administrator aggregate-only boundaries.
    Private cache headers.
"""

from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from app.models import (
    Attendance,
    AuditLog,
    DailyLog,
    Evaluation,
    InternshipPlacement,
    Milestone,
    MilestoneSubmission,
    Organization,
    UserProfile,
    WeeklyReport,
)


User = get_user_model()


class DashboardChartDataAPITests(TestCase):
    """HTTP-level and data-contract tests for Phase 7.6."""

    PASSWORD = "ChartData_TestPassword_2026!"

    def setUp(self):
        self.today = timezone.localdate()
        self.url = reverse("api_dashboard_chart_data")

        self.student = self.create_user("chart_student", "student")
        self.other_student = self.create_user("chart_other_student", "student")
        self.mentor = self.create_user("chart_mentor", "industry_mentor")
        self.other_mentor = self.create_user("chart_other_mentor", "industry_mentor")
        self.adviser = self.create_user("chart_adviser", "faculty_adviser")
        self.other_adviser = self.create_user("chart_other_adviser", "faculty_adviser")
        self.admin = self.create_user("chart_admin", "system_admin")

        self.organization = Organization.objects.create(
            name="Chart Data Organization",
            is_active=True,
        )

        self.other_organization = Organization.objects.create(
            name="Other Chart Data Organization",
            is_active=False,
        )

        self.placement = self.create_placement(
            student=self.student,
            mentor=self.mentor,
            adviser=self.adviser,
            organization=self.organization,
        )

        self.other_placement = self.create_placement(
            student=self.other_student,
            mentor=self.other_mentor,
            adviser=self.other_adviser,
            organization=self.other_organization,
        )

    # ========================================================
    # FIXTURE HELPERS
    # ========================================================

    def create_user(self, username, role):
        """Create a Django user with the requested OJT profile role."""

        user = User.objects.create_user(
            username=username,
            password=self.PASSWORD,
            first_name=username.replace("_", " ").title(),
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
        adviser,
        organization,
        status="active",
        required_hours="100.00",
    ):
        """Create a placement with explicit Student, Mentor, and Adviser ownership."""

        return InternshipPlacement.objects.create(
            student=student,
            organization=organization,
            industry_mentor=mentor,
            faculty_adviser=adviser,
            required_hours=Decimal(required_hours),
            start_date=self.today - timedelta(days=30),
            end_date=self.today + timedelta(days=30),
            status=status,
        )

    def create_attendance_pair(
        self,
        *,
        placement=None,
        attendance_status="approved",
        daily_log_status="approved",
        hours=4,
        day_offset=1,
    ):
        """Create an Attendance record and its linked DailyLog."""

        placement = placement or self.placement
        work_date = self.today - timedelta(days=day_offset)

        clock_in = timezone.now() - timedelta(hours=10)
        clock_out = clock_in + timedelta(hours=hours)

        attendance = Attendance.objects.create(
            placement=placement,
            work_date=work_date,
            clock_in=clock_in,
            clock_out=clock_out,
            break_deduction_minutes=0,
            status=attendance_status,
        )

        daily_log = DailyLog.objects.create(
            attendance=attendance,
            placement=placement,
            work_date=work_date,
            task_description="Chart data test work activity.",
            status=daily_log_status,
        )

        return attendance, daily_log

    def login(self, user):
        """Authenticate one test account."""

        self.client.force_login(user)

    def get_result(self):
        """Request chart data and return decoded response."""

        response = self.client.get(self.url)

        self.assertEqual(
            response.status_code,
            200,
            response.content,
        )

        self.assertTrue(
            response.json()["success"]
        )

        return response, response.json()["result"]

    def chart_by_id(self, result, chart_id):
        """Find one chart by its stable identifier."""

        return next(
            chart
            for chart in result["charts"]
            if chart["id"] == chart_id
        )

    # ========================================================
    # AUTHENTICATION AND METHOD RESTRICTIONS
    # ========================================================

    def test_chart_endpoint_requires_authentication(self):
        """Anonymous requests must not receive chart data."""

        response = self.client.get(self.url)

        self.assertEqual(
            response.status_code,
            401,
        )

    def test_chart_endpoint_rejects_post(self):
        """Chart data retrieval is read-only."""

        self.login(self.student)

        response = self.client.post(self.url)

        self.assertEqual(
            response.status_code,
            405,
        )

    def test_chart_response_is_private_and_not_cacheable(self):
        """Role-scoped chart responses must not be publicly cached."""

        self.login(self.student)

        response, _result = self.get_result()

        self.assertEqual(
            response["Cache-Control"],
            "private, no-store",
        )

    # ========================================================
    # STUDENT CHARTS
    # ========================================================

    def test_student_receives_only_student_chart_ids(self):
        """Student role receives its own approved dashboard chart set."""

        self.login(self.student)

        _response, result = self.get_result()

        self.assertEqual(
            result["role"],
            "student",
        )

        chart_ids = {
            item["id"]
            for item in result["charts"]
        }

        self.assertEqual(
            chart_ids,
            {
                "rendered_hours_by_approval_status",
                "attendance_status",
                "weekly_report_status",
                "milestone_status",
                "milestone_submission_status",
                "approved_and_remaining_hours_by_placement",
            },
        )

    def test_student_hour_chart_uses_authoritative_progress_service(self):
        """Approved and pending values reflect Phase 4 approval semantics."""

        self.create_attendance_pair(
            attendance_status="approved",
            daily_log_status="approved",
            hours=4,
            day_offset=1,
        )

        self.create_attendance_pair(
            attendance_status="pending",
            daily_log_status="pending",
            hours=2,
            day_offset=2,
        )

        self.login(self.student)

        _response, result = self.get_result()

        chart = self.chart_by_id(
            result,
            "rendered_hours_by_approval_status",
        )

        self.assertEqual(
            chart["data"]["datasets"][0]["data"],
            [4.0, 2.0, 0.0],
        )

    def test_student_charts_exclude_other_students_placements(self):
        """Another Student's attendance is excluded from chart totals."""

        self.create_attendance_pair(
            placement=self.placement,
            hours=4,
        )

        self.create_attendance_pair(
            placement=self.other_placement,
            hours=9,
            day_offset=2,
        )

        self.login(self.student)

        _response, result = self.get_result()

        chart = self.chart_by_id(
            result,
            "rendered_hours_by_approval_status",
        )

        self.assertEqual(
            chart["data"]["datasets"][0]["data"],
            [4.0, 0.0, 0.0],
        )

    def test_student_submission_chart_counts_only_own_attempts(self):
        """Milestone submission chart is restricted to the authenticated Student."""

        milestone = Milestone.objects.create(
            placement=self.placement,
            created_by=self.adviser,
            title="Student chart milestone",
            description="Test milestone.",
            due_date=self.today + timedelta(days=5),
            status="open",
        )

        MilestoneSubmission.objects.create(
            milestone=milestone,
            submitted_by=self.student,
            attempt_number=1,
            status="pending",
            submission_notes="Own attempt.",
        )

        other_milestone = Milestone.objects.create(
            placement=self.other_placement,
            created_by=self.other_adviser,
            title="Other student milestone",
            description="Other test milestone.",
            due_date=self.today + timedelta(days=5),
            status="open",
        )

        MilestoneSubmission.objects.create(
            milestone=other_milestone,
            submitted_by=self.other_student,
            attempt_number=1,
            status="approved",
            submission_notes="Other attempt.",
        )

        self.login(self.student)

        _response, result = self.get_result()

        chart = self.chart_by_id(
            result,
            "milestone_submission_status",
        )

        self.assertEqual(
            chart["data"]["datasets"][0]["data"],
            [1, 0, 0, 0],
        )

    # ========================================================
    # INDUSTRY MENTOR CHARTS
    # ========================================================

    def test_mentor_receives_only_mentor_chart_ids(self):
        """Mentor role receives assigned-placement chart datasets."""

        self.login(self.mentor)

        _response, result = self.get_result()

        self.assertEqual(
            result["role"],
            "industry_mentor",
        )

        chart_ids = {
            item["id"]
            for item in result["charts"]
        }

        self.assertIn(
            "placement_risk_distribution",
            chart_ids,
        )

        self.assertIn(
            "daily_log_status",
            chart_ids,
        )

        self.assertIn(
            "workplace_evaluation_status",
            chart_ids,
        )

    def test_mentor_risk_chart_uses_phase_7_2_service(self):
        """Mentor risk chart reports unconfigured thresholds explicitly."""

        self.login(self.mentor)

        _response, result = self.get_result()

        chart = self.chart_by_id(
            result,
            "placement_risk_distribution",
        )

        labels = chart["data"]["labels"]
        values = chart["data"]["datasets"][0]["data"]

        not_configured_index = labels.index(
            "Thresholds Not Configured"
        )

        self.assertEqual(
            values[not_configured_index],
            1,
        )

    def test_mentor_chart_excludes_other_mentors_placements(self):
        """Mentor progress chart cannot include a different Mentor's Student."""

        self.create_attendance_pair(
            placement=self.placement,
            hours=4,
        )

        self.create_attendance_pair(
            placement=self.other_placement,
            hours=9,
            day_offset=2,
        )

        self.login(self.mentor)

        _response, result = self.get_result()

        chart = self.chart_by_id(
            result,
            "approved_and_remaining_hours_by_placement",
        )

        self.assertEqual(
            len(chart["data"]["labels"]),
            1,
        )

        self.assertEqual(
            chart["data"]["datasets"][0]["data"],
            [4.0],
        )

    def test_mentor_evaluation_chart_counts_only_own_workplace_evaluations(self):
        """Mentor chart excludes academic and other Mentor evaluations."""

        Evaluation.objects.create(
            placement=self.placement,
            evaluator=self.mentor,
            evaluation_type="workplace",
            status="draft",
        )

        Evaluation.objects.create(
            placement=self.other_placement,
            evaluator=self.other_mentor,
            evaluation_type="workplace",
            status="submitted",
        )

        Evaluation.objects.create(
            placement=self.placement,
            evaluator=self.adviser,
            evaluation_type="academic",
            status="finalized",
            final_grade=Decimal("90.00"),
        )

        self.login(self.mentor)

        _response, result = self.get_result()

        chart = self.chart_by_id(
            result,
            "workplace_evaluation_status",
        )

        self.assertEqual(
            chart["data"]["datasets"][0]["data"],
            [1, 0, 0],
        )

    # ========================================================
    # FACULTY ADVISER CHARTS
    # ========================================================

    def test_adviser_receives_adviser_chart_ids(self):
        """Adviser receives release-readiness and academic monitoring charts."""

        self.login(self.adviser)

        _response, result = self.get_result()

        self.assertEqual(
            result["role"],
            "faculty_adviser",
        )

        chart_ids = {
            item["id"]
            for item in result["charts"]
        }

        self.assertIn(
            "weekly_report_status",
            chart_ids,
        )

        self.assertIn(
            "milestone_status",
            chart_ids,
        )

        self.assertIn(
            "academic_grade_release_readiness",
            chart_ids,
        )

    def test_adviser_chart_excludes_other_advisers_placements(self):
        """Another Adviser's operational records must not enter charts."""

        WeeklyReport.objects.create(
            placement=self.placement,
            week_start=self.today - timedelta(days=14),
            week_end=self.today - timedelta(days=8),
            pdf_file="private_reports/adviser-own.pdf",
            file_size_bytes=100,
            status="pending",
        )

        WeeklyReport.objects.create(
            placement=self.other_placement,
            week_start=self.today - timedelta(days=21),
            week_end=self.today - timedelta(days=15),
            pdf_file="private_reports/other-adviser.pdf",
            file_size_bytes=100,
            status="approved",
        )

        self.login(self.adviser)

        _response, result = self.get_result()

        chart = self.chart_by_id(
            result,
            "weekly_report_status",
        )

        self.assertEqual(
            chart["data"]["datasets"][0]["data"],
            [1, 0, 0, 0],
        )

    def test_adviser_release_readiness_chart_uses_phase_6_5_evidence_service(self):
        """An incomplete placement is charted as blocked, not ready."""

        self.login(self.adviser)

        _response, result = self.get_result()

        chart = self.chart_by_id(
            result,
            "academic_grade_release_readiness",
        )

        self.assertEqual(
            chart["data"]["datasets"][0]["data"],
            [0, 0, 1],
        )

    # ========================================================
    # SYSTEM ADMINISTRATOR CHARTS
    # ========================================================

    def test_admin_receives_platform_chart_ids(self):
        """System Administrator receives platform aggregate charts."""

        self.login(self.admin)

        _response, result = self.get_result()

        self.assertEqual(
            result["role"],
            "system_admin",
        )

        chart_ids = {
            item["id"]
            for item in result["charts"]
        }

        self.assertEqual(
            chart_ids,
            {
                "accounts_by_ojt_role",
                "account_activity",
                "organization_activity",
                "placement_status",
                "audit_events_last_seven_days",
            },
        )

    def test_admin_chart_data_does_not_include_operational_student_charts(self):
        """Admin chart response contains no attendance, grading, or evaluation datasets."""

        self.login(self.admin)

        _response, result = self.get_result()

        chart_ids = {
            item["id"]
            for item in result["charts"]
        }

        self.assertNotIn("attendance_status", chart_ids)
        self.assertNotIn("daily_log_status", chart_ids)
        self.assertNotIn("milestone_submission_status", chart_ids)
        self.assertNotIn("placement_risk_distribution", chart_ids)

    def test_admin_audit_chart_has_seven_calendar_day_labels(self):
        """Audit trend includes all seven days, including zero-event days."""

        self.login(self.admin)

        _response, result = self.get_result()

        chart = self.chart_by_id(
            result,
            "audit_events_last_seven_days",
        )

        self.assertEqual(
            len(chart["data"]["labels"]),
            7,
        )

        self.assertEqual(
            len(chart["data"]["datasets"][0]["data"]),
            7,
        )

    # ========================================================
    # SHARED CHART DATA CONTRACT
    # ========================================================

    def test_all_chart_datasets_match_their_label_count(self):
        """Every dataset must have exactly one value per chart label."""

        for user in (
            self.student,
            self.mentor,
            self.adviser,
            self.admin,
        ):
            self.client.force_login(user)

            _response, result = self.get_result()

            self.assertEqual(
                result["chart_format"],
                "chartjs_data_v1",
            )

            for chart in result["charts"]:
                labels = chart["data"]["labels"]

                for dataset in chart["data"]["datasets"]:
                    self.assertEqual(
                        len(dataset["data"]),
                        len(labels),
                        chart["id"],
                    )

                    self.assertTrue(
                        all(
                            isinstance(value, (int, float))
                            and not isinstance(value, bool)
                            for value in dataset["data"]
                        ),
                        chart["id"],
                    )

    def test_chart_payload_contains_no_frontend_styling(self):
        """The backend supplies data only; colors and styling remain frontend-owned."""

        self.login(self.student)

        _response, result = self.get_result()

        forbidden_keys = {
            "backgroundColor",
            "borderColor",
            "font",
            "animation",
            "plugins",
            "scales",
        }

        for chart in result["charts"]:
            self.assertTrue(
                forbidden_keys.isdisjoint(chart.keys())
            )

            for dataset in chart["data"]["datasets"]:
                self.assertTrue(
                    forbidden_keys.isdisjoint(dataset.keys())
                )

    def test_empty_student_chart_datasets_are_valid(self):
        """Zero-record datasets remain structurally valid and numeric."""

        self.login(self.student)

        _response, result = self.get_result()

        for chart in result["charts"]:
            self.assertIn(
                "labels",
                chart["data"],
            )

            self.assertIn(
                "datasets",
                chart["data"],
            )

            self.assertIsInstance(
                chart["is_empty"],
                bool,
            )

    def test_client_cannot_override_user_or_role_with_query_parameters(self):
        """Role and chart scope are derived from request.user, not query values."""

        self.login(self.student)

        response = self.client.get(
            self.url,
            {
                "user_id": self.admin.pk,
                "role": "system_admin",
            },
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        self.assertEqual(
            response.json()["result"]["role"],
            "student",
        )
