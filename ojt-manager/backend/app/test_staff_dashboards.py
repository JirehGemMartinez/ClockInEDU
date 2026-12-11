
"""
OJT MANAGER — PHASE 7.5
FACULTY ADVISER AND SYSTEM ADMINISTRATOR DASHBOARD TESTS

GLOSSARY

Scoping:
    Restricting dashboard records to placements controlled
    by the authenticated staff member.

Latest Attempt:
    Newest milestone submission attempt for a student and milestone.

Redaction:
    Omitting sensitive configuration values and raw audit details
    from the high-level System Administrator dashboard response.

TEST COVERAGE

Faculty Adviser:
    Authentication and authorization.
    Placement ownership.
    Weekly report review queue.
    Milestone grading queue.
    Submission history.
    Mentor evaluation visibility.
    Academic evidence readiness.
    Private document protection.

System Administrator:
    Authentication and authorization.
    Account and role statistics.
    Organization and placement summaries.
    System setting redaction.
    Audit log redaction.
    Separation of operational duties.
"""

from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from app.models import (
    AuditLog,
    Evaluation,
    InternshipPlacement,
    Milestone,
    MilestoneSubmission,
    Organization,
    SystemSetting,
    UserProfile,
    WeeklyReport,
)


User = get_user_model()


class StaffDashboardAPITests(TestCase):
    """
    HTTP-level tests for the Phase 7.5 Adviser and Admin dashboards.
    """

    PASSWORD = "StaffDashboard_TestPassword_2026!"

    @classmethod
    def setUpTestData(cls):
        """
        PURPOSE:
            Create shared test accounts and assigned placements.

        RETURNS:
            None.

        TEST DESIGN:
            Two separate Advisers and Mentors are created.
            This allows placement ownership isolation to be tested.
        """

        cls.today = timezone.localdate()

        cls.adviser = cls.create_user(
            "staff_adviser",
            "faculty_adviser",
        )

        cls.other_adviser = cls.create_user(
            "other_staff_adviser",
            "faculty_adviser",
        )

        cls.mentor = cls.create_user(
            "staff_mentor",
            "industry_mentor",
        )

        cls.other_mentor = cls.create_user(
            "other_staff_mentor",
            "industry_mentor",
        )

        cls.student = cls.create_user(
            "staff_student",
            "student",
        )

        cls.other_student = cls.create_user(
            "other_staff_student",
            "student",
        )

        cls.admin = cls.create_user(
            "staff_admin",
            "system_admin",
        )

        cls.organization = Organization.objects.create(
            name="Phase 7.5 Dashboard Organization",
            is_active=True,
        )

        cls.other_organization = Organization.objects.create(
            name="Other Phase 7.5 Organization",
            is_active=False,
        )

        cls.placement = cls.create_placement(
            student=cls.student,
            mentor=cls.mentor,
            adviser=cls.adviser,
            organization=cls.organization,
        )

        cls.other_placement = cls.create_placement(
            student=cls.other_student,
            mentor=cls.other_mentor,
            adviser=cls.other_adviser,
            organization=cls.other_organization,
        )

    @classmethod
    def create_user(cls, username, role):
        """
        PURPOSE:
            Create a Django user and OJT UserProfile.

        PARAMETERS:
            username:
                Unique username.

            role:
                Registered OJT role identifier.

        RETURNS:
            Django User instance.
        """

        user = User.objects.create_user(
            username=username,
            password=cls.PASSWORD,
            first_name=username.replace("_", " ").title(),
        )

        UserProfile.objects.create(
            user=user,
            role=role,
        )

        return user

    @classmethod
    def create_placement(
        cls,
        *,
        student,
        mentor,
        adviser,
        organization,
    ):
        """
        PURPOSE:
            Create an internship placement with explicit role assignments.

        RETURNS:
            InternshipPlacement instance.
        """

        return InternshipPlacement.objects.create(
            student=student,
            organization=organization,
            industry_mentor=mentor,
            faculty_adviser=adviser,
            required_hours=Decimal("100.00"),
            start_date=cls.today - timedelta(days=30),
            end_date=cls.today + timedelta(days=30),
            status="active",
        )

    def setUp(self):
        """
        PURPOSE:
            Prepare the dashboard URL names for each test.
        """

        self.adviser_url = reverse(
            "api_faculty_adviser_dashboard"
        )

        self.admin_url = reverse(
            "api_system_admin_dashboard"
        )

    # ========================================================
    # TEST FIXTURE HELPERS
    # ========================================================

    def create_weekly_report(
        self,
        *,
        placement=None,
        status="pending",
        week_offset=1,
    ):
        """
        PURPOSE:
            Create weekly report metadata for testing.

        IMPORTANT:
            No physical private file is written.
        """

        week_start = (
            self.today
            - timedelta(days=7 * week_offset)
        )

        return WeeklyReport.objects.create(
            placement=placement or self.placement,
            week_start=week_start,
            week_end=week_start + timedelta(days=6),
            pdf_file="private_reports/phase75-placeholder.pdf",
            file_size_bytes=2048,
            status=status,
            reviewer_remarks="Recorded review feedback.",
        )

    def create_milestone(
        self,
        *,
        placement=None,
        title="Submit internship output",
    ):
        """
        PURPOSE:
            Create an Adviser-owned academic milestone.
        """

        return Milestone.objects.create(
            placement=placement or self.placement,
            created_by=self.adviser,
            title=title,
            description="Complete and submit the required output.",
            due_date=self.today + timedelta(days=7),
            status="open",
        )

    def create_submission(
        self,
        milestone,
        *,
        attempt_number=1,
        status="pending",
        previous_submission=None,
        feedback="",
        document="",
    ):
        """
        PURPOSE:
            Create one preserved Student submission attempt.
        """

        return MilestoneSubmission.objects.create(
            milestone=milestone,
            submitted_by=self.student,
            previous_submission=previous_submission,
            document=document,
            original_filename=(
                "student-evidence.pdf" if document else ""
            ),
            file_size_bytes=1024 if document else 0,
            submission_notes="Student submission notes.",
            attempt_number=attempt_number,
            status=status,
            feedback=feedback,
        )

    def create_workplace_evaluation(
        self,
        *,
        placement=None,
        mentor=None,
        status="submitted",
        grade=Decimal("85.00"),
    ):
        """
        PURPOSE:
            Create a workplace evaluation owned by a Mentor.
        """

        placement = placement or self.placement
        mentor = mentor or placement.industry_mentor

        return Evaluation.objects.create(
            placement=placement,
            evaluator=mentor,
            evaluation_type="workplace",
            status=status,
            final_grade=grade,
            comments="Workplace evaluation feedback.",
            period_start=self.today - timedelta(days=14),
            period_end=self.today,
        )

    # ========================================================
    # AUTHENTICATION
    # ========================================================

    def test_both_staff_dashboard_endpoints_require_authentication(self):
        """
        PURPOSE:
            Verify that anonymous users cannot access either staff dashboard.
        """

        self.assertEqual(
            self.client.get(self.adviser_url).status_code,
            401,
        )

        self.assertEqual(
            self.client.get(self.admin_url).status_code,
            401,
        )

    # ========================================================
    # FACULTY ADVISER DASHBOARD
    # ========================================================

    def test_adviser_can_access_own_dashboard(self):
        """An authorized Faculty Adviser receives HTTP 200."""

        self.client.force_login(self.adviser)

        response = self.client.get(self.adviser_url)

        self.assertEqual(
            response.status_code,
            200,
            response.content,
        )

        self.assertTrue(response.json()["success"])

    def test_adviser_dashboard_is_private_and_non_cacheable(self):
        """Adviser dashboard data must not be publicly cached."""

        self.client.force_login(self.adviser)

        response = self.client.get(self.adviser_url)

        self.assertEqual(response.status_code, 200)

        self.assertEqual(
            response["Cache-Control"],
            "private, no-store",
        )

    def test_student_cannot_access_adviser_dashboard(self):
        """Student role cannot read Adviser monitoring information."""

        self.client.force_login(self.student)

        response = self.client.get(self.adviser_url)

        self.assertEqual(response.status_code, 403)

    def test_mentor_cannot_access_adviser_dashboard(self):
        """Mentor role cannot read Adviser academic information."""

        self.client.force_login(self.mentor)

        response = self.client.get(self.adviser_url)

        self.assertEqual(response.status_code, 403)

    def test_system_admin_cannot_access_adviser_dashboard(self):
        """System Administrator does not inherit Adviser authority."""

        self.client.force_login(self.admin)

        response = self.client.get(self.adviser_url)

        self.assertEqual(response.status_code, 403)

    def test_adviser_only_sees_placements_assigned_to_them(self):
        """An Adviser cannot receive another Adviser's placement."""

        self.client.force_login(self.adviser)

        result = self.client.get(
            self.adviser_url
        ).json()["result"]

        placement_ids = {
            item["placement"]["id"]
            for item in result["placements"]
        }

        self.assertEqual(
            placement_ids,
            {self.placement.pk},
        )

        self.assertNotIn(
            self.other_placement.pk,
            placement_ids,
        )

    # ========================================================
    # WEEKLY REPORTS
    # ========================================================

    def test_weekly_report_pending_review_queue_is_scoped(self):
        """The Adviser receives only their assigned Students' reports."""

        report = self.create_weekly_report(
            status="pending",
        )

        self.create_weekly_report(
            placement=self.other_placement,
            status="pending",
            week_offset=2,
        )

        self.client.force_login(self.adviser)

        result = self.client.get(
            self.adviser_url
        ).json()["result"]

        queue = result["review_queues"]["weekly_reports"]

        self.assertEqual(queue["total"], 1)

        self.assertEqual(
            queue["items"][0]["id"],
            report.pk,
        )

        self.assertIn(
            "/review/",
            queue["items"][0]["review_endpoint"],
        )

    def test_weekly_report_storage_path_is_not_exposed(self):
        """Private weekly-report paths must never appear in dashboard JSON."""

        self.create_weekly_report()

        self.client.force_login(self.adviser)

        body = self.client.get(
            self.adviser_url
        ).content.decode()

        self.assertNotIn(
            "private_reports/phase75-placeholder.pdf",
            body,
        )

    # ========================================================
    # MILESTONE SUBMISSIONS
    # ========================================================

    def test_milestone_queue_contains_only_latest_pending_attempt(self):
        """Only the latest pending attempt enters the grading queue."""

        milestone = self.create_milestone()

        first = self.create_submission(
            milestone,
            attempt_number=1,
            status="revision_requested",
            feedback="Please revise the work.",
        )

        latest = self.create_submission(
            milestone,
            attempt_number=2,
            status="pending",
            previous_submission=first,
            document=(
                "private_milestone_uploads/student-evidence.pdf"
            ),
        )

        self.client.force_login(self.adviser)

        result = self.client.get(
            self.adviser_url
        ).json()["result"]

        queue = result["review_queues"]["milestone_submissions"]

        self.assertEqual(queue["total"], 1)

        self.assertEqual(
            queue["items"][0]["id"],
            latest.pk,
        )

        self.assertEqual(
            queue["items"][0]["attempt_number"],
            2,
        )

    def test_milestone_history_preserves_previous_attempts(self):
        """Previous attempts remain available in the Adviser dashboard."""

        milestone = self.create_milestone()

        first = self.create_submission(
            milestone,
            attempt_number=1,
            status="revision_requested",
        )

        self.create_submission(
            milestone,
            attempt_number=2,
            status="pending",
            previous_submission=first,
        )

        self.client.force_login(self.adviser)

        result = self.client.get(
            self.adviser_url
        ).json()["result"]

        milestone_data = (
            result["placements"][0]["milestones"][0]
        )

        self.assertEqual(
            milestone_data["submission_attempt_count"],
            2,
        )

        self.assertEqual(
            len(milestone_data["submission_history"]),
            2,
        )

    def test_milestone_private_document_path_is_not_exposed(self):
        """Private milestone document paths are not included in JSON."""

        milestone = self.create_milestone()

        self.create_submission(
            milestone,
            document="private_milestone_uploads/secret-evidence.pdf",
        )

        self.client.force_login(self.adviser)

        body = self.client.get(
            self.adviser_url
        ).content.decode()

        self.assertNotIn(
            "private_milestone_uploads/secret-evidence.pdf",
            body,
        )

    # ========================================================
    # WORKPLACE EVALUATIONS
    # ========================================================

    def test_only_submitted_assigned_mentor_workplace_evaluations_are_visible(self):
        """
        Mentor drafts and evaluations belonging to other placements
        must remain hidden.
        """

        submitted = self.create_workplace_evaluation(
            status="submitted",
        )

        draft = self.create_workplace_evaluation(
            status="draft",
        )

        draft.comments = (
            "MENTOR_PRIVATE_DRAFT_COMMENT_MUST_NOT_LEAK"
        )

        draft.save(
            update_fields=["comments", "updated_at"]
        )

        self.create_workplace_evaluation(
            placement=self.other_placement,
            mentor=self.other_mentor,
            status="submitted",
        )

        self.client.force_login(self.adviser)

        result = self.client.get(
            self.adviser_url
        ).json()["result"]

        evaluations = (
            result["placements"][0]["submitted_workplace_evaluations"]
        )

        self.assertEqual(len(evaluations), 1)

        self.assertEqual(
            evaluations[0]["id"],
            submitted.pk,
        )

        self.assertEqual(
            evaluations[0]["evaluation_type"],
            "workplace",
        )

        body = self.client.get(
            self.adviser_url
        ).content.decode()

        self.assertNotIn(
            "MENTOR_PRIVATE_DRAFT_COMMENT_MUST_NOT_LEAK",
            body,
        )

    # ========================================================
    # ACADEMIC EVALUATION
    # ========================================================

    def test_adviser_dashboard_includes_academic_release_blockers(self):
        """The existing Phase 6.5 evidence service supplies release blockers."""

        self.client.force_login(self.adviser)

        result = self.client.get(
            self.adviser_url
        ).json()["result"]

        evidence = (
            result["placements"][0]["academic_evidence"]
        )

        self.assertFalse(
            evidence["ready_for_release"]
        )

        self.assertTrue(
            evidence["release_blockers"]
        )

    def test_dashboard_includes_adviser_owned_academic_draft(self):
        """The assigned Adviser can see their academic evaluation draft."""

        draft = Evaluation.objects.create(
            placement=self.placement,
            evaluator=self.adviser,
            evaluation_type="academic",
            status="draft",
            comments="Draft academic feedback.",
        )

        self.client.force_login(self.adviser)

        result = self.client.get(
            self.adviser_url
        ).json()["result"]

        academic = (
            result["placements"][0]["academic_evaluation"]
        )

        self.assertEqual(
            academic["id"],
            draft.pk,
        )

        self.assertEqual(
            academic["status"],
            "draft",
        )

    def test_adviser_dashboard_rejects_non_get_requests(self):
        """The Adviser dashboard is read-only."""

        self.client.force_login(self.adviser)

        response = self.client.post(
            self.adviser_url
        )

        self.assertEqual(
            response.status_code,
            405,
        )

    # ========================================================
    # SYSTEM ADMINISTRATOR DASHBOARD
    # ========================================================

    def test_system_admin_can_access_platform_dashboard(self):
        """A properly permissioned System Administrator receives HTTP 200."""

        self.client.force_login(self.admin)

        response = self.client.get(self.admin_url)

        self.assertEqual(
            response.status_code,
            200,
            response.content,
        )

        self.assertTrue(response.json()["success"])

    def test_adviser_cannot_access_system_admin_dashboard(self):
        """Faculty Adviser authority does not grant platform administration."""

        self.client.force_login(self.adviser)

        response = self.client.get(self.admin_url)

        self.assertEqual(response.status_code, 403)

    def test_admin_account_summary_groups_ojt_roles(self):
        """The Admin dashboard returns aggregate account counts."""

        self.client.force_login(self.admin)

        result = self.client.get(
            self.admin_url
        ).json()["result"]

        accounts = result["summary"]["accounts"]

        self.assertGreaterEqual(
            accounts["total"],
            7,
        )

        self.assertGreaterEqual(
            accounts["role_counts"]["faculty_adviser"],
            2,
        )

        self.assertGreaterEqual(
            accounts["role_counts"]["system_admin"],
            1,
        )

    def test_admin_organization_and_placement_summaries_are_aggregated(self):
        """Admin receives organization and placement statistics."""

        self.client.force_login(self.admin)

        result = self.client.get(
            self.admin_url
        ).json()["result"]

        organizations = result["summary"]["organizations"]
        placements = result["summary"]["placements"]

        self.assertGreaterEqual(
            organizations["total"],
            2,
        )

        self.assertGreaterEqual(
            placements["total"],
            2,
        )

        self.assertIn(
            "active",
            placements["status_counts"],
        )

    def test_admin_dashboard_redacts_system_setting_values(self):
        """Sensitive arbitrary JSON setting values must not be returned."""

        SystemSetting.objects.create(
            key="private_test_setting",

            value={
                "api_secret": "DO_NOT_RETURN_THIS_SECRET",
            },

            description="Test-only secret-bearing setting.",

            updated_by=self.admin,
        )

        self.client.force_login(self.admin)

        body = self.client.get(
            self.admin_url
        ).content.decode()

        self.assertNotIn(
            "DO_NOT_RETURN_THIS_SECRET",
            body,
        )

        self.assertIn(
            "private_test_setting",
            body,
        )

    def test_admin_dashboard_redacts_raw_audit_details(self):
        """Raw AuditLog.details must not appear in the dashboard response."""

        AuditLog.objects.create(
            actor=self.admin,
            action="test.admin_event",
            entity="SystemSetting",
            object_id="private_test_setting",
            details={
                "secret": "DO_NOT_RETURN_AUDIT_SECRET",
            },
        )

        self.client.force_login(self.admin)

        body = self.client.get(
            self.admin_url
        ).content.decode()

        self.assertNotIn(
            "DO_NOT_RETURN_AUDIT_SECRET",
            body,
        )

        self.assertIn(
            "test.admin_event",
            body,
        )

    def test_admin_dashboard_does_not_include_evaluation_controls(self):
        """Admin receives no Mentor or Adviser evaluation controls."""

        self.client.force_login(self.admin)

        result = self.client.get(
            self.admin_url
        ).json()["result"]

        self.assertNotIn(
            "workplace_evaluations",
            result["summary"],
        )

        self.assertNotIn(
            "academic_evaluations",
            result["summary"],
        )

        self.assertTrue(
            result["management"]["operational_workflows_managed_elsewhere"]
        )

    def test_admin_dashboard_is_private_and_non_cacheable(self):
        """Platform overview data must not be publicly cached."""

        self.client.force_login(self.admin)

        response = self.client.get(self.admin_url)

        self.assertEqual(
            response.status_code,
            200,
        )

        self.assertEqual(
            response["Cache-Control"],
            "private, no-store",
        )

    def test_admin_dashboard_rejects_non_get_requests(self):
        """The System Administrator dashboard is read-only."""

        self.client.force_login(self.admin)

        response = self.client.post(
            self.admin_url
        )

        self.assertEqual(
            response.status_code,
            405,
        )
