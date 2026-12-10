from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone

from app.models import (
    Attendance,
    DailyLog,
    InternshipPlacement,
    Organization,
    UserProfile,
)

from app.services.approval_service import (
    review_attendance,
    review_daily_log,
    UnauthorizedReviewAction,
    ReviewRecordNotFoundError,
    ReviewAlreadyCompletedError,
    IncompleteAttendanceReviewError,
    InvalidReviewDecisionError,
    RejectionCommentRequiredError,
)


User = get_user_model()


class ApprovalServiceTests(TestCase):

    def create_account(self, username, role):
        user = User.objects.create_user(
            username=username,
            password="TestPassword123!",
        )

        UserProfile.objects.create(
            user=user,
            role=role,
        )

        return user

    def setUp(self):
        today = timezone.localdate()
        now = timezone.now()

        self.student = self.create_account(
            "approval_student",
            "student",
        )

        self.mentor = self.create_account(
            "approval_mentor",
            "industry_mentor",
        )

        self.other_mentor = self.create_account(
            "other_approval_mentor",
            "industry_mentor",
        )

        self.adviser = self.create_account(
            "approval_adviser",
            "faculty_adviser",
        )

        self.organization = Organization.objects.create(
            name="Approval Test Organization",
        )

        self.placement = InternshipPlacement.objects.create(
            student=self.student,
            organization=self.organization,
            industry_mentor=self.mentor,
            faculty_adviser=self.adviser,
            required_hours=Decimal("500.00"),
            start_date=today - timedelta(days=1),
            end_date=today + timedelta(days=30),
            status="active",
        )

        self.attendance = Attendance.objects.create(
            placement=self.placement,
            work_date=today,
            clock_in=now - timedelta(hours=8),
            clock_out=now,
            break_deduction_minutes=0,
            status="pending",
        )

        self.daily_log = DailyLog.objects.create(
            attendance=self.attendance,
            placement=self.placement,
            work_date=today,
            task_description="Completed assigned workplace tasks.",
            status="pending",
        )

    # ========================================================
    # ATTENDANCE APPROVAL TESTS
    # ========================================================

    def test_assigned_mentor_can_approve_attendance(self):
        result = review_attendance(
            mentor=self.mentor,
            attendance_id=self.attendance.pk,
            decision="approved",
        )

        self.assertEqual(result.status, "approved")
        self.assertEqual(result.reviewed_by, self.mentor)
        self.assertIsNotNone(result.reviewed_at)

    def test_assigned_mentor_can_reject_attendance(self):
        result = review_attendance(
            mentor=self.mentor,
            attendance_id=self.attendance.pk,
            decision="rejected",
            remarks="Attendance details require correction.",
        )

        self.assertEqual(result.status, "rejected")
        self.assertEqual(
            result.remarks,
            "Attendance details require correction.",
        )
        self.assertEqual(result.reviewed_by, self.mentor)
        self.assertIsNotNone(result.reviewed_at)

    def test_attendance_rejection_requires_comment(self):
        with self.assertRaises(RejectionCommentRequiredError):
            review_attendance(
                mentor=self.mentor,
                attendance_id=self.attendance.pk,
                decision="rejected",
            )

    def test_other_mentor_cannot_review_attendance(self):
        with self.assertRaises(ReviewRecordNotFoundError):
            review_attendance(
                mentor=self.other_mentor,
                attendance_id=self.attendance.pk,
                decision="approved",
            )

    def test_student_cannot_review_attendance(self):
        with self.assertRaises(UnauthorizedReviewAction):
            review_attendance(
                mentor=self.student,
                attendance_id=self.attendance.pk,
                decision="approved",
            )

    def test_incomplete_attendance_cannot_be_reviewed(self):
        incomplete = Attendance.objects.create(
            placement=self.placement,
            work_date=self.attendance.work_date + timedelta(days=1),
            clock_in=timezone.now() - timedelta(hours=8),
            clock_out=None,
            status="pending",
        )

        with self.assertRaises(IncompleteAttendanceReviewError):
            review_attendance(
                mentor=self.mentor,
                attendance_id=incomplete.pk,
                decision="approved",
            )

    def test_attendance_cannot_be_reviewed_twice(self):
        review_attendance(
            mentor=self.mentor,
            attendance_id=self.attendance.pk,
            decision="approved",
        )

        with self.assertRaises(ReviewAlreadyCompletedError):
            review_attendance(
                mentor=self.mentor,
                attendance_id=self.attendance.pk,
                decision="rejected",
                remarks="Second review attempt.",
            )

    def test_invalid_attendance_decision_is_rejected(self):
        with self.assertRaises(InvalidReviewDecisionError):
            review_attendance(
                mentor=self.mentor,
                attendance_id=self.attendance.pk,
                decision="maybe",
            )

    # ========================================================
    # DAILY LOG APPROVAL TESTS
    # ========================================================

    def test_assigned_mentor_can_approve_daily_log(self):
        result = review_daily_log(
            mentor=self.mentor,
            daily_log_id=self.daily_log.pk,
            decision="approved",
        )

        self.assertEqual(result.status, "approved")
        self.assertEqual(result.reviewed_by, self.mentor)
        self.assertIsNotNone(result.reviewed_at)

    def test_assigned_mentor_can_reject_daily_log(self):
        result = review_daily_log(
            mentor=self.mentor,
            daily_log_id=self.daily_log.pk,
            decision="rejected",
            remarks="Please provide more details about the tasks.",
        )

        self.assertEqual(result.status, "rejected")
        self.assertEqual(
            result.reviewer_remarks,
            "Please provide more details about the tasks.",
        )
        self.assertEqual(result.reviewed_by, self.mentor)
        self.assertIsNotNone(result.reviewed_at)

    def test_daily_log_rejection_requires_comment(self):
        with self.assertRaises(RejectionCommentRequiredError):
            review_daily_log(
                mentor=self.mentor,
                daily_log_id=self.daily_log.pk,
                decision="rejected",
            )

    def test_other_mentor_cannot_review_daily_log(self):
        with self.assertRaises(ReviewRecordNotFoundError):
            review_daily_log(
                mentor=self.other_mentor,
                daily_log_id=self.daily_log.pk,
                decision="approved",
            )

    def test_daily_log_with_incomplete_attendance_cannot_be_reviewed(self):
        now = timezone.now()
        next_date = self.daily_log.work_date + timedelta(days=1)

        incomplete = Attendance.objects.create(
            placement=self.placement,
            work_date=next_date,
            clock_in=now - timedelta(hours=8),
            clock_out=None,
            status="pending",
        )

        incomplete_log = DailyLog.objects.create(
            attendance=incomplete,
            placement=self.placement,
            work_date=next_date,
            task_description="Incomplete attendance test.",
            status="pending",
        )

        with self.assertRaises(IncompleteAttendanceReviewError):
            review_daily_log(
                mentor=self.mentor,
                daily_log_id=incomplete_log.pk,
                decision="approved",
            )

    def test_daily_log_cannot_be_reviewed_twice(self):
        review_daily_log(
            mentor=self.mentor,
            daily_log_id=self.daily_log.pk,
            decision="approved",
        )

        with self.assertRaises(ReviewAlreadyCompletedError):
            review_daily_log(
                mentor=self.mentor,
                daily_log_id=self.daily_log.pk,
                decision="rejected",
                remarks="Second review attempt.",
            )

    def test_faculty_adviser_cannot_review_daily_log(self):
        with self.assertRaises(UnauthorizedReviewAction):
            review_daily_log(
                mentor=self.adviser,
                daily_log_id=self.daily_log.pk,
                decision="approved",
            )