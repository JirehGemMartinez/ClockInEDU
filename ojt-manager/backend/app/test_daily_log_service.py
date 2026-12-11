
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone

from .models import (
    Attendance,
    DailyLog,
    InternshipPlacement,
    Organization,
    UserProfile,
)
from .services.daily_log_service import (
    submit_daily_log,
    UnauthorizedDailyLogAction,
    AttendanceNotFoundError,
    IncompleteAttendanceError,
    InvalidDailyLogDescriptionError,
    DailyLogAlreadyExistsError,
)


User = get_user_model()


class DailyLogSubmissionTests(TestCase):

    def setUp(self):
        today = timezone.localdate()

        self.student = User.objects.create_user(
            username="dailylog_student",
            password="TestPassword123!",
        )

        UserProfile.objects.create(
            user=self.student,
            role="student",
        )

        self.organization = Organization.objects.create(
            name="Daily Log Test Organization",
        )

        self.placement = InternshipPlacement.objects.create(
            student=self.student,
            organization=self.organization,
            industry_mentor=self.student,
            faculty_adviser=self.student,
            required_hours=500,
            start_date=today - timedelta(days=1),
            end_date=today + timedelta(days=30),
            status="active",
        )

        current_time = timezone.now()

        self.attendance = Attendance.objects.create(
            placement=self.placement,
            work_date=today,
            clock_in=current_time - timedelta(hours=8),
            clock_out=current_time,
            break_deduction_minutes=0,
            status="pending",
        )

    def test_student_can_submit_daily_log(self):
        daily_log = submit_daily_log(
            student=self.student,
            attendance_id=self.attendance.pk,
            task_description="Completed assigned development tasks.",
        )

        self.assertIsNotNone(daily_log.pk)
        self.assertEqual(daily_log.status, "pending")
        self.assertEqual(daily_log.attendance, self.attendance)
        self.assertEqual(daily_log.placement, self.placement)
        self.assertEqual(
            daily_log.work_date,
            self.attendance.work_date,
        )

    def test_daily_log_description_is_trimmed(self):
        daily_log = submit_daily_log(
            student=self.student,
            attendance_id=self.attendance.pk,
            task_description="  Completed assigned tasks.  ",
        )

        self.assertEqual(
            daily_log.task_description,
            "Completed assigned tasks.",
        )

    def test_empty_description_is_rejected(self):
        with self.assertRaises(InvalidDailyLogDescriptionError):
            submit_daily_log(
                student=self.student,
                attendance_id=self.attendance.pk,
                task_description="   ",
            )

    def test_incomplete_attendance_is_rejected(self):
        self.attendance.clock_out = None
        self.attendance.save(update_fields=["clock_out"])

        with self.assertRaises(IncompleteAttendanceError):
            submit_daily_log(
                student=self.student,
                attendance_id=self.attendance.pk,
                task_description="Completed assigned tasks.",
            )

    def test_another_students_attendance_is_not_accessible(self):
        another_student = User.objects.create_user(
            username="another_student",
            password="TestPassword123!",
        )

        UserProfile.objects.create(
            user=another_student,
            role="student",
        )

        with self.assertRaises(AttendanceNotFoundError):
            submit_daily_log(
                student=another_student,
                attendance_id=self.attendance.pk,
                task_description="Attempted unauthorized submission.",
            )

    def test_duplicate_daily_log_is_rejected(self):
        submit_daily_log(
            student=self.student,
            attendance_id=self.attendance.pk,
            task_description="First submission.",
        )

        with self.assertRaises(DailyLogAlreadyExistsError):
            submit_daily_log(
                student=self.student,
                attendance_id=self.attendance.pk,
                task_description="Duplicate submission.",
            )

    def test_non_student_cannot_submit_daily_log(self):
        mentor = User.objects.create_user(
            username="dailylog_mentor",
            password="TestPassword123!",
        )

        UserProfile.objects.create(
            user=mentor,
            role="industry_mentor",
        )

        with self.assertRaises(UnauthorizedDailyLogAction):
            submit_daily_log(
                student=mentor,
                attendance_id=self.attendance.pk,
                task_description="Unauthorized submission.",
            )

    def test_missing_attendance_is_rejected(self):
        with self.assertRaises(AttendanceNotFoundError):
            submit_daily_log(
                student=self.student,
                attendance_id=999999,
                task_description="Completed assigned tasks.",
            )
