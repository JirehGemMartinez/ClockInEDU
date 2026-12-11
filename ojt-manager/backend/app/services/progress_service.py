from decimal import Decimal, ROUND_HALF_UP

from ..models import Attendance, DailyLog


ZERO_HOURS = Decimal("0.00")
HOUR_PRECISION = Decimal("0.01")
PERCENT_PRECISION = Decimal("0.01")
MAX_COMPLETION_PERCENTAGE = Decimal("100.00")


def calculate_placement_progress(placement):
    """
    Calculate approved, pending, and rejected rendered hours
    for one internship placement.

    An attendance record contributes to approved hours only when:
        1. Attendance is approved.
        2. Its linked daily log exists.
        3. The daily log is approved.

    If either record is rejected, its rendered hours are rejected.
    All other completed sessions remain pending.

    Incomplete attendance sessions contribute zero hours.
    """

    approved_hours = ZERO_HOURS
    pending_hours = ZERO_HOURS
    rejected_hours = ZERO_HOURS

    attendance_records = (
        Attendance.objects
        .filter(placement=placement)
        .select_related("daily_log")
    )

    for attendance in attendance_records:
        rendered_hours = attendance.rendered_hours

        if rendered_hours <= ZERO_HOURS:
            continue

        try:
            daily_log = attendance.daily_log
        except DailyLog.DoesNotExist:
            daily_log = None

        # A rejection of either record rejects the day's hours.
        if (
            attendance.status == "rejected"
            or (
                daily_log is not None
                and daily_log.status == "rejected"
            )
        ):
            rejected_hours += rendered_hours

        # Both records must be approved.
        elif (
            attendance.status == "approved"
            and daily_log is not None
            and daily_log.status == "approved"
        ):
            approved_hours += rendered_hours

        # Missing or pending daily log means hours are still pending.
        else:
            pending_hours += rendered_hours

    required_hours = max(
        Decimal(placement.required_hours),
        ZERO_HOURS,
    )

    remaining_hours = max(
        required_hours - approved_hours,
        ZERO_HOURS,
    )

    if required_hours > ZERO_HOURS:
        completion_percentage = (
            approved_hours / required_hours
        ) * Decimal("100")

        completion_percentage = min(
            completion_percentage,
            MAX_COMPLETION_PERCENTAGE,
        )

    else:
        completion_percentage = ZERO_HOURS

    return {
        "placement_id": placement.pk,
        "required_hours": required_hours.quantize(HOUR_PRECISION),
        "approved_hours": approved_hours.quantize(HOUR_PRECISION),
        "pending_hours": pending_hours.quantize(HOUR_PRECISION),
        "rejected_hours": rejected_hours.quantize(HOUR_PRECISION),
        "remaining_hours": remaining_hours.quantize(HOUR_PRECISION),
        "completion_percentage": completion_percentage.quantize(
            PERCENT_PRECISION,
            rounding=ROUND_HALF_UP,
        ),
    }