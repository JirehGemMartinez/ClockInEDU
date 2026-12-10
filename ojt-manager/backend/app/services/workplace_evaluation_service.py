
"""
OJT MANAGER — INDUSTRY MENTOR WORKPLACE EVALUATION SERVICE

PHASE 6.4

PURPOSE
-------
Manage the Industry Mentor's assessment of a Student's actual workplace
performance and submit the completed evaluation to the assigned Faculty
Adviser.

STAKEHOLDER AUTHORITY
---------------------
Industry Mentor:
    Creates, edits, scores, and submits workplace evaluations for placements
    assigned to that Mentor.

Faculty Adviser:
    May view submitted workplace evaluations for assigned placements.
    Academic review and final grading are handled in Phase 6.5.

Student Trainee:
    Does not create or modify workplace evaluations.

System Administrator:
    Does not perform workplace evaluations.

WORKFLOW
--------
Draft -> Submitted

Only a draft can be edited. Submission requires an overall comment and a
score for every active Industry Mentor criterion. A submitted evaluation is
immutable to the Mentor and becomes available to the assigned Faculty Adviser.

SCORING
-------
The overall workplace score is a weighted percentage calculated using the
active EvaluationCriterion records configured for evaluator_role='industry_mentor':

    sum((criterion score / criterion maximum) * criterion weight)
    ---------------------------------------------------------------- * 100
                     sum(criterion weights)

The configured criterion weights and maximum scores are used as-is.
This service does not create or assume institutional criteria or weights.

The result is stored in Evaluation.final_grade as the workplace evaluation's
overall score. It is NOT the Student's final academic OJT grade.

DATA INTEGRITY
--------------
- The assigned Mentor is resolved from InternshipPlacement.
- Only workplace Evaluation records are managed by this service.
- Criteria must be active and configured for Industry Mentors.
- Scores must be between zero and the criterion's configured maximum.
- Evaluation and audit changes are written transactionally.

This module contains business logic only.
HTTP handling belongs in app/workplace_evaluation_views.py.
"""

from datetime import date, datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from django.db import transaction

from ..models import (
    AuditLog,
    Evaluation,
    EvaluationCriterion,
    EvaluationScore,
    InternshipPlacement,
)

from ..roles import (
    ROLE_INDUSTRY_MENTOR,
    get_user_role,
)


# ============================================================
# 1. SERVICE EXCEPTIONS
# ============================================================

class WorkplaceEvaluationServiceError(Exception):
    """Base exception for workplace evaluation operations."""


class UnauthorizedWorkplaceEvaluationAction(
    WorkplaceEvaluationServiceError
):
    """Raised when the caller is not an authorized Industry Mentor."""


class WorkplaceEvaluationPlacementNotFoundError(
    WorkplaceEvaluationServiceError
):
    """Raised when a placement is not assigned to the requesting Mentor."""


class WorkplaceEvaluationNotFoundError(
    WorkplaceEvaluationServiceError
):
    """Raised when an evaluation is outside the requesting Mentor's scope."""


class InvalidWorkplaceEvaluationError(
    WorkplaceEvaluationServiceError
):
    """Raised when evaluation input fails business validation."""


class WorkplaceEvaluationConflictError(
    WorkplaceEvaluationServiceError
):
    """Raised when an evaluation cannot be changed in its current state."""


class WorkplaceEvaluationConfigurationError(
    WorkplaceEvaluationServiceError
):
    """Raised when no usable Mentor evaluation rubric is configured."""


# ============================================================
# 2. INDUSTRY MENTOR AUTHORIZATION
# ============================================================

def _require_mentor(mentor):
    """Require an authenticated account with the Industry Mentor role."""

    if (
        not mentor
        or not getattr(mentor, "is_authenticated", False)
        or get_user_role(mentor) != ROLE_INDUSTRY_MENTOR
    ):
        raise UnauthorizedWorkplaceEvaluationAction(
            "Only an authenticated Industry Mentor may manage workplace evaluations."
        )


# ============================================================
# 3. INPUT NORMALIZATION
# ============================================================

def _parse_positive_id(value, field_name):
    """Accept a positive integer identifier and reject invalid IDs."""

    if isinstance(value, bool):
        raise InvalidWorkplaceEvaluationError(
            f"{field_name} must be a valid positive integer."
        )

    try:
        result = int(value)
    except (TypeError, ValueError) as exc:
        raise InvalidWorkplaceEvaluationError(
            f"{field_name} must be a valid positive integer."
        ) from exc

    if result <= 0 or str(result) != str(value).strip():
        raise InvalidWorkplaceEvaluationError(
            f"{field_name} must be a valid positive integer."
        )

    return result


def _normalize_period_date(value, field_name):
    """Accept date or None; reject strings and datetime objects."""

    if value is None:
        return None

    if isinstance(value, datetime) or not isinstance(value, date):
        raise InvalidWorkplaceEvaluationError(
            f"{field_name} must be a valid calendar date."
        )

    return value


def _validate_period(period_start, period_end):
    """Require both period boundaries together and ensure chronological order."""

    period_start = _normalize_period_date(
        period_start,
        "period_start",
    )
    period_end = _normalize_period_date(
        period_end,
        "period_end",
    )

    if (period_start is None) != (period_end is None):
        raise InvalidWorkplaceEvaluationError(
            "period_start and period_end must be supplied together."
        )

    if period_start and period_end and period_start > period_end:
        raise InvalidWorkplaceEvaluationError(
            "period_start cannot be later than period_end."
        )

    return period_start, period_end


def _parse_score(value, field_name="score"):
    """Convert a score to Decimal using the EvaluationScore field precision."""

    if isinstance(value, bool) or value is None:
        raise InvalidWorkplaceEvaluationError(
            f"{field_name} must be a valid number."
        )

    try:
        result = Decimal(str(value).strip())

    except (InvalidOperation, TypeError, ValueError) as exc:
        raise InvalidWorkplaceEvaluationError(
            f"{field_name} must be a valid number."
        ) from exc

    if not result.is_finite():
        raise InvalidWorkplaceEvaluationError(
            f"{field_name} must be a finite number."
        )

    _, digits, exponent = result.as_tuple()

    decimal_places = max(-exponent, 0)
    integer_digits = max(len(digits) + exponent, 0)

    # EvaluationScore.score:
    # DecimalField(max_digits=5, decimal_places=2)
    if (
        decimal_places > 2
        or integer_digits > 3
        or len(digits) > 5
    ):
        raise InvalidWorkplaceEvaluationError(
            f"{field_name} supports up to three integer digits "
            "and two decimal places."
        )

    return result


def _validate_comments(value, *, required=False):
    """Normalize overall Mentor comments and optionally require text."""

    if value is None:
        value = ""

    if not isinstance(value, str):
        raise InvalidWorkplaceEvaluationError(
            "Evaluation comments must be text."
        )

    value = value.strip()

    if required and not value:
        raise InvalidWorkplaceEvaluationError(
            "Overall evaluation comments are required before submission."
        )

    return value


def _get_active_mentor_criteria():
    """Return active criteria configured specifically for Industry Mentors."""

    criteria = list(
        EvaluationCriterion.objects.filter(
            evaluator_role=ROLE_INDUSTRY_MENTOR,
            is_active=True,
        ).order_by("pk")
    )

    if not criteria:
        raise WorkplaceEvaluationConfigurationError(
            "No active Industry Mentor evaluation criteria are configured. "
            "Configure the institution's workplace rubric before creating an evaluation."
        )

    for criterion in criteria:

        if criterion.weight <= Decimal("0"):
            raise WorkplaceEvaluationConfigurationError(
                f"The configured weight for '{criterion.name}' must be greater than zero."
            )

        if criterion.maximum_score <= Decimal("0"):
            raise WorkplaceEvaluationConfigurationError(
                f"The maximum score for '{criterion.name}' must be greater than zero."
            )

    return criteria


# ============================================================
# 4. ASSIGNED PLACEMENT AND EVALUATION LOOKUP
# ============================================================

def _get_mentor_placement(mentor, placement_id, *, lock=False):
    """Resolve a placement only when the requesting Mentor is assigned."""

    queryset = InternshipPlacement.objects.select_related(
        "student",
        "organization",
        "industry_mentor",
        "faculty_adviser",
    )

    if lock:
        queryset = queryset.select_for_update()

    placement = queryset.filter(
        pk=placement_id,
        industry_mentor=mentor,
    ).first()

    if placement is None:
        raise WorkplaceEvaluationPlacementNotFoundError(
            "Internship placement not found in your assigned students."
        )

    if placement.status not in {
        "active",
        "completed",
        "terminated",
    }:
        raise WorkplaceEvaluationConflictError(
            "Workplace evaluation is available only for an active, "
            "completed, or terminated placement."
        )

    return placement


def _get_mentor_evaluation(mentor, evaluation_id, *, lock=False):
    """Retrieve only a workplace evaluation created by the assigned Mentor."""

    queryset = Evaluation.objects.select_related(
        "placement",
        "placement__student",
        "placement__organization",
        "evaluator",
    )

    if lock:
        queryset = queryset.select_for_update()

    evaluation = queryset.filter(
        pk=evaluation_id,
        evaluation_type="workplace",
        evaluator=mentor,
        placement__industry_mentor=mentor,
    ).first()

    if evaluation is None:
        raise WorkplaceEvaluationNotFoundError(
            "Workplace evaluation not found in your assigned placements."
        )

    return evaluation


def _ensure_draft(evaluation):
    """Prevent editing or resubmitting evaluations that are no longer drafts."""

    if evaluation.status != "draft":
        raise WorkplaceEvaluationConflictError(
            "Only draft workplace evaluations may be modified or submitted."
        )


# ============================================================
# 5. CREATE WORKPLACE EVALUATION
# ============================================================

def create_workplace_evaluation(
    *,
    mentor,
    placement_id,
    period_start=None,
    period_end=None,
):
    """Create one draft workplace evaluation for an assigned placement/period."""

    _require_mentor(mentor)

    placement_id = _parse_positive_id(
        placement_id,
        "placement_id",
    )

    period_start, period_end = _validate_period(
        period_start,
        period_end,
    )

    with transaction.atomic():

        placement = _get_mentor_placement(
            mentor,
            placement_id,
            lock=True,
        )

        # The rubric is institution-configured.
        # No default criteria or weights are generated.
        _get_active_mentor_criteria()

        duplicate = Evaluation.objects.filter(
            placement=placement,
            evaluator=mentor,
            evaluation_type="workplace",
            period_start=period_start,
            period_end=period_end,
        ).exists()

        if duplicate:
            raise WorkplaceEvaluationConflictError(
                "A workplace evaluation already exists for this "
                "placement and evaluation period."
            )

        evaluation = Evaluation.objects.create(
            placement=placement,
            evaluator=mentor,
            evaluation_type="workplace",
            period_start=period_start,
            period_end=period_end,
            status="draft",
        )

        AuditLog.objects.create(
            actor=mentor,
            action="workplace_evaluation.created",
            entity="Evaluation",
            object_id=str(evaluation.pk),
            details={
                "placement_id": placement.pk,
                "student_id": placement.student_id,
                "evaluation_type": "workplace",
                "period_start": (
                    period_start.isoformat()
                    if period_start else None
                ),
                "period_end": (
                    period_end.isoformat()
                    if period_end else None
                ),
                "status": "draft",
            },
        )

        return evaluation


# ============================================================
# 6. UPDATE DRAFT SCORES AND COMMENTS
# ============================================================

def update_workplace_evaluation(
    *,
    mentor,
    evaluation_id,
    comments=None,
    scores=None,
):
    """Update the overall comments and/or individual criterion scores."""

    _require_mentor(mentor)

    evaluation_id = _parse_positive_id(
        evaluation_id,
        "evaluation_id",
    )

    if comments is None and scores is None:
        raise InvalidWorkplaceEvaluationError(
            "Provide evaluation comments, criterion scores, or both."
        )

    normalized_comments = None

    if comments is not None:
        normalized_comments = _validate_comments(comments)

    normalized_scores = None

    if scores is not None:

        if not isinstance(scores, list):
            raise InvalidWorkplaceEvaluationError(
                "scores must be a list of criterion score objects."
            )

        normalized_scores = []
        seen_criterion_ids = set()

        for item in scores:

            if not isinstance(item, dict):
                raise InvalidWorkplaceEvaluationError(
                    "Each score entry must be an object."
                )

            allowed_keys = {
                "criterion_id",
                "score",
                "remarks",
            }

            unexpected = set(item.keys()) - allowed_keys

            if unexpected:
                raise InvalidWorkplaceEvaluationError(
                    "Unsupported score field(s): "
                    + ", ".join(sorted(unexpected))
                )

            criterion_id = _parse_positive_id(
                item.get("criterion_id"),
                "criterion_id",
            )

            if criterion_id in seen_criterion_ids:
                raise InvalidWorkplaceEvaluationError(
                    "A criterion may appear only once in a score submission."
                )

            seen_criterion_ids.add(criterion_id)

            score_value = _parse_score(
                item.get("score")
            )

            remarks = item.get("remarks", "")

            if remarks is None:
                remarks = ""

            if not isinstance(remarks, str):
                raise InvalidWorkplaceEvaluationError(
                    "Criterion remarks must be text."
                )

            normalized_scores.append({
                "criterion_id": criterion_id,
                "score": score_value,
                "remarks": remarks.strip(),
            })

    with transaction.atomic():

        evaluation = _get_mentor_evaluation(
            mentor,
            evaluation_id,
            lock=True,
        )

        _ensure_draft(evaluation)

        # ----------------------------------------------------
        # VALIDATE AND SAVE CRITERION SCORES
        # ----------------------------------------------------

        if normalized_scores is not None:

            requested_ids = {
                item["criterion_id"]
                for item in normalized_scores
            }

            criteria = {
                criterion.pk: criterion
                for criterion in EvaluationCriterion.objects.filter(
                    pk__in=requested_ids,
                    evaluator_role=ROLE_INDUSTRY_MENTOR,
                    is_active=True,
                )
            }

            if len(criteria) != len(requested_ids):
                raise InvalidWorkplaceEvaluationError(
                    "One or more criteria are missing, inactive, "
                    "or not configured for Industry Mentors."
                )

            for item in normalized_scores:

                criterion = criteria[item["criterion_id"]]

                if criterion.weight <= Decimal("0"):
                    raise WorkplaceEvaluationConfigurationError(
                        f"The configured weight for '{criterion.name}' "
                        "must be greater than zero."
                    )

                if criterion.maximum_score <= Decimal("0"):
                    raise WorkplaceEvaluationConfigurationError(
                        f"The maximum score for '{criterion.name}' "
                        "must be greater than zero."
                    )

                if item["score"] < Decimal("0"):
                    raise InvalidWorkplaceEvaluationError(
                        f"Score for '{criterion.name}' cannot be negative."
                    )

                if item["score"] > criterion.maximum_score:
                    raise InvalidWorkplaceEvaluationError(
                        f"Score for '{criterion.name}' cannot exceed its "
                        f"configured maximum of {criterion.maximum_score}."
                    )

                EvaluationScore.objects.update_or_create(
                    evaluation=evaluation,
                    criterion=criterion,
                    defaults={
                        "score": item["score"],
                        "remarks": item["remarks"],
                    },
                )

        # ----------------------------------------------------
        # UPDATE OVERALL COMMENTS
        # ----------------------------------------------------

        update_fields = []

        if normalized_comments is not None:
            evaluation.comments = normalized_comments
            update_fields.append("comments")

        if update_fields:
            evaluation.save(
                update_fields=update_fields + ["updated_at"]
            )

        # ----------------------------------------------------
        # AUDIT DRAFT UPDATE
        # ----------------------------------------------------

        AuditLog.objects.create(
            actor=mentor,
            action="workplace_evaluation.draft_updated",
            entity="Evaluation",
            object_id=str(evaluation.pk),
            details={
                "placement_id": evaluation.placement_id,
                "comments_updated": normalized_comments is not None,
                "criteria_updated": [
                    item["criterion_id"]
                    for item in (normalized_scores or [])
                ],
            },
        )

        return evaluation


# ============================================================
# 7. SUBMIT WORKPLACE EVALUATION TO FACULTY ADVISER
# ============================================================

def submit_workplace_evaluation(*, mentor, evaluation_id):
    """
    Validate the complete rubric, calculate the weighted score, and submit.

    The result is a workplace evaluation score, not the final academic
    OJT grade. The Faculty Adviser uses the submitted record in Phase 6.5.
    """

    _require_mentor(mentor)

    evaluation_id = _parse_positive_id(
        evaluation_id,
        "evaluation_id",
    )

    with transaction.atomic():

        evaluation = _get_mentor_evaluation(
            mentor,
            evaluation_id,
            lock=True,
        )

        _ensure_draft(evaluation)

        if not evaluation.comments.strip():
            raise InvalidWorkplaceEvaluationError(
                "Overall evaluation comments are required before submission."
            )

        criteria = _get_active_mentor_criteria()

        scores = {
            row.criterion_id: row
            for row in EvaluationScore.objects.select_related(
                "criterion"
            ).filter(
                evaluation=evaluation,
                criterion_id__in=[
                    criterion.pk for criterion in criteria
                ],
            )
        }

        missing = [
            criterion.name
            for criterion in criteria
            if criterion.pk not in scores
        ]

        if missing:
            raise WorkplaceEvaluationConflictError(
                "Complete every active workplace evaluation criterion "
                "before submitting. Missing: "
                + ", ".join(missing)
            )

        total_weight = Decimal("0")
        weighted_total = Decimal("0")
        score_breakdown = []

        for criterion in criteria:

            if criterion.weight <= Decimal("0"):
                raise WorkplaceEvaluationConfigurationError(
                    f"The configured weight for '{criterion.name}' "
                    "must be greater than zero."
                )

            if criterion.maximum_score <= Decimal("0"):
                raise WorkplaceEvaluationConfigurationError(
                    f"The maximum score for '{criterion.name}' "
                    "must be greater than zero."
                )

            score_record = scores[criterion.pk]
            score_value = score_record.score

            if (
                score_value < Decimal("0")
                or score_value > criterion.maximum_score
            ):
                raise InvalidWorkplaceEvaluationError(
                    f"The saved score for '{criterion.name}' "
                    "is outside its configured range."
                )

            total_weight += criterion.weight

            weighted_total += (
                score_value / criterion.maximum_score
            ) * criterion.weight

            score_breakdown.append({
                "criterion_id": criterion.pk,
                "criterion": criterion.name,
                "score": str(score_value),
                "maximum_score": str(criterion.maximum_score),
                "weight": str(criterion.weight),
            })

        if total_weight <= Decimal("0"):
            raise WorkplaceEvaluationConfigurationError(
                "The active Industry Mentor criteria must have "
                "a positive total weight."
            )

        overall_score = (
            (weighted_total / total_weight) * Decimal("100")
        ).quantize(
            Decimal("0.01"),
            rounding=ROUND_HALF_UP,
        )

        # ----------------------------------------------------
        # FINALIZE MENTOR SUBMISSION
        # ----------------------------------------------------

        evaluation.final_grade = overall_score
        evaluation.status = "submitted"

        evaluation.save(
            update_fields=[
                "final_grade",
                "status",
                "updated_at",
            ]
        )

        # ----------------------------------------------------
        # AUDIT SUBMISSION
        # ----------------------------------------------------

        AuditLog.objects.create(
            actor=mentor,
            action="workplace_evaluation.submitted",
            entity="Evaluation",
            object_id=str(evaluation.pk),
            details={
                "placement_id": evaluation.placement_id,
                "student_id": evaluation.placement.student_id,
                "evaluation_type": "workplace",
                "overall_score_percent": str(overall_score),
                "status": "submitted",
                "scores": score_breakdown,
                "submitted_to_faculty_adviser_id": (
                    evaluation.placement.faculty_adviser_id
                ),
            },
        )

        return evaluation
