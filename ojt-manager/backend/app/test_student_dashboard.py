
"""
OJT MANAGER — PHASE 7.3
STUDENT DASHBOARD API TESTS

TEST COVERAGE

1. Authentication.
2. Student role authorization.
3. Placement ownership.
4. Approved and pending progress.
5. Attendance summaries.
6. Daily-log summaries.
7. Weekly report summaries.
8. Milestone history.
9. Latest submission attempt.
10. Released academic results.
11. Unreleased grade protection.
12. Private document path protection.
13. Empty dashboard behavior.
14. HTTP method restrictions.

All records are generated inside Django's test database.
"""

from datetime import datetime, time, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import (
    Attendance,
    AuditLog,
    DailyLog,
    Evaluation,
    EvaluationCriterion,
    EvaluationScore,
    InternshipPlacement,
    Milestone,
    MilestoneSubmission,
    Organization,
    UserProfile,
    WeeklyReport,
)


User = get_user_model()


class StudentDashboardAPITests(TestCase):
    """
    HTTP-level tests for the Phase 7.3 Student dashboard endpoint.
    """

    PASSWORD = "StudentDashboard_TestPassword_2026!"

    def setUp(self):
        """
        Create separate accounts and internship placements.

        The additional Student is used to verify that dashboard
        responses never expose another Student's records.
        """

        self.student = self.create_user(
            "dashboard_student",
            "student",
        )

        self.other_student = self.create_user(
            "dashboard_other_student",
            "student",
        )

        self.mentor = self.create_user(
            "dashboard_mentor",
            "industry_mentor",
        )

        self.adviser = self.create_user(
            "dashboard_adviser",
            "faculty_adviser",
        )

        self.admin = self.create_user(
            "dashboard_admin",
            "system_admin",
        )

        self.organization = Organization.objects.create(
            name="Student Dashboard Test Organization",
        )

        self.today = timezone.localdate()

        self.placement = self.create_placement(
            student=self.student,
            mentor=self.mentor,
            adviser=self.adviser,
        )

        self.other_placement = self.create_placement(
            student=self.other_student,
            mentor=self.mentor,
            adviser=self.adviser,
        )

        self.dashboard_url = reverse(
            "api_student_dashboard"
        )

    # ========================================================
    # FIXTURE HELPERS
    # ========================================================

    def create_user(self, username, role):
        """
        Create a test user with the specified OJT role.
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
        adviser,
        required_hours="100.00",
        status="active",
    ):
        """
        Create a placement for one Student.

        The internship schedule covers approximately 60 days.
        """

        return InternshipPlacement.objects.create(
            student=student,
            organization=self.organization,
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
        hours,
        attendance_status,
        daily_log_status,
        day_offset,
    ):
        """
        Create one Attendance and its linked DailyLog.

        Both records are required to test the official
        progress calculation rules.
        """

        work_date = self.today - timedelta(days=day_offset)

        clock_in = timezone.make_aware(
            datetime.combine(
                work_date,
                time(8, 0),
            )
        )

        clock_out = clock_in + timedelta(
            hours=hours
        )

        attendance = Attendance.objects.create(
            placement=self.placement,
            work_date=work_date,
            clock_in=clock_in,
            clock_out=clock_out,
            break_deduction_minutes=0,
            status=attendance_status,
        )

        daily_log = DailyLog.objects.create(
            attendance=attendance,
            placement=self.placement,
            work_date=work_date,
            task_description=(
                "Completed assigned internship activities."
            ),
            status=daily_log_status,
        )

        return attendance, daily_log

    def create_weekly_report(
        self,
        *,
        status="pending",
        placement=None,
        week_offset=0,
    ):
        """
        Create a WeeklyReport metadata record.

        The file field is assigned a stored-name string for testing.
        No actual file is written or downloaded.
        """

        week_start = (
            self.today
            - timedelta(days=7 * (week_offset + 1))
        )

        week_end = week_start + timedelta(days=6)

        return WeeklyReport.objects.create(
            placement=placement or self.placement,
            week_start=week_start,
            week_end=week_end,
            pdf_file=(
                "private_reports/test-placeholder.pdf"
            ),
            file_size_bytes=1024,
            status=status,
            reviewer_remarks="Test review remarks.",
        )

    def create_milestone(self, title="Complete OJT Orientation"):
        """
        Create a milestone assigned to the Student's placement.
        """

        return Milestone.objects.create(
            placement=self.placement,
            created_by=self.adviser,
            title=title,
            description="Submit the required output.",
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
        Create a milestone submission attempt.

        The attempt number is unique for a milestone and Student.
        """

        return MilestoneSubmission.objects.create(
            milestone=milestone,
            submitted_by=self.student,
            previous_submission=previous_submission,
            document=document,
            original_filename=(
                "student-output.pdf" if document else ""
            ),
            file_size_bytes=1024 if document else 0,
            submission_notes="Student submission notes.",
            attempt_number=attempt_number,
            status=status,
            feedback=feedback,
        )

    def create_academic_evaluation(
        self,
        *,
        placement=None,
        status="draft",
        grade=None,
        create_release_audit=False,
    ):
        """
        Create an academic evaluation test record.

        An audit event is separately created when the evaluation
        is intended to represent a released result.
        """

        evaluation = Evaluation.objects.create(
            placement=placement or self.placement,
            evaluator=self.adviser,
            evaluation_type="academic",
            final_grade=grade,
            comments="Academic evaluation feedback.",
            status=status,
        )

        if create_release_audit:

            AuditLog.objects.create(
                actor=self.adviser,
                action="academic_evaluation.grade_released",
                entity="Evaluation",
                object_id=str(evaluation.pk),
                details={
                    "test": True,
                },
            )

        return evaluation

    def get_dashboard(self):
        """Perform a GET request to the Student dashboard API."""

        return self.client.get(
            self.dashboard_url
        )

    # ========================================================
    # 1. AUTHENTICATION AND ROLE AUTHORIZATION
    # ========================================================

    def test_dashboard_requires_authentication(self):
        """Unauthenticated requests must be rejected."""

        response = self.get_dashboard()

        self.assertEqual(
            response.status_code,
            401,
        )

    def test_student_can_access_dashboard(self):
        """An authorized Student receives a successful response."""

        self.client.force_login(self.student)

        response = self.get_dashboard()

        self.assertEqual(
            response.status_code,
            200,
            response.content,
        )

        self.assertTrue(
            response.json()["success"]
        )

    def test_industry_mentor_cannot_access_student_dashboard(self):
        """Mentors must use their own role-specific API."""

        self.client.force_login(self.mentor)

        response = self.get_dashboard()

        self.assertEqual(
            response.status_code,
            403,
        )

    def test_faculty_adviser_cannot_access_student_dashboard(self):
        """Advisers must not access the Student dashboard endpoint."""

        self.client.force_login(self.adviser)

        response = self.get_dashboard()

        self.assertEqual(
            response.status_code,
            403,
        )

    def test_system_admin_cannot_access_student_dashboard(self):
        """System Administrator role does not imply Student access."""

        self.client.force_login(self.admin)

        response = self.get_dashboard()

        self.assertEqual(
            response.status_code,
            403,
        )

    def test_dashboard_rejects_non_get_requests(self):
        """Dashboard retrieval is read-only."""

        self.client.force_login(self.student)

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

    def test_dashboard_returns_only_students_own_placements(self):
        """Another Student's placement must never appear."""

        self.client.force_login(self.student)

        response = self.get_dashboard()

        self.assertEqual(
            response.status_code,
            200,
        )

        body = response.json()

        placements = body["result"]["placements"]

        returned_ids = {
            item["placement"]["id"]
            for item in placements
        }

        self.assertEqual(
            returned_ids,
            {self.placement.pk},
        )

        self.assertNotIn(
            self.other_placement.pk,
            returned_ids,
        )

    def test_dashboard_does_not_accept_client_supplied_student_id(self):
        """The dashboard identity must come from request.user."""

        self.client.force_login(self.student)

        response = self.client.get(
            self.dashboard_url,
            {
                "student_id": self.other_student.pk,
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
    # 3. PROGRESS AND ATTENDANCE SUMMARIES
    # ========================================================

    def test_dashboard_reuses_approved_and_pending_hour_calculations(self):
        """
        Only approved attendance with an approved daily log
        contributes to approved hours.
        """

        self.create_attendance_pair(
            hours=4,
            attendance_status="approved",
            daily_log_status="approved",
            day_offset=1,
        )

        self.create_attendance_pair(
            hours=2,
            attendance_status="pending",
            daily_log_status="pending",
            day_offset=2,
        )

        self.client.force_login(self.student)

        response = self.get_dashboard()

        self.assertEqual(
            response.status_code,
            200,
        )

        result = response.json()["result"]

        placement = result["placements"][0]

        progress = placement["progress"]

        self.assertEqual(
            progress["approved_hours"],
            "4.00",
        )

        self.assertEqual(
            progress["pending_hours"],
            "2.00",
        )

        self.assertEqual(
            progress["remaining_hours"],
            "96.00",
        )

        self.assertEqual(
            progress["completion_percentage"],
            "4.00",
        )

        attendance = placement["attendance_summary"]

        self.assertEqual(
            attendance["total"],
            2,
        )

        self.assertEqual(
            attendance["approved"],
            1,
        )

        self.assertEqual(
            attendance["pending"],
            1,
        )

    def test_dashboard_includes_daily_log_status_summary(self):
        """Daily logs are summarized independently from attendance."""

        self.create_attendance_pair(
            hours=4,
            attendance_status="approved",
            daily_log_status="approved",
            day_offset=1,
        )

        self.create_attendance_pair(
            hours=2,
            attendance_status="pending",
            daily_log_status="pending",
            day_offset=2,
        )

        self.client.force_login(self.student)

        response = self.get_dashboard()

        daily_logs = (
            response.json()["result"]["placements"][0]
            ["daily_log_summary"]
        )

        self.assertEqual(
            daily_logs["total"],
            2,
        )

        self.assertEqual(
            daily_logs["approved"],
            1,
        )

        self.assertEqual(
            daily_logs["pending"],
            1,
        )

    def test_dashboard_returns_overall_weighted_completion(self):
        """
        Overall completion uses aggregate approved hours
        divided by aggregate required hours, not an average
        of individual placement percentages.
        """

        self.create_attendance_pair(
            hours=10,
            attendance_status="approved",
            daily_log_status="approved",
            day_offset=1,
        )

        second_placement = self.create_placement(
            student=self.student,
            mentor=self.mentor,
            adviser=self.adviser,
            required_hours="300.00",
        )

        self.client.force_login(self.student)

        result = self.get_dashboard().json()["result"]

        self.assertEqual(
            result["summary"]["hours"]["required"],
            "400.00",
        )

        self.assertEqual(
            result["summary"]["hours"]["approved"],
            "10.00",
        )

        self.assertEqual(
            result["summary"]["hours"]["completion_percentage"],
            "2.50",
        )

        self.assertEqual(
            result["summary"]["placement_count"],
            2,
        )

    # ========================================================
    # 4. WEEKLY REPORTS
    # ========================================================

    def test_dashboard_includes_weekly_report_summary(self):
        """Weekly reports are grouped and summarized by status."""

        self.create_weekly_report(
            status="pending",
            week_offset=0,
        )

        self.create_weekly_report(
            status="approved",
            week_offset=1,
        )

        self.create_weekly_report(
            status="revision_requested",
            week_offset=2,
        )

        self.client.force_login(self.student)

        response = self.get_dashboard()

        placement = response.json()["result"]["placements"][0]

        report_summary = placement["weekly_report_summary"]

        self.assertEqual(
            report_summary["total"],
            3,
        )

        self.assertEqual(
            report_summary["pending"],
            1,
        )

        self.assertEqual(
            report_summary["approved"],
            1,
        )

        self.assertEqual(
            report_summary["revision_requested"],
            1,
        )

        self.assertEqual(
            len(placement["recent_weekly_reports"]),
            3,
        )

    def test_dashboard_never_exposes_weekly_report_storage_path(self):
        """Private report paths must not appear in JSON responses."""

        self.create_weekly_report()

        self.client.force_login(self.student)

        body = self.get_dashboard().content.decode()

        self.assertNotIn(
            "private_reports/test-placeholder.pdf",
            body,
        )

    # ========================================================
    # 5. MILESTONES AND SUBMISSION HISTORY
    # ========================================================

    def test_dashboard_includes_milestone_information(self):
        """The dashboard returns milestones for the Student's placement."""

        self.create_milestone()

        self.client.force_login(self.student)

        response = self.get_dashboard()

        milestones = (
            response.json()["result"]["placements"][0]
            ["milestones"]
        )

        self.assertEqual(
            len(milestones),
            1,
        )

        self.assertEqual(
            milestones[0]["title"],
            "Complete OJT Orientation",
        )

    def test_dashboard_returns_latest_submission_attempt_and_feedback(self):
        """The highest attempt number must be identified as latest."""

        milestone = self.create_milestone()

        first_attempt = self.create_submission(
            milestone,
            attempt_number=1,
            status="revision_requested",
            feedback="Please revise the submitted document.",
        )

        self.create_submission(
            milestone,
            attempt_number=2,
            status="pending",
            previous_submission=first_attempt,
            feedback="",
            document=(
                "private_milestone_uploads/test-output.pdf"
            ),
        )

        self.client.force_login(self.student)

        response = self.get_dashboard()

        milestone_data = (
            response.json()["result"]["placements"][0]
            ["milestones"][0]
        )

        self.assertEqual(
            milestone_data["submission_attempt_count"],
            2,
        )

        latest = milestone_data["latest_submission"]

        self.assertEqual(
            latest["attempt_number"],
            2,
        )

        self.assertEqual(
            latest["status"],
            "pending",
        )

        self.assertEqual(
            len(milestone_data["submission_history"]),
            2,
        )

        self.assertEqual(
            milestone_data["submission_history"][1]["feedback"],
            "Please revise the submitted document.",
        )

    def test_dashboard_never_exposes_milestone_document_path(self):
        """Private milestone document storage locations remain hidden."""

        milestone = self.create_milestone()

        self.create_submission(
            milestone,
            document="private_milestone_uploads/secret.pdf",
        )

        self.client.force_login(self.student)

        body = self.get_dashboard().content.decode()

        self.assertNotIn(
            "private_milestone_uploads/secret.pdf",
            body,
        )

    # ========================================================
    # 6. ACADEMIC RESULT RELEASE PROTECTION
    # ========================================================

    def test_dashboard_shows_only_released_own_academic_evaluations(self):
        """
        Draft and unrecorded finalized evaluations must remain
        hidden from the Student.
        """

        self.create_academic_evaluation(
            status="draft",
        )

        self.create_academic_evaluation(
            status="finalized",
            grade=Decimal("70.00"),
            create_release_audit=False,
        )

        released = self.create_academic_evaluation(
            status="finalized",
            grade=Decimal("90.00"),
            create_release_audit=True,
        )

        self.client.force_login(self.student)

        response = self.get_dashboard()

        evaluations = (
            response.json()["result"]["placements"][0]
            ["released_academic_evaluations"]
        )

        self.assertEqual(
            len(evaluations),
            1,
        )

        self.assertEqual(
            evaluations[0]["id"],
            released.pk,
        )

        self.assertEqual(
            evaluations[0]["final_grade_percent"],
            "90.00",
        )

        self.assertEqual(
            evaluations[0]["status"],
            "finalized",
        )

        self.assertIsNotNone(
            evaluations[0]["released_at"]
        )

    def test_dashboard_does_not_expose_another_students_evaluation(self):
        """Academic grades must remain placement-owned."""

        other_evaluation = Evaluation.objects.create(
            placement=self.other_placement,
            evaluator=self.adviser,
            evaluation_type="academic",
            status="finalized",
            final_grade=Decimal("95.00"),
        )

        AuditLog.objects.create(
            actor=self.adviser,
            action="academic_evaluation.grade_released",
            entity="Evaluation",
            object_id=str(other_evaluation.pk),
            details={},
        )

        self.client.force_login(self.student)

        result = self.get_dashboard().json()["result"]

        evaluation_ids = [
            evaluation["id"]
            for placement in result["placements"]
            for evaluation in placement[
                "released_academic_evaluations"
            ]
        ]

        self.assertNotIn(
            other_evaluation.pk,
            evaluation_ids,
        )

    # ========================================================
    # 7. EMPTY DASHBOARD AND PRIVATE RESPONSE
    # ========================================================

    def test_student_without_placements_receives_empty_dashboard(self):
        """A Student with no placement receives valid empty data."""

        self.client.force_login(self.student)

        self.placement.delete()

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
            result["summary"]["placement_count"],
            0,
        )

        self.assertEqual(
            result["summary"]["hours"]["completion_percentage"],
            "0.00",
        )

    def test_dashboard_response_is_private_and_not_cacheable(self):
        """The personal dashboard must not be publicly cached."""

        self.client.force_login(self.student)

        response = self.get_dashboard()

        self.assertEqual(
            response.status_code,
            200,
        )

        self.assertEqual(
            response["Cache-Control"],
            "private, no-store",
        )
