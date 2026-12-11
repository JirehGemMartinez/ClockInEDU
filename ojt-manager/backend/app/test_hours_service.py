
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from django.test import SimpleTestCase

from .models import Attendance
from .services.hours_service import calculate_rendered_hours


class RenderedHoursCalculationTests(SimpleTestCase):

    def setUp(self):
        self.clock_in = datetime(
            2026, 12, 6, 8, 0,
            tzinfo=timezone.utc,
        )

    def test_incomplete_attendance_returns_zero(self):
        result = calculate_rendered_hours(
            clock_in=self.clock_in,
            clock_out=None,
            break_deduction_minutes=0,
        )

        self.assertEqual(result, Decimal("0.00"))

    def test_eight_hours_without_break_deduction(self):
        clock_out = self.clock_in + timedelta(hours=8)

        result = calculate_rendered_hours(
            self.clock_in,
            clock_out,
            0,
        )

        self.assertEqual(result, Decimal("8.00"))

    def test_break_deduction_is_subtracted(self):
        clock_out = self.clock_in + timedelta(hours=8, minutes=30)

        result = calculate_rendered_hours(
            self.clock_in,
            clock_out,
            30,
        )

        self.assertEqual(result, Decimal("8.00"))

    def test_excessive_break_deduction_returns_zero(self):
        clock_out = self.clock_in + timedelta(minutes=30)

        result = calculate_rendered_hours(
            self.clock_in,
            clock_out,
            60,
        )

        self.assertEqual(result, Decimal("0.00"))

    def test_fractional_hours_are_rounded_to_two_places(self):
        clock_out = self.clock_in + timedelta(hours=7, minutes=10)

        result = calculate_rendered_hours(
            self.clock_in,
            clock_out,
            0,
        )

        self.assertEqual(result, Decimal("7.17"))

    def test_attendance_model_uses_calculation_service(self):
        clock_out = self.clock_in + timedelta(hours=8, minutes=30)

        attendance = Attendance(
            clock_in=self.clock_in,
            clock_out=clock_out,
            break_deduction_minutes=30,
        )

        self.assertEqual(
            attendance.rendered_hours,
            Decimal("8.00"),
        )

    def test_negative_or_reversed_interval_does_not_produce_negative_hours(self):
        clock_out = self.clock_in - timedelta(hours=1)

        result = calculate_rendered_hours(
            self.clock_in,
            clock_out,
            0,
        )

        self.assertEqual(result, Decimal("0.00"))
