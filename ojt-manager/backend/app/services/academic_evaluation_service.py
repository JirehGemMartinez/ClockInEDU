"""
OJT MANAGER — FACULTY ADVISER ACADEMIC EVALUATION SERVICE

PHASE 6.5

Faculty Adviser responsibilities:
- Maintain the academic evaluation draft.
- Apply the institution-configured academic rubric.
- Review the OJT evidence.
- Calculate and release the final academic result.

The Industry Mentor's workplace evaluation remains a separate record.
"""

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from django.db import transaction

from ..models import (
    AuditLog,
    Evaluation,
    EvaluationCriterion,
    EvaluationScore,
    InternshipPlacement,
    Milestone,
    MilestoneSubmission,
    WeeklyReport,
)
from ..roles import ROLE_FACULTY_ADVISER, get_user_role
from .progress_service import calculate_placement_progress


ZERO = Decimal("0.00")
HUNDRED = Decimal("100.00")


# ============================================================
# 1. SERVICE EXCEPTIONS
# ============================================================

class AcademicEvaluationServiceError(Exception):
    """Base exception for Phase 6.5 service errors."""


class UnauthorizedAcademicEvaluationAction(AcademicEvaluationServiceError):
    """The actor is not an authorized Faculty Adviser."""


class AcademicEvaluationNotFoundError(AcademicEvaluationServiceError):
    """The evaluation or placement is outside the Adviser's scope."""


class InvalidAcademicEvaluationError(AcademicEvaluationServiceError):
    """Submitted academic evaluation data is invalid."""


class AcademicEvaluationConflictError(AcademicEvaluationServiceError):
    """The requested action conflicts with the evaluation lifecycle."""


class AcademicEvaluationConfigurationError(AcademicEvaluationServiceError):
    """The institutional academic rubric is missing or invalid."""


# ============================================================
# 2. AUTHORIZATION AND INPUT VALIDATION
# ============================================================

def _require_adviser(adviser):
    if (
        not adviser
        or not getattr(adviser, "is_authenticated", False)
        or get_user_role(adviser) != ROLE_FACULTY_ADVISER
    ):
        raise UnauthorizedAcademicEvaluationAction(
            "Only an authenticated Faculty Adviser may manage final academic evaluations."
        )


def _parse_positive_id(value, field_name):
    if isinstance(value, bool):
        raise InvalidAcademicEvaluationError(
            f"{field_name} must be a positive integer."
        )

    try:
        parsed = int(value)
    except (TypeError, ValueError) as exc:
        raise InvalidAcademicEvaluationError(
            f"{field_name} must be a positive integer."
        ) from exc

    if parsed <= 0 or str(parsed) != str(value).strip():
        raise InvalidAcademicEvaluationError(
            f"{field_name} must be a positive integer."
        )

    return parsed


def _parse_score(value, field_name="score"):
    if value is None or isinstance(value, bool):
        raise InvalidAcademicEvaluationError(
            f"{field_name} must be a valid number."
        )

    try:
        score = Decimal(str(value).strip())
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise InvalidAcademicEvaluationError(
            f"{field_name} must be a valid number."
        ) from exc

    if not score.is_finite():
        raise InvalidAcademicEvaluationError(
            f"{field_name} must be a finite number."
        )

    _, digits, exponent = score.as_tuple()
    decimal_places = max(-exponent, 0)
    integer_digits = max(len(digits) + exponent, 0)

    # EvaluationScore.score:
    # DecimalField(max_digits=5, decimal_places=2).
    if decimal_places > 2 or integer_digits > 3 or len(digits) > 5:
        raise InvalidAcademicEvaluationError(
            f"{field_name} supports up to three integer digits and two decimal places."
        )

    return score


def _normalize_comments(value, *, required=False):
    if value is None:
        value = ""

    if not isinstance(value, str):
        raise InvalidAcademicEvaluationError(
            "Academic evaluation comments must be text."
        )

    value = value.strip()

    if required and not value:
        raise InvalidAcademicEvaluationError(
            "Overall academic feedback is required before grade release."
        )

    return value


def _normalize_scores(scores):
    if not isinstance(scores, list):
        raise InvalidAcademicEvaluationError(
            "scores must be a list of criterion score objects."
        )

    normalized = []
    seen_ids = set()

    for item in scores:
        if not isinstance(item, dict):
            raise InvalidAcademicEvaluationError(
                "Each score entry must be an object."
            )

        unexpected = set(item) - {
            "criterion_id",
            "score",
            "remarks",
        }

        if unexpected:
            raise InvalidAcademicEvaluationError(
                "Unsupported score field(s): "
                + ", ".join(sorted(unexpected))
            )

        criterion_id = _parse_positive_id(
            item.get("criterion_id"),
            "criterion_id",
        )

        if criterion_id in seen_ids:
            raise InvalidAcademicEvaluationError(
                "A criterion may appear only once in a score submission."
            )

        seen_ids.add(criterion_id)

        score = _parse_score(item.get("score"))

        remarks = item.get("remarks", "")

        if remarks is None:
            remarks = ""

        if not isinstance(remarks, str):
            raise InvalidAcademicEvaluationError(
                "Criterion remarks must be text."
            )

        normalized.append({
            "criterion_id": criterion_id,
            "score": score,
            "remarks": remarks.strip(),
        })

    return normalized


# ============================================================
# 3. ADVISER-OWNED PLACEMENT AND EVALUATION LOOKUPS
# ============================================================

def _get_adviser_placement(adviser, placement_id, *, lock=False):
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
        faculty_adviser=adviser,
    ).first()

    if placement is None:
        raise AcademicEvaluationNotFoundError(
            "Placement not found among your assigned students."
        )

    if placement.status not in {"active", "completed"}:
        raise AcademicEvaluationConflictError(
            "Academic evaluation drafts are available only for active or completed placements."
        )

    return placement


def _get_adviser_evaluation(adviser, evaluation_id, *, lock=False):
    target = Evaluation.objects.filter(
        pk=evaluation_id,
        evaluation_type="academic",
        placement__faculty_adviser=adviser,
    ).values_list(
        "placement_id",
        flat=True,
    ).first()

    if target is None:
        raise AcademicEvaluationNotFoundError(
            "Academic evaluation not found among your assigned students."
        )

    placement_queryset = InternshipPlacement.objects.select_related(
        "student",
        "organization",
        "industry_mentor",
        "faculty_adviser",
    )

    if lock:
        placement_queryset = placement_queryset.select_for_update()

    placement = placement_queryset.filter(
        pk=target,
        faculty_adviser=adviser,
    ).first()

    if placement is None:
        raise AcademicEvaluationNotFoundError(
            "Academic evaluation not found among your assigned students."
        )

    evaluation_queryset = Evaluation.objects.select_related(
        "placement",
        "placement__student",
        "placement__organization",
        "placement__industry_mentor",
        "placement__faculty_adviser",
        "evaluator",
    )

    if lock:
        evaluation_queryset = evaluation_queryset.select_for_update()

    evaluation = evaluation_queryset.filter(
        pk=evaluation_id,
        placement=placement,
        evaluator=adviser,
        evaluation_type="academic",
    ).first()

    if evaluation is None:
        raise AcademicEvaluationNotFoundError(
            "Academic evaluation not found among your assigned students."
        )

    return evaluation


def _ensure_draft(evaluation):
    if evaluation.status != "draft":
        raise AcademicEvaluationConflictError(
            "Only draft academic evaluations may be edited or released."
        )


def _get_active_academic_criteria():
    """
    Load the institution-configured academic rubric.

    No default criteria or grading weights are generated here.
    """

    criteria = list(
        EvaluationCriterion.objects.filter(
            evaluator_role=ROLE_FACULTY_ADVISER,
            is_active=True,
        ).order_by("pk")
    )

    if not criteria:
        raise AcademicEvaluationConfigurationError(
            "No active Faculty Adviser academic evaluation criteria are configured. "
            "Configure the institution-approved academic rubric first."
        )

    for criterion in criteria:
        if criterion.weight <= ZERO:
            raise AcademicEvaluationConfigurationError(
                f"The weight for '{criterion.name}' must be greater than zero."
            )

        if criterion.maximum_score <= ZERO:
            raise AcademicEvaluationConfigurationError(
                f"The maximum score for '{criterion.name}' must be greater than zero."
            )

    return criteria


# ============================================================
# 4. EVIDENCE READINESS AND RELEASE GATES
# ============================================================

def get_academic_evaluation_evidence(placement):
    """
    Build the evidence summary used by the Faculty Adviser.

    The release gates are:
    1. Placement is completed.
    2. Approved rendered hours meet required hours.
    3. All Mentor workplace evaluations are submitted.
    4. At least one weekly report exists and all reports are approved.
    5. At least one non-cancelled milestone exists.
    6. Every non-cancelled milestone is completed and has an approved
       latest submission containing a document or notes.
    """

    progress = calculate_placement_progress(placement)
    issues = []

    if placement.status != "completed":
        issues.append(
            "The internship placement must be marked completed."
        )

    if progress["approved_hours"] < progress["required_hours"]:
        issues.append(
            "Approved rendered hours have not reached the placement's required hours."
        )

    workplace_records = list(
        Evaluation.objects.filter(
            placement=placement,
            evaluation_type="workplace",
            evaluator=placement.industry_mentor,
        ).order_by(
            "period_start",
            "created_at",
            "pk",
        )
    )

    if not workplace_records:
        issues.append(
            "The assigned Industry Mentor has not submitted a workplace evaluation."
        )

    elif any(
        record.status not in {"submitted", "finalized"}
        for record in workplace_records
    ):
        issues.append(
            "All Mentor workplace evaluation drafts must be submitted before grade release."
        )

    reports = list(
        WeeklyReport.objects.filter(
            placement=placement,
        ).order_by(
            "week_start",
            "pk",
        )
    )

    if not reports:
        issues.append(
            "No weekly reports have been submitted for this placement."
        )

    elif any(report.status != "approved" for report in reports):
        issues.append(
            "Every submitted weekly report must be approved before grade release."
        )

    milestones = list(
        Milestone.objects.filter(
            placement=placement,
        ).exclude(
            status="cancelled",
        ).order_by("pk")
    )

    milestone_results = []

    if not milestones:
        issues.append(
            "No non-cancelled academic milestones are recorded for this placement."
        )

    for milestone in milestones:
        latest = (
            MilestoneSubmission.objects.filter(
                milestone=milestone,
            ).order_by(
                "-attempt_number",
                "-submitted_at",
                "-pk",
            ).first()
        )

        has_document = bool(
            latest and latest.document and latest.document.name
        )
        has_notes = bool(
            latest and latest.submission_notes.strip()
        )
        has_evidence = has_document or has_notes

        latest_status = latest.status if latest else None

        milestone_results.append({
            "milestone_id": milestone.pk,
            "title": milestone.title,
            "status": milestone.status,
            "latest_submission_id": latest.pk if latest else None,
            "latest_submission_status": latest_status,
            "has_document_or_notes": has_evidence,
        })

        if milestone.status != "completed":
            issues.append(
                f"Milestone '{milestone.title}' is not completed."
            )

        if latest is None or latest.status != "approved":
            issues.append(
                f"Milestone '{milestone.title}' has no approved latest submission."
            )

        if not has_evidence:
            issues.append(
                f"Milestone '{milestone.title}' has no submitted document or notes."
            )

    mentor_results = [
        {
            "evaluation_id": item.pk,
            "period_start": (
                item.period_start.isoformat()
                if item.period_start else None
            ),
            "period_end": (
                item.period_end.isoformat()
                if item.period_end else None
            ),
            "status": item.status,
            "workplace_score_percent": (
                str(item.final_grade)
                if item.final_grade is not None else None
            ),
            "comments": item.comments,
        }
        for item in workplace_records
    ]

    report_results = [
        {
            "report_id": report.pk,
            "week_start": report.week_start.isoformat(),
            "week_end": report.week_end.isoformat(),
            "status": report.status,
        }
        for report in reports
    ]

    return {
        "placement_status": placement.status,
        "hours": {
            "required": str(progress["required_hours"]),
            "approved": str(progress["approved_hours"]),
            "pending": str(progress["pending_hours"]),
            "rejected": str(progress["rejected_hours"]),
            "remaining": str(progress["remaining_hours"]),
            "completion_percentage": str(
                progress["completion_percentage"]
            ),
        },
        "workplace_evaluations": mentor_results,
        "weekly_reports": report_results,
        "milestones": milestone_results,
        "ready_for_release": not issues,
        "release_blockers": issues,
    }


# ============================================================
# 5. CREATE ACADEMIC EVALUATION DRAFT
# ============================================================

def create_academic_evaluation(*, adviser, placement_id):
    _require_adviser(adviser)

    placement_id = _parse_positive_id(
        placement_id,
        "placement_id",
    )

    with transaction.atomic():
        placement = _get_adviser_placement(
            adviser,
            placement_id,
            lock=True,
        )

        _get_active_academic_criteria()

        if Evaluation.objects.filter(
            placement=placement,
            evaluation_type="academic",
        ).exists():
            raise AcademicEvaluationConflictError(
                "An academic evaluation already exists for this placement. "
                "Open the existing evaluation instead."
            )

        evaluation = Evaluation.objects.create(
            placement=placement,
            evaluator=adviser,
            evaluation_type="academic",
            status="draft",
        )

        AuditLog.objects.create(
            actor=adviser,
            action="academic_evaluation.draft_created",
            entity="Evaluation",
            object_id=str(evaluation.pk),
            details={
                "placement_id": placement.pk,
                "student_id": placement.student_id,
                "status": "draft",
            },
        )

        return evaluation


# ============================================================
# 6. UPDATE ACADEMIC RUBRIC SCORES AND FEEDBACK
# ============================================================

def update_academic_evaluation(
    *,
    adviser,
    evaluation_id,
    comments=None,
    scores=None,
):
    _require_adviser(adviser)

    evaluation_id = _parse_positive_id(
        evaluation_id,
        "evaluation_id",
    )

    if comments is None and scores is None:
        raise InvalidAcademicEvaluationError(
            "Provide overall feedback, criterion scores, or both."
        )

    normalized_comments = (
        None
        if comments is None
        else _normalize_comments(comments)
    )

    normalized_scores = (
        None
        if scores is None
        else _normalize_scores(scores)
    )

    with transaction.atomic():
        evaluation = _get_adviser_evaluation(
            adviser,
            evaluation_id,
            lock=True,
        )

        _ensure_draft(evaluation)

        if normalized_scores is not None:
            requested_ids = {
                item["criterion_id"]
                for item in normalized_scores
            }

            criteria = {
                criterion.pk: criterion
                for criterion in EvaluationCriterion.objects.filter(
                    pk__in=requested_ids,
                    evaluator_role=ROLE_FACULTY_ADVISER,
                    is_active=True,
                )
            }

            if len(criteria) != len(requested_ids):
                raise InvalidAcademicEvaluationError(
                    "One or more criteria are missing, inactive, "
                    "or not configured for Faculty Advisers."
                )

            for item in normalized_scores:
                criterion = criteria[item["criterion_id"]]

                if (
                    criterion.weight <= ZERO
                    or criterion.maximum_score <= ZERO
                ):
                    raise AcademicEvaluationConfigurationError(
                        f"The configured rubric values for '{criterion.name}' "
                        "must be greater than zero."
                    )

                if (
                    item["score"] < ZERO
                    or item["score"] > criterion.maximum_score
                ):
                    raise InvalidAcademicEvaluationError(
                        f"Score for '{criterion.name}' must be between "
                        f"zero and {criterion.maximum_score}."
                    )

                EvaluationScore.objects.update_or_create(
                    evaluation=evaluation,
                    criterion=criterion,
                    defaults={
                        "score": item["score"],
                        "remarks": item["remarks"],
                    },
                )

        update_fields = []

        if normalized_comments is not None:
            evaluation.comments = normalized_comments
            update_fields.append("comments")

        if update_fields:
            evaluation.save(
                update_fields=update_fields + ["updated_at"]
            )

        AuditLog.objects.create(
            actor=adviser,
            action="academic_evaluation.draft_updated",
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
# 7. FINALIZE AND RELEASE THE ACADEMIC GRADE
# ============================================================

def release_academic_grade(*, adviser, evaluation_id):
    """
    Validate the evidence, calculate the weighted rubric percentage,
    finalize the academic evaluation, and record the release in AuditLog.
    """

    _require_adviser(adviser)

    evaluation_id = _parse_positive_id(
        evaluation_id,
        "evaluation_id",
    )

    with transaction.atomic():
        evaluation = _get_adviser_evaluation(
            adviser,
            evaluation_id,
            lock=True,
        )

        _ensure_draft(evaluation)

        if not evaluation.comments.strip():
            raise InvalidAcademicEvaluationError(
                "Overall academic feedback is required before grade release."
            )

        criteria = _get_active_academic_criteria()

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
            raise AcademicEvaluationConflictError(
                "Complete every active academic rubric criterion "
                "before grade release. Missing: "
                + ", ".join(missing)
            )

        evidence = get_academic_evaluation_evidence(
            evaluation.placement
        )

        if not evidence["ready_for_release"]:
            raise AcademicEvaluationConflictError(
                "The OJT evidence is not complete. "
                + " ".join(evidence["release_blockers"])
            )

        total_weight = ZERO
        weighted_total = ZERO
        score_breakdown = []

        for criterion in criteria:
            score_record = scores[criterion.pk]

            if (
                score_record.score < ZERO
                or score_record.score > criterion.maximum_score
            ):
                raise InvalidAcademicEvaluationError(
                    f"The saved score for '{criterion.name}' "
                    "is outside its configured range."
                )

            total_weight += criterion.weight

            weighted_total += (
                score_record.score / criterion.maximum_score
            ) * criterion.weight

            score_breakdown.append({
                "criterion_id": criterion.pk,
                "criterion": criterion.name,
                "score": str(score_record.score),
                "maximum_score": str(criterion.maximum_score),
                "weight": str(criterion.weight),
                "remarks": score_record.remarks,
            })

        if total_weight <= ZERO:
            raise AcademicEvaluationConfigurationError(
                "The active academic rubric must have a positive total weight."
            )

        final_grade = (
            (weighted_total / total_weight) * HUNDRED
        ).quantize(
            Decimal("0.01"),
            rounding=ROUND_HALF_UP,
        )

        evaluation.final_grade = final_grade
        evaluation.status = "finalized"

        evaluation.save(
            update_fields=[
                "final_grade",
                "status",
                "updated_at",
            ]
        )

        AuditLog.objects.create(
            actor=adviser,
            action="academic_evaluation.grade_released",
            entity="Evaluation",
            object_id=str(evaluation.pk),
            details={
                "placement_id": evaluation.placement_id,
                "student_id": evaluation.placement.student_id,
                "final_grade_percent": str(final_grade),
                "status": "finalized",
                "rubric_snapshot": score_breakdown,
                "evidence_snapshot": evidence,
                "released_to_student_id": (
                    evaluation.placement.student_id
                ),
            },
        )

        return evaluation