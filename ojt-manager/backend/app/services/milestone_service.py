
"""
OJT MANAGER — MILESTONE MANAGEMENT SERVICE
PHASE 6.1

Purpose:
    Handle Faculty Adviser creation, updating and cancellation
    of academic OJT milestones.

Business authority:
    - Only Faculty Advisers manage academic milestones.
    - Advisers manage only their assigned internship placements.
    - Students can view milestones but cannot modify them.
    - Industry Mentors evaluate workplace performance, not milestones.
    - System Administrators manage the application, not academic requirements.

Milestone lifecycle:
    open -> cancelled

Completion and grading are handled in later Phase 6 subphases.
"""

from datetime import date, datetime

from django.db import transaction

from ..models import InternshipPlacement, Milestone
from ..roles import ROLE_FACULTY_ADVISER, get_user_role


# ============================================================
# 1. SERVICE EXCEPTIONS
# ============================================================

class MilestoneServiceError(Exception):
    """Base exception for milestone-management errors."""


class UnauthorizedMilestoneAction(MilestoneServiceError):
    """Raised when a user cannot perform a milestone operation."""


class MilestonePlacementNotFoundError(MilestoneServiceError):
    """Raised when a placement is missing or not assigned to the Adviser."""


class MilestoneNotFoundError(MilestoneServiceError):
    """Raised when a milestone is missing or outside the Adviser's scope."""


class InvalidMilestoneDataError(MilestoneServiceError):
    """Raised when milestone information is invalid."""


class MilestoneStateConflictError(MilestoneServiceError):
    """Raised when a milestone cannot be modified in its current state."""


# ============================================================
# 2. AUTHORIZATION
# ============================================================

def _require_adviser(adviser):
    """
    Ensure that the requesting user is an authenticated Faculty Adviser.

    The role is retrieved from UserProfile rather than trusting
    a role submitted by the client.
    """

    if (
        not adviser
        or not getattr(adviser, "is_authenticated", False)
        or get_user_role(adviser) != ROLE_FACULTY_ADVISER
    ):
        raise UnauthorizedMilestoneAction(
            "Only an authenticated Faculty Adviser may manage milestones."
        )


# ============================================================
# 3. INPUT VALIDATION
# ============================================================

def _validate_title(value):
    """Normalize and validate the milestone title."""

    if not isinstance(value, str):
        raise InvalidMilestoneDataError(
            "Milestone title must be text."
        )

    title = value.strip()

    if not title:
        raise InvalidMilestoneDataError(
            "Milestone title is required."
        )

    if len(title) > 150:
        raise InvalidMilestoneDataError(
            "Milestone title must not exceed 150 characters."
        )

    return title


def _validate_description(value):
    """Validate the optional milestone description."""

    if value is None:
        return ""

    if not isinstance(value, str):
        raise InvalidMilestoneDataError(
            "Milestone description must be text."
        )

    return value.strip()


def _validate_due_date(value):
    """
    Accept a date or None.

    datetime is explicitly rejected because it is a subclass
    of date but is not appropriate for this DateField.
    """

    if value is None:
        return None

    if isinstance(value, datetime) or not isinstance(value, date):
        raise InvalidMilestoneDataError(
            "Due date must be a valid calendar date."
        )

    return value


# ============================================================
# 4. PLACEMENT AND MILESTONE OWNERSHIP
# ============================================================

def _get_adviser_placement(adviser, placement_id):
    """
    Retrieve a placement only when it belongs to this Adviser.

    A missing placement and another Adviser's placement return
    the same error to avoid disclosing another student's records.
    """

    placement = (
        InternshipPlacement.objects
        .select_for_update()
        .filter(
            pk=placement_id,
            faculty_adviser=adviser,
        )
        .first()
    )

    if placement is None:
        raise MilestonePlacementNotFoundError(
            "Internship placement not found in your assigned students."
        )

    return placement


def _get_adviser_milestone(adviser, milestone_id):
    """Retrieve and lock a milestone within the Adviser's scope."""

    milestone = (
        Milestone.objects
        .select_for_update()
        .select_related(
            "placement",
            "placement__student",
        )
        .filter(
            pk=milestone_id,
            placement__faculty_adviser=adviser,
        )
        .first()
    )

    if milestone is None:
        raise MilestoneNotFoundError(
            "Milestone not found in your assigned students."
        )

    return milestone


# ============================================================
# 5. MILESTONE STATE VALIDATION
# ============================================================

def _ensure_editable(milestone):
    """
    Only open milestones without submissions can be changed.

    This prevents the Adviser from changing or cancelling an
    academic requirement after a Student has submitted work
    against it.
    """

    if milestone.status != "open":
        raise MilestoneStateConflictError(
            "Only open milestones can be modified."
        )

    if milestone.submissions.exists():
        raise MilestoneStateConflictError(
            "This milestone already has a student submission "
            "and can no longer be modified. Preserve the submitted "
            "requirement and use the review/revision workflow instead."
        )


# ============================================================
# 6. CREATE MILESTONE
# ============================================================

def create_milestone(
    *,
    adviser,
    placement_id,
    title,
    description="",
    due_date=None,
):
    """
    Create a milestone for an assigned internship placement.

    The created_by field is always the authenticated Adviser.
    It cannot be selected by the API client.
    """

    _require_adviser(adviser)

    if (
        isinstance(placement_id, bool)
        or not isinstance(placement_id, int)
        or placement_id <= 0
    ):
        raise InvalidMilestoneDataError(
            "A valid internship placement ID is required."
        )

    title = _validate_title(title)
    description = _validate_description(description)
    due_date = _validate_due_date(due_date)

    with transaction.atomic():

        placement = _get_adviser_placement(
            adviser,
            placement_id,
        )

        return Milestone.objects.create(
            placement=placement,
            created_by=adviser,
            title=title,
            description=description,
            due_date=due_date,
            status="open",
        )


# ============================================================
# 7. UPDATE MILESTONE
# ============================================================

def update_milestone(
    *,
    adviser,
    milestone_id,
    updates,
):
    """
    Update an existing open milestone.

    Editable fields:
        title
        description
        due_date

    Non-editable fields:
        placement
        created_by
        status
        created_at
    """

    _require_adviser(adviser)

    if not isinstance(updates, dict) or not updates:
        raise InvalidMilestoneDataError(
            "Provide at least one milestone field to update."
        )

    allowed_fields = {
        "title",
        "description",
        "due_date",
    }

    unsupported_fields = set(updates) - allowed_fields

    if unsupported_fields:
        names = ", ".join(sorted(unsupported_fields))

        raise InvalidMilestoneDataError(
            f"These milestone fields cannot be updated: {names}."
        )

    normalized = {}

    if "title" in updates:
        normalized["title"] = _validate_title(
            updates["title"]
        )

    if "description" in updates:
        normalized["description"] = _validate_description(
            updates["description"]
        )

    if "due_date" in updates:
        normalized["due_date"] = _validate_due_date(
            updates["due_date"]
        )

    with transaction.atomic():

        milestone = _get_adviser_milestone(
            adviser,
            milestone_id,
        )

        _ensure_editable(milestone)

        for field, value in normalized.items():
            setattr(milestone, field, value)

        milestone.save(
            update_fields=list(normalized.keys())
        )

        return milestone


# ============================================================
# 8. CANCEL MILESTONE
# ============================================================

def cancel_milestone(
    *,
    adviser,
    milestone_id,
):
    """
    Cancel an open milestone without deleting its record.

    Cancellation is a status transition, not a database deletion.
    Milestones with student submissions cannot be cancelled here.
    """

    _require_adviser(adviser)

    with transaction.atomic():

        milestone = _get_adviser_milestone(
            adviser,
            milestone_id,
        )

        _ensure_editable(milestone)

        milestone.status = "cancelled"

        milestone.save(
            update_fields=["status"]
        )

        return milestone
