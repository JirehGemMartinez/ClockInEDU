
"""
OJT MANAGER — FACULTY MILESTONE GRADING API

PHASE 6.3

PURPOSE
-------
Expose the Faculty Adviser grading service through a protected API.

ENDPOINT
--------
POST /api/auth/milestone-submissions/<record_id>/grade/

PERMISSION
----------
Faculty Adviser with milestone.grade permission.
The Adviser must be assigned to the Student's placement.

REQUEST FIELDS
--------------
decision:
    approved | revision_requested | rejected

feedback:
    Optional for approval.
    Required for revision requests and rejection.

score:
    Optional numerical score.

maximum_score:
    Optional maximum score. Required when score is supplied.
"""

import json

from django.http import JsonResponse
from django.views.decorators.http import require_POST

from .permissions import (
    has_permission,
    permission_required,
    role_required,
)

from .roles import (
    ROLE_FACULTY_ADVISER,
    get_user_role,
)

from .services.milestone_grading_service import (
    grade_milestone_submission,

    UnauthorizedMilestoneGradingAction,
    MilestoneSubmissionForGradingNotFoundError,
    InvalidMilestoneGradeError,
    MilestoneGradingConflictError,
)


# ============================================================
# 1. REQUEST AND RESPONSE HELPERS
# ============================================================

def _api_error(message, status):
    """Return the project's consistent API error envelope."""

    return JsonResponse(
        {
            "success": False,
            "detail": message,
        },
        status=status,
    )


def _read_grading_data(request):
    """Accept JSON or standard form-encoded grading requests."""

    if request.content_type == "application/json":
        try:
            data = json.loads(request.body or b"{}")

        except (json.JSONDecodeError, UnicodeDecodeError):
            return None

        return data if isinstance(data, dict) else None

    return request.POST


def _serialize_graded_submission(submission):
    """
    Return safe grading details.

    Private document storage paths are never exposed.
    """

    return {
        "id": submission.pk,

        "milestone_id": submission.milestone_id,

        "milestone_title": submission.milestone.title,

        "placement_id": submission.milestone.placement_id,

        "student": submission.submitted_by.username,

        "attempt_number": submission.attempt_number,

        "status": submission.status,

        "feedback": submission.feedback,

        "score": (
            str(submission.score)
            if submission.score is not None
            else None
        ),

        "maximum_score": (
            str(submission.maximum_score)
            if submission.maximum_score is not None
            else None
        ),

        "reviewed_by": (
            submission.reviewed_by.username
            if submission.reviewed_by
            else None
        ),

        "reviewed_at": (
            submission.reviewed_at.isoformat()
            if submission.reviewed_at
            else None
        ),
    }


# ============================================================
# 2. FACULTY ADVISER GRADING ENDPOINT
# ============================================================

@role_required(ROLE_FACULTY_ADVISER)
@permission_required("milestone.grade")
@require_POST
def milestone_submission_grade_view(request, record_id):
    """
    POST /api/auth/milestone-submissions/<record_id>/grade/

    Only the Faculty Adviser assigned to the Student's placement
    may grade the submitted academic milestone.

    The client cannot supply:
        - Reviewer identity
        - Student identity
        - Milestone ownership
        - Submission status
        - Review timestamp

    These values are resolved and controlled by the backend.
    """

    # --------------------------------------------------------
    # 1. AUTHENTICATION
    # --------------------------------------------------------

    if not request.user.is_authenticated:
        return _api_error(
            "Authentication required.",
            401,
        )

    # --------------------------------------------------------
    # 2. ROLE AND PERMISSION VALIDATION
    # --------------------------------------------------------

    if (
        get_user_role(request.user) != ROLE_FACULTY_ADVISER
        or not has_permission(
            request.user,
            "milestone.grade",
        )
    ):
        return _api_error(
            "Only an assigned Faculty Adviser may grade this submission.",
            403,
        )

    # --------------------------------------------------------
    # 3. REQUEST VALIDATION
    # --------------------------------------------------------

    data = _read_grading_data(request)

    if data is None:
        return _api_error(
            "Invalid grading request data.",
            400,
        )

    allowed_fields = {
        "decision",
        "feedback",
        "score",
        "maximum_score",
    }

    unexpected_fields = set(data.keys()) - allowed_fields

    if unexpected_fields:
        return _api_error(
            "Unsupported grading field(s): "
            + ", ".join(sorted(unexpected_fields)),
            400,
        )

    if request.FILES:
        return _api_error(
            "File uploads are not accepted by the grading endpoint.",
            400,
        )

    # --------------------------------------------------------
    # 4. EXECUTE FACULTY GRADING SERVICE
    # --------------------------------------------------------

    try:
        submission = grade_milestone_submission(
            adviser=request.user,

            submission_id=record_id,

            decision=data.get("decision"),

            feedback=data.get(
                "feedback",
                "",
            ),

            score=data.get("score"),

            maximum_score=data.get("maximum_score"),
        )

    except UnauthorizedMilestoneGradingAction as exc:
        return _api_error(str(exc), 403)

    except MilestoneSubmissionForGradingNotFoundError as exc:
        return _api_error(str(exc), 404)

    except InvalidMilestoneGradeError as exc:
        return _api_error(str(exc), 400)

    except MilestoneGradingConflictError as exc:
        return _api_error(str(exc), 409)

    # --------------------------------------------------------
    # 5. RETURN THE GRADED SUBMISSION
    # --------------------------------------------------------

    return JsonResponse(
        {
            "success": True,
            "message": "Milestone submission graded successfully.",
            "result": _serialize_graded_submission(submission),
        },
        status=200,
    )
