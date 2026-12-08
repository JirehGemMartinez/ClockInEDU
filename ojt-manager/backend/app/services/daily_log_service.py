
from django.db import IntegrityError, transaction

from ..models import Attendance, DailyLog
from ..roles import ROLE_STUDENT, get_user_role


# ============================================================
# DAILY LOG SERVICE EXCEPTIONS
# ============================================================

class DailyLogServiceError(Exception):
    """Base exception for daily-log workflow errors."""


class UnauthorizedDailyLogAction(DailyLogServiceError):
    """Raised when the user cannot submit a daily log."""


class AttendanceNotFoundError(DailyLogServiceError):
    """Raised when the attendance record cannot be found."""


class IncompleteAttendanceError(DailyLogServiceError):
    """Raised when attendance has not been clocked out."""


class InvalidDailyLogDescriptionError(DailyLogServiceError):
    """Raised when the submitted activity description is invalid."""


class DailyLogAlreadyExistsError(DailyLogServiceError):
    """Raised when a daily log already exists for the attendance/date."""


# ============================================================
# DAILY LOG SUBMISSION
# ============================================================

def submit_daily_log(*, student, attendance_id, task_description):
    """
    Submit one daily activity log for a completed attendance session.

    Rules:
        - Only authenticated Student Trainees may submit.
        - Attendance must belong to the requesting student.
        - Attendance must have both clock-in and clock-out.
        - Description must not be empty.
        - Placement and work date come from the attendance record.
        - Daily log is linked to exactly one attendance record.
        - New daily logs begin in pending status.
        - Duplicate daily logs are rejected.
    """

    if not student or not student.is_authenticated:
        raise UnauthorizedDailyLogAction(
            "Authentication is required."
        )

    if get_user_role(student) != ROLE_STUDENT:
        raise UnauthorizedDailyLogAction(
            "Only Student Trainees may submit daily logs."
        )

    if not isinstance(task_description, str) or not task_description.strip():
        raise InvalidDailyLogDescriptionError(
            "A description of the completed work is required."
        )

    description = task_description.strip()

    try:
        with transaction.atomic():

            attendance = (
                Attendance.objects
                .select_for_update()
                .select_related("placement")
                .filter(
                    pk=attendance_id,
                    placement__student=student,
                )
                .first()
            )

            if attendance is None:
                raise AttendanceNotFoundError(
                    "Attendance record was not found."
                )

            if attendance.clock_in is None or attendance.clock_out is None:
                raise IncompleteAttendanceError(
                    "You must clock in and clock out before submitting a daily log."
                )

            # Check both relationships to protect against duplicate
            # submissions and inconsistent placement/date records.
            existing_log = DailyLog.objects.filter(
                attendance=attendance
            ).exists()

            existing_date_log = DailyLog.objects.filter(
                placement=attendance.placement,
                work_date=attendance.work_date,
            ).exists()

            if existing_log or existing_date_log:
                raise DailyLogAlreadyExistsError(
                    "A daily log has already been submitted for this working day."
                )

            daily_log = DailyLog.objects.create(
                attendance=attendance,
                placement=attendance.placement,
                work_date=attendance.work_date,
                task_description=description,
                status="pending",
            )

            return daily_log

    except IntegrityError as exc:
        # Database uniqueness constraints remain the final
        # protection against concurrent duplicate submissions.
        raise DailyLogAlreadyExistsError(
            "A daily log already exists for this working day."
        ) from exc
