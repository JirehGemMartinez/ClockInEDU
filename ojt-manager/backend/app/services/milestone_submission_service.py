
"""
OJT MANAGER — MILESTONE SUBMISSION SERVICE

PHASE 6.2

PURPOSE
-------
Handle Student milestone submissions and resubmissions.

STAKEHOLDER AUTHORITY
---------------------
Student:
    May submit evidence for milestones belonging to their placement.

Faculty Adviser:
    Defines milestones. Grading and revision decisions are handled
    in Phase 6.3.

Industry Mentor:
    Does not approve academic milestone submissions.

System Administrator:
    Does not manage academic milestone submissions.

SUBMISSION LIFECYCLE
--------------------
First attempt:
    pending

After Faculty Adviser review in Phase 6.3:
    approved
    rejected
    revision_requested

When revision is requested:
    Student creates a NEW submission attempt.

IMPORTANT
---------
Previous submission records and documents are preserved.

This module contains business logic only.
HTTP requests are handled by app/views.py.
"""

import logging
import re

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from ..models import Milestone, MilestoneSubmission
from ..roles import ROLE_STUDENT, get_user_role
from ..validators import validate_milestone_document


logger = logging.getLogger(__name__)


# ============================================================
# 1. SERVICE EXCEPTIONS
# ============================================================

class MilestoneSubmissionServiceError(Exception):
    """Base exception for milestone submission operations."""


class UnauthorizedMilestoneSubmissionAction(
    MilestoneSubmissionServiceError
):
    """Raised when the user is not permitted to submit a milestone."""


class MilestoneForSubmissionNotFoundError(
    MilestoneSubmissionServiceError
):
    """Raised when the milestone is not owned by the Student."""


class InvalidMilestoneSubmissionError(
    MilestoneSubmissionServiceError
):
    """Raised when submission information is invalid."""


class MilestoneSubmissionConflictError(
    MilestoneSubmissionServiceError
):
    """Raised when a submission or resubmission is not permitted."""


# ============================================================
# 2. STUDENT AUTHORIZATION
# ============================================================

def _require_student(student):
    """Verify that the requesting account is an authenticated Student."""

    if (
        not student
        or not getattr(student, "is_authenticated", False)
        or get_user_role(student) != ROLE_STUDENT
    ):
        raise UnauthorizedMilestoneSubmissionAction(
            "Only an authenticated Student Trainee may submit milestones."
        )


# ============================================================
# 3. INPUT VALIDATION
# ============================================================

def _validate_submission_notes(value):
    """Normalize and validate optional submission notes."""

    if value is None:
        return ""

    if not isinstance(value, str):
        raise InvalidMilestoneSubmissionError(
            "Submission notes must be text."
        )

    return value.strip()


def _get_original_filename(uploaded_file):
    """
    Preserve a safe display filename.

    The original filename is not used as the physical storage path.
    """

    if uploaded_file is None:
        return ""

    filename = str(
        getattr(uploaded_file, "name", "")
    )

    # Normalize both Windows and Unix path separators.
    filename = filename.replace("\\", "/")
    filename = filename.rsplit("/", 1)[-1]

    # Remove control characters and line breaks.
    filename = re.sub(
        r"[\x00-\x1f\x7f]",
        "",
        filename,
    )

    return filename[:255] or "milestone-submission"


def _validate_submission_evidence(document, notes):
    """Require at least one form of submission evidence."""

    if document is None and not notes:
        raise InvalidMilestoneSubmissionError(
            "Provide a submission document, submission notes, or both."
        )

    if document is not None:
        try:
            validate_milestone_document(document)

        except ValidationError as exc:
            raise InvalidMilestoneSubmissionError(
                " ".join(exc.messages)
            ) from exc


# ============================================================
# 4. FAILED UPLOAD CLEANUP
# ============================================================

def _cleanup_failed_submission_upload(submission):
    """
    Remove a newly stored document if its database operation fails.

    Database rollback does not automatically remove filesystem files.
    This helper prevents orphaned milestone documents.

    It only deletes files inside the expected milestone directory.
    """

    if submission is None:
        return

    document = submission.document
    filename = getattr(document, "name", None)

    if not filename:
        return

    if not filename.startswith("milestone_submissions/"):
        return

    try:
        document.storage.delete(filename)

    except Exception:
        logger.exception(
            "Could not clean up failed milestone upload: %s",
            filename,
        )


# ============================================================
# 5. STUDENT MILESTONE LOOKUP
# ============================================================

def _get_student_milestone(student, milestone_id):
    """
    Lock and retrieve only milestones belonging to the Student.

    The student cannot provide a different placement_id or
    submitted_by value to change submission ownership.
    """

    milestone = (
        Milestone.objects
        .select_for_update()
        .select_related("placement", "placement__student")
        .filter(
            pk=milestone_id,
            placement__student=student,
        )
        .first()
    )

    if milestone is None:
        raise MilestoneForSubmissionNotFoundError(
            "Milestone not found in your assigned internship placement."
        )

    return milestone


# ============================================================
# 6. PREVIOUS SUBMISSION AND REVISION VALIDATION
# ============================================================

def _get_next_attempt(student, milestone):
    """
    Determine the next valid submission attempt.

    Rules:
        No previous submission:
            Attempt 1 is allowed.

        Previous status = revision_requested:
            Create the next attempt.

        Previous status = pending:
            Reject duplicate submission.

        Previous status = approved:
            Reject additional submission.

        Previous status = rejected:
            Reject additional submission.

    Only a formal revision request permits resubmission.
    """

    latest_submission = (
        MilestoneSubmission.objects
        .select_for_update()
        .filter(
            milestone=milestone,
            submitted_by=student,
        )
        .order_by("-attempt_number")
        .first()
    )

    if latest_submission is None:
        return 1, None

    if latest_submission.status != "revision_requested":

        raise MilestoneSubmissionConflictError(
            "A new submission is not permitted in the current state. "
            "The previous submission must receive a revision request "
            "from the Faculty Adviser."
        )

    return (
        latest_submission.attempt_number + 1,
        latest_submission,
    )


# ============================================================
# 7. STUDENT MILESTONE SUBMISSION
# ============================================================

def submit_milestone_submission(
    *,
    student,
    milestone_id,
    document=None,
    submission_notes="",
):
    """
    Submit a milestone requirement.

    Parameters:
        student:
            Authenticated Student Trainee.

        milestone_id:
            ID of the milestone being completed.

        document:
            Optional uploaded document.

        submission_notes:
            Optional explanation or accomplishment notes.

    Returns:
        Newly created MilestoneSubmission record.

    The submission is always created with pending status.
    Its attempt number is generated by the backend.
    """

    _require_student(student)

    if (
        isinstance(milestone_id, bool)
        or not isinstance(milestone_id, int)
        or milestone_id <= 0
    ):
        raise InvalidMilestoneSubmissionError(
            "A valid milestone ID is required."
        )

    notes = _validate_submission_notes(
        submission_notes
    )

    _validate_submission_evidence(
        document,
        notes,
    )

    original_filename = _get_original_filename(
        document
    )

    file_size = (
        getattr(document, "size", 0)
        if document is not None
        else 0
    )

    submission = None

    try:

        with transaction.atomic():

            # Lock the milestone so simultaneous submissions cannot
            # independently calculate the same attempt number.
            milestone = _get_student_milestone(
                student,
                milestone_id,
            )

            if milestone.status != "open":
                raise MilestoneSubmissionConflictError(
                    "This milestone is not accepting submissions."
                )

            attempt_number, previous_submission = (
                _get_next_attempt(
                    student,
                    milestone,
                )
            )

            submission = MilestoneSubmission(
                milestone=milestone,
                submitted_by=student,
                previous_submission=previous_submission,

                document=document,
                original_filename=original_filename,
                file_size_bytes=file_size,

                submission_notes=notes,

                attempt_number=attempt_number,
                status="pending",
            )

            # The document is stored privately through the model's
            # configured FileField storage backend.
            submission.save()

            return submission

    except IntegrityError as exc:

        _cleanup_failed_submission_upload(
            submission
        )

        raise MilestoneSubmissionConflictError(
            "The submission attempt conflicts with an existing record. "
            "Refresh the milestone and check its latest submission."
        ) from exc

    except Exception:

        _cleanup_failed_submission_upload(
            submission
        )

        raise
