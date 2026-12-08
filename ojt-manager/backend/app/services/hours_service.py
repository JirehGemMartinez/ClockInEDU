
from decimal import Decimal


# ============================================================
# WORKING-HOUR CONSTANTS
# ============================================================

ZERO_HOURS = Decimal("0.00")
HOUR_PRECISION = Decimal("0.01")

SECONDS_PER_HOUR = Decimal("3600")
SECONDS_PER_MINUTE = Decimal("60")
MICROSECONDS_PER_SECOND = Decimal("1000000")


# ============================================================
# WORKING-HOUR CALCULATION
# ============================================================

def calculate_rendered_hours(
    clock_in,
    clock_out,
    break_deduction_minutes=0,
):
    """
    Calculate the net rendered working hours.

    Formula:
        elapsed hours - break deduction

    Rules:
        - Missing timestamps return 0.00.
        - Break deduction is taken from the Attendance record.
        - Negative results are clamped to zero.
        - Final result is rounded to two decimal places.
    """

    # An incomplete attendance session cannot produce
    # rendered working hours.
    if clock_in is None or clock_out is None:
        return ZERO_HOURS

    # Calculate the exact elapsed duration.
    elapsed = clock_out - clock_in

    elapsed_seconds = (
        Decimal(elapsed.days * 86400 + elapsed.seconds)
        + (
            Decimal(elapsed.microseconds)
            / MICROSECONDS_PER_SECOND
        )
    )

    # Convert elapsed seconds into hours.
    elapsed_hours = (
        elapsed_seconds / SECONDS_PER_HOUR
    )

    # Convert the recorded break deduction into hours.
    break_hours = (
        Decimal(break_deduction_minutes)
        / SECONDS_PER_MINUTE
    )

    # Calculate net rendered hours.
    rendered_hours = elapsed_hours - break_hours

    # Prevent negative working-hour totals.
    rendered_hours = max(
        rendered_hours,
        Decimal("0"),
    )

    # Standardize the result to two decimal places.
    return rendered_hours.quantize(HOUR_PRECISION)
