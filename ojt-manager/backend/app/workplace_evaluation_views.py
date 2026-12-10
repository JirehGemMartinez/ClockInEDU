
"""
OJT MANAGER — INDUSTRY MENTOR WORKPLACE EVALUATION API

PHASE 6.4

PURPOSE
-------
Provide protected endpoints for an Industry Mentor to create, update, and
submit workplace evaluations, and for the assigned Faculty Adviser to view
submitted evaluations.

ENDPOINTS
---------
GET  /workplace-evaluations/
POST /placements/<placement_id>/workplace-evaluations/
GET  /workplace-evaluations/<evaluation_id>/
PATCH /workplace-evaluations/<evaluation_id>/
POST /workplace-evaluations/<evaluation_id>/submit/

ROLE BOUNDARIES
---------------
Industry Mentor:
    Manages only workplace evaluations for placements assigned to them.

Faculty Adviser:
    Reads submitted/finalized workplace evaluations for assigned placements.
    Does not edit the Mentor's evaluation in Phase 6.4.

Student and System Administrator:
    Cannot create, modify, submit, or access workplace evaluations here.
"""

import json

from django.db.models import Q
from django.http import JsonResponse
from django.utils.dateparse import parse_date
from django.views.decorators.http import (
    require_GET,
    require_POST,
    require_http_methods,
)

from .models import (
    Evaluation,
    EvaluationCriterion,
)

from .permissions import (
    has_permission,
    permission_required,
    role_required,
)

from .roles import (
    ROLE_FACULTY_ADVISER,
    ROLE_INDUSTRY_MENTOR,
    get_user_role,
)

from .services.workplace_evaluation_service import (
    create_workplace_evaluation,
    update_workplace_evaluation,
    submit_workplace_evaluation,

    UnauthorizedWorkplaceEvaluationAction,
    WorkplaceEvaluationPlacementNotFoundError,
    WorkplaceEvaluationNotFoundError,
    InvalidWorkplaceEvaluationError,
    WorkplaceEvaluationConflictError,
    WorkplaceEvaluationConfigurationError,
)


# ============================================================
# 1. COMMON API HELPERS
# ============================================================

def _api_error(message, status):
    """Return a consistent JSON error response."""

    return JsonResponse(
        {
            "success": False,
            "detail": message,
        },
        status=status,
    )


def _read_request_data(request):
    """Read JSON or form-encoded data and require an object/dictionary."""

    if request.content_type == "application/json":

        try:
            data = json.loads(request.body or b"{}")

        except (json.JSONDecodeError, UnicodeDecodeError):
            return None

        return data if isinstance(data, dict) else None

    return request.POST


def _parse_optional_date(value, field_name):
    """Parse an optional ISO date supplied by the client."""

    if value is None or value == "":
        return None

    if not isinstance(value, str):
        raise InvalidWorkplaceEvaluationError(
            f"{field_name} must use YYYY-MM-DD format."
        )

    parsed = parse_date(value)

    if parsed is None:
        raise InvalidWorkplaceEvaluationError(
            f"{field_name} must be a valid date in YYYY-MM-DD format."
        )

    return parsed


def _handle_service_error(exc):
    """Map a service exception into the expected HTTP response."""

    if isinstance(
        exc,
        UnauthorizedWorkplaceEvaluationAction,
    ):
        return _api_error(str(exc), 403)

    if isinstance(
        exc,
        (
            WorkplaceEvaluationPlacementNotFoundError,
            WorkplaceEvaluationNotFoundError,
        ),
    ):
        return _api_error(str(exc), 404)

    if isinstance(exc, InvalidWorkplaceEvaluationError):
        return _api_error(str(exc), 400)

    if isinstance(
        exc,
        (
            WorkplaceEvaluationConflictError,
            WorkplaceEvaluationConfigurationError,
        ),
    ):
        return _api_error(str(exc), 409)

    return _api_error(
        "The workplace evaluation request could not be completed.",
        400,
    )


def _authorize_reader(request):
    """Authorize a Mentor owner or an assigned Faculty Adviser reader."""

    if not request.user.is_authenticated:
        return None, _api_error(
            "Authentication required.",
            401,
        )

    role = get_user_role(request.user)

    if (
        role == ROLE_INDUSTRY_MENTOR
        and has_permission(
            request.user,
            "evaluation.mentor_submit",
        )
    ):
        return "mentor", None

    if (
        role == ROLE_FACULTY_ADVISER
        and has_permission(
            request.user,
            "evaluation.view_advised",
        )
    ):
        return "adviser", None

    return None, _api_error(
        "You are not authorized to access workplace evaluations.",
        403,
    )


# ============================================================
# 2. WORKPLACE EVALUATION SERIALIZATION
# ============================================================

def serialize_workplace_evaluation(evaluation):
    """
    Return the evaluation, configured criteria, and saved scores.

    The workplace overall score is explicitly labelled as a percentage.
    It is not the final academic OJT grade assigned in Phase 6.5.
    """

    score_rows = list(
        evaluation.scores.select_related("criterion").all()
    )

    saved_scores = {
        row.criterion_id: row
        for row in score_rows
    }

    saved_ids = list(saved_scores.keys())

    criteria = EvaluationCriterion.objects.filter(
        evaluator_role=ROLE_INDUSTRY_MENTOR,
    ).filter(
        Q(is_active=True) | Q(pk__in=saved_ids)
    ).order_by("pk")

    criterion_results = []

    for criterion in criteria:

        saved = saved_scores.get(criterion.pk)

        criterion_results.append({
            "id": criterion.pk,
            "name": criterion.name,
            "description": criterion.description,
            "weight": str(criterion.weight),
            "maximum_score": str(criterion.maximum_score),
            "is_active": criterion.is_active,
            "score": (
                str(saved.score)
                if saved is not None
                else None
            ),
            "remarks": (
                saved.remarks
                if saved is not None
                else ""
            ),
        })

    return {
        "id": evaluation.pk,
        "evaluation_type": evaluation.evaluation_type,
        "status": evaluation.status,

        # ----------------------------------------------------
        # PLACEMENT AND STAKEHOLDER INFORMATION
        # ----------------------------------------------------

        "placement_id": evaluation.placement_id,

        "student": {
            "id": evaluation.placement.student_id,
            "username": evaluation.placement.student.username,
        },

        "organization": evaluation.placement.organization.name,

        "industry_mentor": evaluation.evaluator.username,

        "faculty_adviser": (
            evaluation.placement.faculty_adviser.username
        ),

        # ----------------------------------------------------
        # EVALUATION PERIOD AND COMMENTS
        # ----------------------------------------------------

        "period_start": (
            evaluation.period_start.isoformat()
            if evaluation.period_start else None
        ),

        "period_end": (
            evaluation.period_end.isoformat()
            if evaluation.period_end else None
        ),

        "comments": evaluation.comments,

        # ----------------------------------------------------
        # WORKPLACE RESULT
        # ----------------------------------------------------

        "overall_score_percent": (
            str(evaluation.final_grade)
            if evaluation.final_grade is not None
            else None
        ),

        "criteria": criterion_results,

        # ----------------------------------------------------
        # RECORD TIMESTAMPS
        # ----------------------------------------------------

        "created_at": evaluation.created_at.isoformat(),
        "updated_at": evaluation.updated_at.isoformat(),
    }


def _visible_evaluation_queryset(actor_type, user):
    """Return only the workplace evaluations visible to this actor."""

    queryset = Evaluation.objects.filter(
        evaluation_type="workplace",
    ).select_related(
        "placement",
        "placement__student",
        "placement__organization",
        "placement__faculty_adviser",
        "evaluator",
    ).prefetch_related(
        "scores__criterion",
    )

    if actor_type == "mentor":
        return queryset.filter(
            evaluator=user,
            placement__industry_mentor=user,
        )

    # Faculty Advisers can see only evaluations formally submitted
    # by the Mentor. Drafts remain private to their creator.
    return queryset.filter(
        placement__faculty_adviser=user,
        status__in=["submitted", "finalized"],
    )


# ============================================================
# 3. LIST WORKPLACE EVALUATIONS
# ============================================================

@role_required(
    ROLE_INDUSTRY_MENTOR,
    ROLE_FACULTY_ADVISER,
)
@require_GET
def workplace_evaluation_list_view(request):
    """
    GET /workplace-evaluations/

    Industry Mentor:
        Lists evaluations they created for assigned placements.

    Faculty Adviser:
        Lists submitted/finalized evaluations for assigned placements.
    """

    actor_type, error = _authorize_reader(request)

    if error:
        return error

    evaluations = _visible_evaluation_queryset(
        actor_type,
        request.user,
    ).order_by("-created_at", "-pk")

    return JsonResponse({
        "success": True,
        "count": evaluations.count(),
        "results": [
            serialize_workplace_evaluation(item)
            for item in evaluations
        ],
    })


# ============================================================
# 4. CREATE A WORKPLACE EVALUATION DRAFT
# ============================================================

@role_required(ROLE_INDUSTRY_MENTOR)
@permission_required("evaluation.mentor_submit")
@require_POST
def workplace_evaluation_create_view(request, record_id):
    """
    POST /placements/<placement_id>/workplace-evaluations/

    Creates a draft for the assigned Mentor and placement.

    Optional period_start and period_end must be supplied together.
    """

    if not request.user.is_authenticated:
        return _api_error("Authentication required.", 401)

    if (
        get_user_role(request.user) != ROLE_INDUSTRY_MENTOR
        or not has_permission(
            request.user,
            "evaluation.mentor_submit",
        )
    ):
        return _api_error(
            "Only an assigned Industry Mentor may create a workplace evaluation.",
            403,
        )

    data = _read_request_data(request)

    if data is None:
        return _api_error("Invalid request data.", 400)

    allowed_fields = {
        "period_start",
        "period_end",
    }

    unexpected = set(data.keys()) - allowed_fields

    if unexpected:
        return _api_error(
            "Unsupported evaluation field(s): "
            + ", ".join(sorted(unexpected)),
            400,
        )

    try:
        period_start = _parse_optional_date(
            data.get("period_start"),
            "period_start",
        )

        period_end = _parse_optional_date(
            data.get("period_end"),
            "period_end",
        )

        evaluation = create_workplace_evaluation(
            mentor=request.user,
            placement_id=record_id,
            period_start=period_start,
            period_end=period_end,
        )

    except (
        UnauthorizedWorkplaceEvaluationAction,
        WorkplaceEvaluationPlacementNotFoundError,
        WorkplaceEvaluationNotFoundError,
        InvalidWorkplaceEvaluationError,
        WorkplaceEvaluationConflictError,
        WorkplaceEvaluationConfigurationError,
    ) as exc:
        return _handle_service_error(exc)

    evaluation = _visible_evaluation_queryset(
        "mentor",
        request.user,
    ).get(pk=evaluation.pk)

    return JsonResponse(
        {
            "success": True,
            "message": "Workplace evaluation draft created successfully.",
            "result": serialize_workplace_evaluation(evaluation),
        },
        status=201,
    )


# ============================================================
# 5. RETRIEVE OR UPDATE A WORKPLACE EVALUATION
# ============================================================

@role_required(
    ROLE_INDUSTRY_MENTOR,
    ROLE_FACULTY_ADVISER,
)
@require_http_methods(["GET", "PATCH"])
def workplace_evaluation_detail_view(request, record_id):
    """
    GET /workplace-evaluations/<evaluation_id>/

    PATCH /workplace-evaluations/<evaluation_id>/

    Mentor:
        Reads their own evaluations and edits their own drafts.

    Faculty Adviser:
        Reads only submitted/finalized evaluations for assigned placements.
    """

    if request.method == "PATCH":
        return workplace_evaluation_update_view(
            request,
            record_id,
        )

    actor_type, error = _authorize_reader(request)

    if error:
        return error

    evaluation = _visible_evaluation_queryset(
        actor_type,
        request.user,
    ).filter(pk=record_id).first()

    if evaluation is None:
        return _api_error(
            "Workplace evaluation not found.",
            404,
        )

    return JsonResponse({
        "success": True,
        "result": serialize_workplace_evaluation(evaluation),
    })


# ============================================================
# 6. UPDATE A WORKPLACE EVALUATION DRAFT
# ============================================================

@role_required(ROLE_INDUSTRY_MENTOR)
@permission_required("evaluation.mentor_submit")
@require_http_methods(["PATCH"])
def workplace_evaluation_update_view(request, record_id):
    """
    PATCH /workplace-evaluations/<evaluation_id>/

    Editable fields:
        comments:
            Overall Mentor feedback.

        scores:
            List of criterion_id, score, and optional remarks.

    Only draft evaluations can be changed.
    """

    if not request.user.is_authenticated:
        return _api_error("Authentication required.", 401)

    if (
        get_user_role(request.user) != ROLE_INDUSTRY_MENTOR
        or not has_permission(
            request.user,
            "evaluation.mentor_submit",
        )
    ):
        return _api_error(
            "Only the assigned Industry Mentor may update this workplace evaluation.",
            403,
        )

    data = _read_request_data(request)

    if data is None:
        return _api_error("Invalid request data.", 400)

    allowed_fields = {
        "comments",
        "scores",
    }

    unexpected = set(data.keys()) - allowed_fields

    if unexpected:
        return _api_error(
            "Unsupported evaluation field(s): "
            + ", ".join(sorted(unexpected)),
            400,
        )

    if not data:
        return _api_error(
            "Provide evaluation comments, criterion scores, or both.",
            400,
        )

    try:
        evaluation = update_workplace_evaluation(
            mentor=request.user,
            evaluation_id=record_id,
            comments=(
                data.get("comments")
                if "comments" in data else None
            ),
            scores=(
                data.get("scores")
                if "scores" in data else None
            ),
        )

    except (
        UnauthorizedWorkplaceEvaluationAction,
        WorkplaceEvaluationPlacementNotFoundError,
        WorkplaceEvaluationNotFoundError,
        InvalidWorkplaceEvaluationError,
        WorkplaceEvaluationConflictError,
        WorkplaceEvaluationConfigurationError,
    ) as exc:
        return _handle_service_error(exc)

    evaluation = _visible_evaluation_queryset(
        "mentor",
        request.user,
    ).get(pk=evaluation.pk)

    return JsonResponse({
        "success": True,
        "message": "Workplace evaluation draft updated successfully.",
        "result": serialize_workplace_evaluation(evaluation),
    })


# ============================================================
# 7. SUBMIT WORKPLACE EVALUATION TO THE FACULTY ADVISER
# ============================================================

@role_required(ROLE_INDUSTRY_MENTOR)
@permission_required("evaluation.mentor_submit")
@require_POST
def workplace_evaluation_submit_view(request, record_id):
    """
    POST /workplace-evaluations/<evaluation_id>/submit/

    Validates the configured rubric, records the weighted workplace score,
    and makes the submitted evaluation available to the assigned Adviser.
    """

    if not request.user.is_authenticated:
        return _api_error("Authentication required.", 401)

    if (
        get_user_role(request.user) != ROLE_INDUSTRY_MENTOR
        or not has_permission(
            request.user,
            "evaluation.mentor_submit",
        )
    ):
        return _api_error(
            "Only the assigned Industry Mentor may submit this evaluation.",
            403,
        )

    data = _read_request_data(request)

    if data is None:
        return _api_error("Invalid request data.", 400)

    if data:
        return _api_error(
            "The submit endpoint does not accept additional fields.",
            400,
        )

    try:
        evaluation = submit_workplace_evaluation(
            mentor=request.user,
            evaluation_id=record_id,
        )

    except (
        UnauthorizedWorkplaceEvaluationAction,
        WorkplaceEvaluationPlacementNotFoundError,
        WorkplaceEvaluationNotFoundError,
        InvalidWorkplaceEvaluationError,
        WorkplaceEvaluationConflictError,
        WorkplaceEvaluationConfigurationError,
    ) as exc:
        return _handle_service_error(exc)

    evaluation = _visible_evaluation_queryset(
        "mentor",
        request.user,
    ).get(pk=evaluation.pk)

    return JsonResponse({
        "success": True,
        "message": (
            "Workplace evaluation submitted to the assigned Faculty Adviser."
        ),
        "result": serialize_workplace_evaluation(evaluation),
    })
