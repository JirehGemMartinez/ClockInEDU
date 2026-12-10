
"""
Automated tests for the Phase 7.2 risk classification service.

Tests cover schedule progress, institutional thresholds,
pending approvals, and invalid assessment conditions.
"""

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
    SystemSetting,
    UserProfile,
)

from app.services.risk_service import (
    RISK_THRESHOLDS_SETTING_KEY,
    RiskThresholdConfigurationError,
    calculate_expected_schedule_progress,
    calculate_placement_risk,
    classify_progress_gap,
    validate_risk_thresholds,
)


User = get_user_model()


class RiskServiceTests(TestCase):
    """
    Tests Phase 7.2 risk assessment rules using actual Django models.
    """

    @classmethod
    def setUpTestData(cls):
        """Create shared users, profiles, organization and placement."""

        today = timezone.localdate()

        cls.student = User.objects.create_user(
            username="risk_student",
            password="TestPassword123!",
        )

        cls.mentor = User.objects.create_user(
            username="risk_mentor",
            password="TestPassword123!",
        )

        cls.adviser = User.objects.create_user(
            username="risk_adviser",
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
            name="Risk Service Test Organization",
        )

        cls.placement = InternshipPlacement.objects.create(
            student=cls.student,
            organization=organization,
            industry_mentor=cls.mentor,
            faculty_adviser=cls.adviser,
            required_hours=Decimal("100.00"),
            start_date=today - timedelta(days=50),
            end_date=today + timedelta(days=50),
            status="active",
        )

    def setUp(self):
        """Reset the test date and work-record counter."""

        self.today = timezone.localdate()
        self.record_index = 0

    def configure_thresholds(
        self,
        on_track_max_gap=5,
        critical_gap=20,
    ):
        """Create test-only institutional risk configuration."""

        return SystemSetting.objects.create(
            key=RISK_THRESHOLDS_SETTING_KEY,
            value={
                "on_track_max_gap_percentage_points": on_track_max_gap,
                "critical_gap_percentage_points": critical_gap,
            },
            description="Risk service automated test configuration.",
        )

    def add_rendered_hours(
        self,
        total_hours,
        attendance_status="approved",
        daily_log_status="approved",
    ):
        """
        Create Attendance/DailyLog pairs.

        Records are capped at 10 hours each and use separate work dates.
        Their statuses determine how progress_service categorizes them.
        """

        remaining = Decimal(str(total_hours))
        created_records = []

        while remaining > 0:

            duration = min(
                remaining,
                Decimal("10.00"),
            )

            now = timezone.now().replace(microsecond=0)

            seconds = int(
                duration * Decimal("3600")
            )

            work_date = (
                self.today
                - timedelta(days=self.record_index)
            )

            self.record_index += 1

            attendance = Attendance.objects.create(
                placement=self.placement,
                work_date=work_date,
                clock_in=now - timedelta(seconds=seconds),
                clock_out=now,
                break_deduction_minutes=0,
                status=attendance_status,
            )

            daily_log = DailyLog.objects.create(
                attendance=attendance,
                placement=self.placement,
                work_date=work_date,
                task_description="Risk service automated test work.",
                status=daily_log_status,
            )

            created_records.append(
                (attendance, daily_log)
            )

            remaining -= duration

        return created_records

    def test_missing_threshold_setting_returns_not_configured(self):
        """Do not invent a classification when institutional thresholds are absent."""

        result = calculate_placement_risk(
            self.placement,
            current_date=self.today,
        )

        self.assertEqual(
            result["classification"],
            "not_configured",
        )

        self.assertEqual(
            result["threshold_configuration_status"],
            "missing",
        )

        self.assertIsNone(
            result["pending_review_may_explain_gap"]
        )

        self.assertEqual(
            result["expected_progress_percentage"],
            Decimal("50.00"),
        )

    def test_approved_progress_within_threshold_is_on_track(self):
        """Classify approved progress meeting its schedule as On Track."""

        self.configure_thresholds()
        self.add_rendered_hours(50)

        result = calculate_placement_risk(
            self.placement,
            self.today,
        )

        self.assertEqual(
            result["classification"],
            "on_track",
        )

        self.assertEqual(
            result["actual_approved_progress_percentage"],
            Decimal("50.00"),
        )

        self.assertEqual(
            result["progress_gap_percentage_points"],
            Decimal("0.00"),
        )

    def test_gap_between_thresholds_is_at_risk(self):
        """Classify a moderate progress shortfall as At Risk."""

        self.configure_thresholds(5, 20)
        self.add_rendered_hours(40)

        result = calculate_placement_risk(
            self.placement,
            self.today,
        )

        self.assertEqual(
            result["classification"],
            "at_risk",
        )

        self.assertEqual(
            result["progress_gap_percentage_points"],
            Decimal("10.00"),
        )

    def test_gap_at_critical_boundary_is_critical(self):
        """A gap equal to the Critical threshold is Critical."""

        self.configure_thresholds(5, 20)
        self.add_rendered_hours(30)

        result = calculate_placement_risk(
            self.placement,
            self.today,
        )

        self.assertEqual(
            result["classification"],
            "critical",
        )

        self.assertEqual(
            result["progress_gap_percentage_points"],
            Decimal("20.00"),
        )

    def test_pending_hours_that_close_gap_change_status_to_awaiting_review(self):
        """Pending approvals can explain an apparent progress shortfall."""

        self.configure_thresholds()

        self.add_rendered_hours(40, "approved", "approved")
        self.add_rendered_hours(10, "pending", "pending")

        result = calculate_placement_risk(
            self.placement,
            self.today,
        )

        self.assertEqual(
            result["classification"],
            "awaiting_review",
        )

        self.assertEqual(
            result["underlying_classification"],
            "at_risk",
        )

        self.assertTrue(
            result["pending_review_may_explain_gap"]
        )

        self.assertEqual(
            result["actual_approved_progress_percentage"],
            Decimal("40.00"),
        )

        self.assertEqual(
            result["provisional_progress_percentage"],
            Decimal("50.00"),
        )

    def test_pending_hours_that_do_not_close_gap_leave_at_risk_status(self):
        """Insufficient pending hours must not conceal a real shortfall."""

        self.configure_thresholds()

        self.add_rendered_hours(40, "approved", "approved")
        self.add_rendered_hours(2, "pending", "pending")

        result = calculate_placement_risk(
            self.placement,
            self.today,
        )

        self.assertEqual(
            result["classification"],
            "at_risk",
        )

        self.assertFalse(
            result["pending_review_may_explain_gap"]
        )

    def test_overdue_incomplete_placement_is_critical_without_default_thresholds(self):
        """An overdue placement with insufficient approved hours is Critical."""

        self.placement.start_date = self.today - timedelta(days=101)
        self.placement.end_date = self.today - timedelta(days=1)

        self.placement.save(
            update_fields=["start_date", "end_date"]
        )

        self.add_rendered_hours(90)

        result = calculate_placement_risk(
            self.placement,
            self.today,
        )

        self.assertEqual(
            result["classification"],
            "critical",
        )

        self.assertTrue(
            result["schedule_overdue"]
        )

        self.assertEqual(
            result["threshold_configuration_status"],
            "missing",
        )

    def test_pending_hours_that_complete_overdue_requirement_await_review(self):
        """Allow review when pending hours could fulfill an overdue requirement."""

        self.placement.start_date = self.today - timedelta(days=101)
        self.placement.end_date = self.today - timedelta(days=1)

        self.placement.save(
            update_fields=["start_date", "end_date"]
        )

        self.add_rendered_hours(90, "approved", "approved")
        self.add_rendered_hours(10, "pending", "pending")

        result = calculate_placement_risk(
            self.placement,
            self.today,
        )

        self.assertEqual(
            result["classification"],
            "awaiting_review",
        )

        self.assertTrue(
            result["pending_review_may_explain_gap"]
        )

        self.assertEqual(
            result["provisional_progress_percentage"],
            Decimal("100.00"),
        )

    def test_date_before_start_has_zero_expected_progress(self):
        """Expected schedule progress cannot be negative."""

        self.configure_thresholds()

        before_start = (
            self.placement.start_date
            - timedelta(days=1)
        )

        result = calculate_placement_risk(
            self.placement,
            before_start,
        )

        self.assertEqual(
            result["expected_progress_percentage"],
            Decimal("0.00"),
        )

        self.assertEqual(
            result["classification"],
            "on_track",
        )

    def test_date_after_end_has_one_hundred_percent_expected_progress(self):
        """Expected schedule progress cannot exceed 100%."""

        after_end = (
            self.placement.end_date
            + timedelta(days=1)
        )

        result = calculate_expected_schedule_progress(
            self.placement,
            current_date=after_end,
        )

        self.assertEqual(
            result,
            Decimal("100.00"),
        )

    def test_missing_end_date_makes_schedule_unavailable(self):
        """A placement without an end date cannot be schedule-assessed."""

        self.placement.end_date = None

        self.placement.save(
            update_fields=["end_date"]
        )

        result = calculate_placement_risk(
            self.placement,
            self.today,
        )

        self.assertEqual(
            result["classification"],
            "unavailable",
        )

    def test_end_date_not_after_start_date_makes_schedule_unavailable(self):
        """Reject reversed or zero-length internship schedules."""

        self.placement.end_date = self.placement.start_date

        self.placement.save(
            update_fields=["end_date"]
        )

        result = calculate_placement_risk(
            self.placement,
            self.today,
        )

        self.assertEqual(
            result["classification"],
            "unavailable",
        )

    def test_zero_required_hours_makes_assessment_unavailable(self):
        """Avoid division by zero for invalid required-hour targets."""

        self.placement.required_hours = Decimal("0.00")

        self.placement.save(
            update_fields=["required_hours"]
        )

        result = calculate_placement_risk(
            self.placement,
            self.today,
        )

        self.assertEqual(
            result["classification"],
            "unavailable",
        )

        self.assertEqual(
            result["reason"],
            "required_hours_must_be_positive",
        )

    def test_non_active_placement_is_not_applicable(self):
        """Risk monitoring applies only to active placements."""

        self.placement.status = "completed"

        self.placement.save(
            update_fields=["status"]
        )

        result = calculate_placement_risk(
            self.placement,
            self.today,
        )

        self.assertEqual(
            result["classification"],
            "not_applicable",
        )

    def test_invalid_threshold_record_is_reported_without_crashing(self):
        """Malformed threshold configuration becomes a controlled status."""

        SystemSetting.objects.create(
            key=RISK_THRESHOLDS_SETTING_KEY,
            value={
                "on_track_max_gap_percentage_points": 20,
                "critical_gap_percentage_points": 10,
            },
        )

        result = calculate_placement_risk(
            self.placement,
            self.today,
        )

        self.assertEqual(
            result["classification"],
            "configuration_invalid",
        )

        self.assertEqual(
            result["threshold_configuration_status"],
            "invalid",
        )

    def test_threshold_validator_rejects_equal_or_reversed_boundaries(self):
        """Critical must be strictly greater than the On Track maximum."""

        with self.assertRaises(
            RiskThresholdConfigurationError
        ):
            validate_risk_thresholds({
                "on_track_max_gap_percentage_points": 10,
                "critical_gap_percentage_points": 10,
            })

    def test_threshold_validator_rejects_values_outside_percentage_range(self):
        """Threshold percentages must stay between 0 and 100."""

        with self.assertRaises(
            RiskThresholdConfigurationError
        ):
            validate_risk_thresholds({
                "on_track_max_gap_percentage_points": -1,
                "critical_gap_percentage_points": 20,
            })

    def test_gap_classification_uses_inclusive_threshold_boundaries(self):
        """Verify the exact On Track and Critical boundaries."""

        thresholds = validate_risk_thresholds({
            "on_track_max_gap_percentage_points": 5,
            "critical_gap_percentage_points": 20,
        })

        self.assertEqual(
            classify_progress_gap(5, thresholds),
            "on_track",
        )

        self.assertEqual(
            classify_progress_gap(6, thresholds),
            "at_risk",
        )

        self.assertEqual(
            classify_progress_gap(20, thresholds),
            "critical",
        )
