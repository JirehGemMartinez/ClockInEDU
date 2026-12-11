"""
OJT MANAGER — FACULTY ADVISER ACADEMIC EVALUATION API

PHASE 6.5

Faculty Advisers create and maintain one academic evaluation per assigned
placement, then release the final academic OJT result when the evidence and
institution-configured rubric are complete.

Students can read only released academic evaluations belonging to their
own placement.
"""

import json

from django.db.models import Q
from django.http import JsonResponse
from django.views.decorators.http import (
    require_GET,
    require_POST,
    require_http_methods,
)

from .models import AuditLog, Evaluation, EvaluationCriterion

from .permissions import (
    has_permission,
    permission_required,
    role_required,
)

from .roles import (
    ROLE_FACULTY_ADVISER,
    ROLE_STUDENT,
    get_user_role,
)

from .services.academic_evaluation_service import (
    AcademicEvaluationConfigurationError,
    AcademicEvaluationConflictError,
    AcademicEvaluationNotFoundError,
    InvalidAcademicEvaluationError,
    UnauthorizedAcademicEvaluationAction,
    create_academic_evaluation,
    get_academic_evaluation_evidence,
    release_academic_grade,
    update_academic_evaluation,
)


# ============================================================
# 1. REQUEST AND RESPONSE HELPERS
# ============================================================

def _api_error(message, status):
    return JsonResponse(
        {
            "success": False,
            "detail": message,
        },
        status=status,
    )


def _read_request_data(request):
    """Accept JSON or standard form-encoded requests."""

    if request.content_type == "application/json":
        try:
            data = json.loads(request.body or b"{}")

        except (json.JSONDecodeError, UnicodeDecodeError):
            return None

        return data if isinstance(data, dict) else None

    return request.POST


def _handle_service_error(exc):

    if isinstance(exc, UnauthorizedAcademicEvaluationAction):
        return _api_error(str(exc), 403)

    if isinstance(exc, AcademicEvaluationNotFoundError):
        return _api_error(str(exc), 404)

    if isinstance(exc, InvalidAcademicEvaluationError):
        return _api_error(str(exc), 400)

    if isinstance(
        exc,
        (
            AcademicEvaluationConflictError,
            AcademicEvaluationConfigurationError,
        ),
    ):
        return _api_error(str(exc), 409)

    return _api_error(
        "The academic evaluation request could not be completed.",
        400,
    )


def _actor_type(request):
    """Identify an authorized Adviser or Student reader."""

    if not request.user.is_authenticated:
        return None

    role = get_user_role(request.user)

    if (
        role == ROLE_FACULTY_ADVISER
        and has_permission(
            request.user,
            "evaluation.final_grade",
        )
    ):
        return "adviser"

    if (
        role == ROLE_STUDENT
        and has_permission(
            request.user,
            "evaluation.view_own",
        )
    ):
        return "student"

    return None


# ============================================================
# 2. ACADEMIC EVALUATION SERIALIZATION
# ============================================================

def serialize_academic_evaluation(
    evaluation,
    *,
    include_internal_evidence=True,
):
    """Return evaluation details without exposing private file paths."""

    score_rows = list(
        evaluation.scores.select_related("criterion").all()
    )

    saved_scores = {
        row.criterion_id: row
        for row in score_rows
    }

    saved_ids = list(saved_scores)

    criteria = EvaluationCriterion.objects.filter(
        evaluator_role=ROLE_FACULTY_ADVISER,
    ).filter(
        # Retain inactive criteria already scored so historical evaluations
        # remain understandable after the institution retires a criterion.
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

    released_at = AuditLog.objects.filter(
        entity="Evaluation",
        object_id=str(evaluation.pk),
        action="academic_evaluation.grade_released",
    ).order_by(
        "-created_at"
    ).values_list(
        "created_at",
        flat=True,
    ).first()

    result = {
        "id": evaluation.pk,
        "evaluation_type": evaluation.evaluation_type,
        "status": evaluation.status,
        "placement_id": evaluation.placement_id,

        "student": {
            "id": evaluation.placement.student_id,
            "username": evaluation.placement.student.username,
        },

        "organization": evaluation.placement.organization.name,

        "industry_mentor": (
            evaluation.placement.industry_mentor.username
        ),

        "faculty_adviser": (
            evaluation.placement.faculty_adviser.username
        ),

        "evaluator": evaluation.evaluator.username,

        "comments": evaluation.comments,

        "final_grade_percent": (
            str(evaluation.final_grade)
            if evaluation.final_grade is not None
            else None
        ),

        "criteria": criterion_results,

        "created_at": evaluation.created_at.isoformat(),
        "updated_at": evaluation.updated_at.isoformat(),

        "released_at": (
            released_at.isoformat()
            if released_at else None
        ),
    }

    # Detailed workplace assessment notes and evidence diagnostics are
    # Adviser-only. The Student receives the released academic result,
    # rubric feedback, and release timestamp.
    if include_internal_evidence:
        result["evidence"] = get_academic_evaluation_evidence(
            evaluation.placement
        )

    return result


# ============================================================
# 3. AUTHORIZED EVALUATION QUERYSETS
# ============================================================

def _visible_queryset(actor_type, user):

    queryset = Evaluation.objects.filter(
        evaluation_type="academic",
    ).select_related(
        "placement",
        "placement__student",
        "placement__organization",
        "placement__industry_mentor",
        "placement__faculty_adviser",
        "evaluator",
    ).prefetch_related(
        "scores__criterion",
    )

    if actor_type == "adviser":
        return queryset.filter(
            evaluator=user,
            placement__faculty_adviser=user,
        )

    # Students can only view finalized academic evaluations
    # belonging to their own placement.
    return queryset.filter(
        placement__student=user,
        status="finalized",
    )


# ============================================================
# 4. LIST ACADEMIC EVALUATIONS
# ============================================================

@role_required(
    ROLE_FACULTY_ADVISER,
    ROLE_STUDENT,
)
@require_GET
def academic_evaluation_list_view(request):
    """
    GET /academic-evaluations/

    Faculty Adviser:
        Lists academic evaluations for assigned placements.

    Student:
        Lists only released academic evaluations belonging to them.
    """

    actor_type = _actor_type(request)

    if actor_type is None:
        return _api_error(
            "You are not authorized to view academic evaluations.",
            403,
        )

    evaluations = _visible_queryset(
        actor_type,
        request.user,
    ).order_by(
        "-updated_at",
        "-pk",
    )

    return JsonResponse({
        "success": True,
        "count": evaluations.count(),
        "results": [
            serialize_academic_evaluation(
                item,
                include_internal_evidence=(
                    actor_type == "adviser"
                ),
            )
            for item in evaluations
        ],
    })


# ============================================================
# 5. CREATE ACADEMIC EVALUATION DRAFT
# ============================================================

@role_required(ROLE_FACULTY_ADVISER)
@permission_required("evaluation.final_grade")
@require_POST
def academic_evaluation_create_view(request, record_id):
    """
    POST /placements/<placement_id>/academic-evaluations/

    Creates one academic evaluation draft for an assigned placement.
    """

    if (
        not request.user.is_authenticated
        or not has_permission(
            request.user,
            "evaluation.final_grade",
        )
    ):
        return _api_error(
            "Only an assigned Faculty Adviser may create an academic evaluation.",
            403,
        )

    data = _read_request_data(request)

    if data is None:
        return _api_error(
            "Invalid academic evaluation request data.",
            400,
        )

    if data or request.FILES:
        return _api_error(
            "Academic evaluation creation does not accept client-supplied fields.",
            400,
        )

    try:
        evaluation = create_academic_evaluation(
            adviser=request.user,
            placement_id=record_id,
        )

    except (
        UnauthorizedAcademicEvaluationAction,
        AcademicEvaluationNotFoundError,
        InvalidAcademicEvaluationError,
        AcademicEvaluationConflictError,
        AcademicEvaluationConfigurationError,
    ) as exc:
        return _handle_service_error(exc)

    evaluation = _visible_queryset(
        "adviser",
        request.user,
    ).get(pk=evaluation.pk)

    return JsonResponse(
        {
            "success": True,
            "message": "Academic evaluation draft created.",
            "result": serialize_academic_evaluation(evaluation),
        },
        status=201,
    )


# ============================================================
# 6. RETRIEVE OR UPDATE ACADEMIC EVALUATION
# ============================================================

@role_required(
    ROLE_FACULTY_ADVISER,
    ROLE_STUDENT,
)
@require_http_methods(["GET", "PATCH"])
def academic_evaluation_detail_view(request, record_id):
    """
    GET:
        Retrieve an academic evaluation.

    PATCH:
        Update comments and criterion scores while still a draft.
    """

    actor_type = _actor_type(request)

    if actor_type is None:
        return _api_error(
            "You are not authorized to access academic evaluations.",
            403,
        )

    # --------------------------------------------------------
    # PATCH — ADVISER DRAFT UPDATE
    # --------------------------------------------------------

    if request.method == "PATCH":

        if actor_type != "adviser":
            return _api_error(
                "Only the assigned Faculty Adviser may update this evaluation.",
                403,
            )

        data = _read_request_data(request)

        if data is None:
            return _api_error(
                "Invalid academic evaluation request data.",
                400,
            )

        unexpected = set(data) - {
            "comments",
            "scores",
        }

        if unexpected:
            return _api_error(
                "Unsupported academic evaluation field(s): "
                + ", ".join(sorted(unexpected)),
                400,
            )

        if request.FILES:
            return _api_error(
                "File uploads are not accepted by this endpoint.",
                400,
            )

        if not data:
            return _api_error(
                "Provide comments, scores, or both.",
                400,
            )

        try:
            evaluation = update_academic_evaluation(
                adviser=request.user,
                evaluation_id=record_id,

                comments=(
                    data.get("comments")
                    if "comments" in data
                    else None
                ),

                scores=(
                    data.get("scores")
                    if "scores" in data
                    else None
                ),
            )

        except (
            UnauthorizedAcademicEvaluationAction,
            AcademicEvaluationNotFoundError,
            InvalidAcademicEvaluationError,
            AcademicEvaluationConflictError,
            AcademicEvaluationConfigurationError,
        ) as exc:
            return _handle_service_error(exc)

        evaluation = _visible_queryset(
            "adviser",
            request.user,
        ).get(pk=evaluation.pk)

        return JsonResponse({
            "success": True,
            "message": "Academic evaluation draft updated.",
            "result": serialize_academic_evaluation(evaluation),
        })

    # --------------------------------------------------------
    # GET — ADVISER OR STUDENT READ
    # --------------------------------------------------------

    evaluation = _visible_queryset(
        actor_type,
        request.user,
    ).filter(
        pk=record_id,
    ).first()

    if evaluation is None:
        return _api_error(
            "Academic evaluation not found.",
            404,
        )

    return JsonResponse({
        "success": True,
        "result": serialize_academic_evaluation(
            evaluation,
            include_internal_evidence=(
                actor_type == "adviser"
            ),
        ),
    })


# ============================================================
# 7. FINAL GRADE RELEASE
# ============================================================

@role_required(ROLE_FACULTY_ADVISER)
@permission_required("evaluation.final_grade")
@require_POST
def academic_evaluation_release_view(request, record_id):
    """
    POST /academic-evaluations/<evaluation_id>/release/

    Finalizes the academic evaluation and makes the result
    available to the Student.
    """

    if (
        not request.user.is_authenticated
        or not has_permission(
            request.user,
            "evaluation.final_grade",
        )
    ):
        return _api_error(
            "Only the assigned Faculty Adviser may release the final academic grade.",
            403,
        )

    data = _read_request_data(request)

    if data is None:
        return _api_error(
            "Invalid grade release request data.",
            400,
        )

    # The backend calculates and controls the final grade.
    # The client cannot directly submit a final_grade value.
    if data or request.FILES:
        return _api_error(
            "Grade release does not accept client-supplied fields.",
            400,
        )

    try:
        evaluation = release_academic_grade(
            adviser=request.user,
            evaluation_id=record_id,
        )

    except (
        UnauthorizedAcademicEvaluationAction,
        AcademicEvaluationNotFoundError,
        InvalidAcademicEvaluationError,
        AcademicEvaluationConflictError,
        AcademicEvaluationConfigurationError,
    ) as exc:
        return _handle_service_error(exc)

    evaluation = _visible_queryset(
        "adviser",
        request.user,
    ).get(pk=evaluation.pk)

    return JsonResponse({
        "success": True,
        "message": "Final academic OJT grade released to the Student.",
        "result": serialize_academic_evaluation(evaluation),
    })