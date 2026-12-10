from django.db import transaction
from django.utils import timezone

from ..models import Attendance, DailyLog
from ..roles import ROLE_INDUSTRY_MENTOR, get_user_role


# ============================================================
# SERVICE EXCEPTIONS
# ============================================================

class ApprovalServiceError(Exception):
    """Base exception for mentor review operations."""


class UnauthorizedReviewAction(ApprovalServiceError):
    """Raised when the user is not an authorized Industry Mentor."""


class ReviewRecordNotFoundError(ApprovalServiceError):
    """Raised when a record is missing or outside the mentor's assignments."""


class ReviewAlreadyCompletedError(ApprovalServiceError):
    """Raised when someone attempts to review an already-decided record."""


class IncompleteAttendanceReviewError(ApprovalServiceError):
    """Raised when attendance has no valid completed clock-in/out interval."""


class InvalidReviewDecisionError(ApprovalServiceError):
    """Raised when the supplied review decision is invalid."""


class RejectionCommentRequiredError(ApprovalServiceError):
    """Raised when a rejection is submitted without a comment."""


# ============================================================
# SHARED VALIDATION
# ============================================================

VALID_DECISIONS = {"approved", "rejected"}


def _require_industry_mentor(mentor):
    """
    Only authenticated Industry Mentors may review workplace records.
    """

    if not mentor or not mentor.is_authenticated:
        raise UnauthorizedReviewAction(
            "Authentication is required."
        )

    if get_user_role(mentor) != ROLE_INDUSTRY_MENTOR:
        raise UnauthorizedReviewAction(
            "Only an Industry Mentor may review workplace records."
        )


def _validate_decision(decision, remarks):
    """
    Validate approval/rejection input.

    Rejection requires a non-empty explanation.
    Approval may include an optional comment.
    """

    if not isinstance(decision, str):
        raise InvalidReviewDecisionError(
            "Decision must be approved or rejected."
        )

    decision = decision.strip().lower()

    if decision not in VALID_DECISIONS:
        raise InvalidReviewDecisionError(
            "Decision must be approved or rejected."
        )

    if remarks is None:
        remarks = ""

    if not isinstance(remarks, str):
        raise InvalidReviewDecisionError(
            "Review remarks must be text."
        )

    remarks = remarks.strip()

    if decision == "rejected" and not remarks:
        raise RejectionCommentRequiredError(
            "A comment is required when rejecting a record."
        )

    return decision, remarks


def _validate_completed_attendance(attendance):
    """
    Ensure that the attendance record has a valid completed interval.
    """

    if (
        attendance.clock_in is None
        or attendance.clock_out is None
        or attendance.clock_out <= attendance.clock_in
    ):
        raise IncompleteAttendanceReviewError(
            "Attendance must have a valid clock-in and clock-out "
            "before it can be reviewed."
        )


# ============================================================
# ATTENDANCE REVIEW
# ============================================================

def review_attendance(
    *,
    mentor,
    attendance_id,
    decision,
    remarks="",
):
    """
    Approve or reject an attendance record.

    Access:
        Assigned Industry Mentor only.

    Rules:
        - Attendance must belong to the mentor's assigned placement.
        - Clock-in and clock-out must both exist.
        - Clock-out must be later than clock-in.
        - Only pending attendance may be reviewed.
        - Rejection requires remarks.
        - Reviewer and review timestamp are recorded.
    """

    _require_industry_mentor(mentor)

    decision, remarks = _validate_decision(
        decision,
        remarks,
    )

    with transaction.atomic():
        attendance = (
            Attendance.objects
            .select_for_update()
            .select_related("placement")
            .filter(
                pk=attendance_id,
                placement__industry_mentor=mentor,
            )
            .first()
        )

        if attendance is None:
            raise ReviewRecordNotFoundError(
                "Attendance record not found."
            )

        if attendance.status != "pending":
            raise ReviewAlreadyCompletedError(
                "This attendance record has already been reviewed."
            )

        _validate_completed_attendance(attendance)

        attendance.status = decision
        attendance.reviewed_by = mentor
        attendance.reviewed_at = timezone.now()
        attendance.remarks = remarks

        attendance.save(
            update_fields=[
                "status",
                "reviewed_by",
                "reviewed_at",
                "remarks",
            ]
        )

        return attendance


# ============================================================
# DAILY LOG REVIEW
# ============================================================

def review_daily_log(
    *,
    mentor,
    daily_log_id,
    decision,
    remarks="",
):
    """
    Approve or reject a student's daily activity log.

    Access:
        Assigned Industry Mentor only.

    Rules:
        - Daily log must belong to the mentor's assigned placement.
        - Its linked attendance must have a valid completed interval.
        - Only pending daily logs may be reviewed.
        - Rejection requires remarks.
        - Reviewer and review timestamp are recorded.
    """

    _require_industry_mentor(mentor)

    decision, remarks = _validate_decision(
        decision,
        remarks,
    )

    with transaction.atomic():
        daily_log = (
            DailyLog.objects
            .select_for_update()
            .select_related(
                "placement",
                "attendance",
            )
            .filter(
                pk=daily_log_id,
                placement__industry_mentor=mentor,
            )
            .first()
        )

        if daily_log is None:
            raise ReviewRecordNotFoundError(
                "Daily log record not found."
            )

        if daily_log.status != "pending":
            raise ReviewAlreadyCompletedError(
                "This daily log has already been reviewed."
            )

        _validate_completed_attendance(
            daily_log.attendance
        )

        daily_log.status = decision
        daily_log.reviewed_by = mentor
        daily_log.reviewed_at = timezone.now()
        daily_log.reviewer_remarks = remarks

        daily_log.save(
            update_fields=[
                "status",
                "reviewed_by",
                "reviewed_at",
                "reviewer_remarks",
            ]
        )

        return daily_log