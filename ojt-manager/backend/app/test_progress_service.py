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

from app.services.progress_service import (
    calculate_placement_progress,
)


User = get_user_model()


class ProgressServiceTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        today = timezone.localdate()
        now = timezone.now()

        cls.student = User.objects.create_user(
            username="progress_student",
            password="TestPassword123!",
        )

        cls.mentor = User.objects.create_user(
            username="progress_mentor",
            password="TestPassword123!",
        )

        cls.adviser = User.objects.create_user(
            username="progress_adviser",
            password="TestPassword123!",
        )

        UserProfile.objects.create(
            user=cls.student,
            role="student",
        )

        UserProfile.objects.create(
            user=cls.mentor,
            role="industry_mentor",
        )

        UserProfile.objects.create(
            user=cls.adviser,
            role="faculty_adviser",
        )

        organization = Organization.objects.create(
            name="Progress Test Organization",
        )

        cls.placement = InternshipPlacement.objects.create(
            student=cls.student,
            organization=organization,
            industry_mentor=cls.mentor,
            faculty_adviser=cls.adviser,
            required_hours=Decimal("500.00"),
            start_date=today - timedelta(days=1),
            end_date=today + timedelta(days=30),
            status="active",
        )

        cls.attendance = Attendance.objects.create(
            placement=cls.placement,
            work_date=today,
            clock_in=now - timedelta(hours=8),
            clock_out=now,
            break_deduction_minutes=0,
            status="approved",
        )

        cls.daily_log = DailyLog.objects.create(
            attendance=cls.attendance,
            placement=cls.placement,
            work_date=today,
            task_description="Completed assigned workplace tasks.",
            status="approved",
        )

    def create_workday(
        self,
        day_offset,
        duration_hours,
        attendance_status="pending",
        log_status="pending",
        include_log=True,
        completed=True,
    ):
        work_date = (
            timezone.localdate()
            + timedelta(days=day_offset)
        )

        now = timezone.now()
        clock_in = now - timedelta(hours=duration_hours)
        clock_out = now if completed else None

        attendance = Attendance.objects.create(
            placement=self.placement,
            work_date=work_date,
            clock_in=clock_in,
            clock_out=clock_out,
            break_deduction_minutes=0,
            status=attendance_status,
        )

        daily_log = None

        if include_log:
            daily_log = DailyLog.objects.create(
                attendance=attendance,
                placement=self.placement,
                work_date=work_date,
                task_description="Progress service test activity.",
                status=log_status,
            )

        return attendance, daily_log

    def test_both_approved_records_contribute_to_approved_hours(self):
        result = calculate_placement_progress(self.placement)

        self.assertEqual(
            result["approved_hours"],
            Decimal("8.00"),
        )

        self.assertEqual(
            result["pending_hours"],
            Decimal("0.00"),
        )

        self.assertEqual(
            result["rejected_hours"],
            Decimal("0.00"),
        )

    def test_pending_attendance_is_not_counted_as_approved(self):
        self.daily_log.status = "approved"
        self.daily_log.save()

        self.attendance.status = "pending"
        self.attendance.save()

        result = calculate_placement_progress(self.placement)

        self.assertEqual(
            result["approved_hours"],
            Decimal("0.00"),
        )

        self.assertEqual(
            result["pending_hours"],
            Decimal("8.00"),
        )

    def test_pending_daily_log_is_not_counted_as_approved(self):
        self.attendance.status = "approved"
        self.attendance.save()

        self.daily_log.status = "pending"
        self.daily_log.save()

        result = calculate_placement_progress(self.placement)

        self.assertEqual(
            result["approved_hours"],
            Decimal("0.00"),
        )

        self.assertEqual(
            result["pending_hours"],
            Decimal("8.00"),
        )

    def test_rejected_attendance_excludes_hours_from_approved_total(self):
        self.attendance.status = "rejected"
        self.attendance.save()

        result = calculate_placement_progress(self.placement)

        self.assertEqual(
            result["rejected_hours"],
            Decimal("8.00"),
        )

        self.assertEqual(
            result["approved_hours"],
            Decimal("0.00"),
        )

    def test_rejected_daily_log_excludes_hours_from_approved_total(self):
        self.daily_log.status = "rejected"
        self.daily_log.save()

        result = calculate_placement_progress(self.placement)

        self.assertEqual(
            result["rejected_hours"],
            Decimal("8.00"),
        )

        self.assertEqual(
            result["approved_hours"],
            Decimal("0.00"),
        )

    def test_missing_daily_log_keeps_hours_pending(self):
        self.attendance.status = "approved"
        self.attendance.save()

        self.daily_log.delete()

        result = calculate_placement_progress(self.placement)

        self.assertEqual(
            result["approved_hours"],
            Decimal("0.00"),
        )

        self.assertEqual(
            result["pending_hours"],
            Decimal("8.00"),
        )

    def test_multiple_days_are_aggregated_by_review_status(self):
        self.create_workday(
            day_offset=1,
            duration_hours=6,
            attendance_status="pending",
            log_status="approved",
        )

        self.create_workday(
            day_offset=2,
            duration_hours=4,
            attendance_status="rejected",
            log_status="approved",
        )

        result = calculate_placement_progress(self.placement)

        self.assertEqual(
            result["approved_hours"],
            Decimal("8.00"),
        )

        self.assertEqual(
            result["pending_hours"],
            Decimal("6.00"),
        )

        self.assertEqual(
            result["rejected_hours"],
            Decimal("4.00"),
        )

    def test_incomplete_attendance_contributes_zero_hours(self):
        self.create_workday(
            day_offset=1,
            duration_hours=8,
            completed=False,
        )

        result = calculate_placement_progress(self.placement)

        self.assertEqual(
            result["approved_hours"],
            Decimal("8.00"),
        )

        self.assertEqual(
            result["pending_hours"],
            Decimal("0.00"),
        )

    def test_completion_percentage_is_capped_at_100(self):
        self.placement.required_hours = Decimal("4.00")

        result = calculate_placement_progress(self.placement)

        self.assertEqual(
            result["approved_hours"],
            Decimal("8.00"),
        )

        self.assertEqual(
            result["remaining_hours"],
            Decimal("0.00"),
        )

        self.assertEqual(
            result["completion_percentage"],
            Decimal("100.00"),
        )

    def test_zero_required_hours_does_not_cause_division_error(self):
        self.placement.required_hours = Decimal("0.00")

        result = calculate_placement_progress(self.placement)

        self.assertEqual(
            result["completion_percentage"],
            Decimal("0.00"),
        )