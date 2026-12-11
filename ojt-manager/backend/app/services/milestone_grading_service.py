"""
OJT MANAGER — FACULTY MILESTONE GRADING SERVICE

PHASE 6.3

PURPOSE
-------
Handle academic review and grading of Student milestone submissions.

AUTHORITY
---------
Faculty Adviser:
    May grade submissions belonging to assigned placements.

Student:
    May view their own grading results and feedback.
    Cannot grade or modify review decisions.

Industry Mentor:
    Does not grade academic milestones.

System Administrator:
    Does not perform academic grading.

GRADING DECISIONS
-----------------
approved:
    Accepts the submission and completes the milestone.

revision_requested:
    Returns the submission to the Student for another attempt.

rejected:
    Records a final rejection of that submission attempt.

DATA INTEGRITY
--------------
Only the latest pending submission attempt may be graded.

Previous submission attempts remain unchanged.

Every grading decision records:
    - Faculty Adviser
    - Decision
    - Feedback
    - Score, when supplied
    - Maximum score, when supplied
    - Review timestamp

Sensitive grading decisions are also written to AuditLog.

This module contains business logic only.
HTTP requests and responses belong in app/views.py.
"""

from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.utils import timezone

from ..models import (
    AuditLog,
    Milestone,
    MilestoneSubmission,
)

from ..roles import (
    ROLE_FACULTY_ADVISER,
    get_user_role,
)


# ============================================================
# 1. SERVICE EXCEPTIONS
# ============================================================

class MilestoneGradingServiceError(Exception):
    """Base exception for milestone grading operations."""


class UnauthorizedMilestoneGradingAction(
    MilestoneGradingServiceError
):
    """Raised when the requesting user cannot grade milestones."""


class MilestoneSubmissionForGradingNotFoundError(
    MilestoneGradingServiceError
):
    """Raised when a submission is outside the Adviser's scope."""


class InvalidMilestoneGradeError(
    MilestoneGradingServiceError
):
    """Raised when grading input fails validation."""


class MilestoneGradingConflictError(
    MilestoneGradingServiceError
):
    """Raised when a submission cannot be graded in its current state."""


# ============================================================
# 2. FACULTY ADVISER AUTHORIZATION
# ============================================================

def _require_faculty_adviser(adviser):
    """
    Ensure that the actor is an authenticated Faculty Adviser.
    """

    if (
        not adviser
        or not getattr(adviser, "is_authenticated", False)
        or get_user_role(adviser) != ROLE_FACULTY_ADVISER
    ):
        raise UnauthorizedMilestoneGradingAction(
            "Only an authenticated Faculty Adviser may grade "
            "academic milestone submissions."
        )


# ============================================================
# 3. DECIMAL SCORE VALIDATION
# ============================================================

def _parse_optional_score(value, field_name):
    """
    Convert a supplied numeric value into a validated Decimal.

    Accepted:
        Integer
        Decimal
        Numeric string
        JSON numeric value

    Empty values are treated as None.
    """

    if value is None:
        return None

    if isinstance(value, bool):
        raise InvalidMilestoneGradeError(
            f"{field_name} must be a valid number."
        )

    raw_value = str(value).strip()

    if not raw_value:
        return None

    try:
        result = Decimal(raw_value)

    except (InvalidOperation, TypeError, ValueError):
        raise InvalidMilestoneGradeError(
            f"{field_name} must be a valid number."
        )

    if not result.is_finite():
        raise InvalidMilestoneGradeError(
            f"{field_name} must be a finite number."
        )

    sign, digits, exponent = result.as_tuple()

    decimal_places = max(-exponent, 0)

    integer_digits = max(
        len(digits) + exponent,
        0,
    )

    # Matches DecimalField(max_digits=7, decimal_places=2).
    if (
        decimal_places > 2
        or integer_digits > 5
        or len(digits) > 7
    ):
        raise InvalidMilestoneGradeError(
            f"{field_name} supports up to five integer digits "
            "and two decimal places."
        )

    return result


def _validate_score_pair(score, maximum_score):
    """
    Validate the optional score and maximum-score pair.

    Both must be supplied together.

    No institution-specific grading scale is assumed.
    """

    normalized_score = _parse_optional_score(
        score,
        "score",
    )

    normalized_maximum = _parse_optional_score(
        maximum_score,
        "maximum_score",
    )

    if (
        normalized_score is None
        and normalized_maximum is None
    ):
        return None, None

    if (
        normalized_score is None
        or normalized_maximum is None
    ):
        raise InvalidMilestoneGradeError(
            "score and maximum_score must be supplied together."
        )

    if normalized_score < Decimal("0"):
        raise InvalidMilestoneGradeError(
            "score cannot be negative."
        )

    if normalized_maximum <= Decimal("0"):
        raise InvalidMilestoneGradeError(
            "maximum_score must be greater than zero."
        )

    if normalized_score > normalized_maximum:
        raise InvalidMilestoneGradeError(
            "score cannot exceed maximum_score."
        )

    return normalized_score, normalized_maximum


# ============================================================
# 4. GRADING INPUT VALIDATION
# ============================================================

VALID_GRADING_DECISIONS = {
    "approved",
    "revision_requested",
    "rejected",
}


def _validate_grading_input(
    *,
    decision,
    feedback,
    score,
    maximum_score,
):
    """
    Normalize and validate all grading input.
    """

    if not isinstance(decision, str):
        raise InvalidMilestoneGradeError(
            "A valid grading decision is required."
        )

    decision = decision.strip().lower()

    if decision not in VALID_GRADING_DECISIONS:
        raise InvalidMilestoneGradeError(
            "Decision must be approved, revision_requested, "
            "or rejected."
        )

    if feedback is None:
        feedback = ""

    if not isinstance(feedback, str):
        raise InvalidMilestoneGradeError(
            "Grading feedback must be text."
        )

    feedback = feedback.strip()

    if (
        decision in {"revision_requested", "rejected"}
        and not feedback
    ):
        raise InvalidMilestoneGradeError(
            "Feedback is required when requesting a revision "
            "or rejecting a submission."
        )

    normalized_score, normalized_maximum = (
        _validate_score_pair(
            score,
            maximum_score,
        )
    )

    return (
        decision,
        feedback,
        normalized_score,
        normalized_maximum,
    )


# ============================================================
# 5. LOCK AND RESOLVE SUBMISSION
# ============================================================

def _get_locked_adviser_submission(
    *,
    adviser,
    submission_id,
):
    """
    Retrieve the submission only when it belongs to a placement
    assigned to the requesting Faculty Adviser.

    Lock order:
        1. Milestone
        2. MilestoneSubmission

    This matches the Phase 6.2 student submission service,
    which locks the milestone before creating another attempt.
    """

    target = (
        MilestoneSubmission.objects
        .filter(pk=submission_id)
        .values("milestone_id")
        .first()
    )

    if target is None:
        raise MilestoneSubmissionForGradingNotFoundError(
            "Milestone submission not found in your assigned students."
        )

    milestone = (
        Milestone.objects
        .select_for_update()
        .select_related("placement")
        .filter(
            pk=target["milestone_id"],
            placement__faculty_adviser=adviser,
        )
        .first()
    )

    if milestone is None:
        raise MilestoneSubmissionForGradingNotFoundError(
            "Milestone submission not found in your assigned students."
        )

    submission = (
        MilestoneSubmission.objects
        .select_for_update()
        .filter(
            pk=submission_id,
            milestone=milestone,
            submitted_by_id=milestone.placement.student_id,
        )
        .first()
    )

    if submission is None:
        raise MilestoneSubmissionForGradingNotFoundError(
            "Milestone submission not found in your assigned students."
        )

    return milestone, submission


# ============================================================
# 6. LATEST ATTEMPT VALIDATION
# ============================================================

def _ensure_latest_pending_attempt(
    *,
    milestone,
    submission,
):
    """
    Ensure that only the latest pending attempt may be graded.

    Older attempts cannot be graded after a newer attempt exists.
    """

    latest_submission = (
        MilestoneSubmission.objects
        .select_for_update()
        .filter(
            milestone=milestone,
            submitted_by=submission.submitted_by,
        )
        .order_by("-attempt_number")
        .first()
    )

    if latest_submission is None:
        raise MilestoneGradingConflictError(
            "No submission attempt is available for grading."
        )

    if latest_submission.pk != submission.pk:
        raise MilestoneGradingConflictError(
            "Only the latest submission attempt may be graded."
        )

    if submission.status != "pending":
        raise MilestoneGradingConflictError(
            "Only pending submissions may be graded."
        )


# ============================================================
# 7. FACULTY ADVISER GRADING OPERATION
# ============================================================

def grade_milestone_submission(
    *,
    adviser,
    submission_id,
    decision,
    feedback="",
    score=None,
    maximum_score=None,
):
    """
    Grade the latest pending submission for an academic milestone.

    Parameters
    ----------
    adviser:
        Authenticated Faculty Adviser.

    submission_id:
        ID of the MilestoneSubmission being graded.

    decision:
        approved, revision_requested, or rejected.

    feedback:
        Adviser comments.
        Required for revision requests and rejection.

    score:
        Optional numeric score awarded to the submission.

    maximum_score:
        Optional maximum possible score.

    Returns
    -------
    MilestoneSubmission:
        The updated submission record.

    Important
    ---------
    The operation is atomic:
        - Submission decision is updated.
        - Reviewer information is saved.
        - Approved milestone is marked completed.
        - Audit event is recorded.

    If any database operation fails, the grading transaction
    is rolled back.
    """

    _require_faculty_adviser(adviser)

    if (
        isinstance(submission_id, bool)
        or not isinstance(submission_id, int)
        or submission_id <= 0
    ):
        raise InvalidMilestoneGradeError(
            "A valid milestone submission ID is required."
        )

    (
        decision,
        feedback,
        normalized_score,
        normalized_maximum,
    ) = _validate_grading_input(
        decision=decision,
        feedback=feedback,
        score=score,
        maximum_score=maximum_score,
    )

    with transaction.atomic():

        milestone, submission = (
            _get_locked_adviser_submission(
                adviser=adviser,
                submission_id=submission_id,
            )
        )

        if milestone.status != "open":
            raise MilestoneGradingConflictError(
                "Only submissions belonging to open milestones "
                "may be graded."
            )

        _ensure_latest_pending_attempt(
            milestone=milestone,
            submission=submission,
        )

        previous_status = submission.status

        # ----------------------------------------------------
        # Save the grading decision.
        # ----------------------------------------------------

        submission.status = decision
        submission.reviewed_by = adviser
        submission.reviewed_at = timezone.now()
        submission.feedback = feedback
        submission.score = normalized_score
        submission.maximum_score = normalized_maximum

        submission.save(
            update_fields=[
                "status",
                "reviewed_by",
                "reviewed_at",
                "feedback",
                "score",
                "maximum_score",
            ]
        )

        # ----------------------------------------------------
        # An approved submission completes its milestone.
        # ----------------------------------------------------

        if decision == "approved":

            milestone.status = "completed"

            milestone.save(
                update_fields=["status"]
            )

        # ----------------------------------------------------
        # Record the sensitive grading action.
        # ----------------------------------------------------

        AuditLog.objects.create(
            actor=adviser,
            action="milestone_submission.graded",
            entity="MilestoneSubmission",
            object_id=str(submission.pk),
            details={
                "milestone_id": milestone.pk,
                "student_id": submission.submitted_by_id,
                "attempt_number": submission.attempt_number,
                "previous_status": previous_status,
                "decision": decision,
                "score": (
                    str(normalized_score)
                    if normalized_score is not None
                    else None
                ),
                "maximum_score": (
                    str(normalized_maximum)
                    if normalized_maximum is not None
                    else None
                ),
            },
        )

        return submission