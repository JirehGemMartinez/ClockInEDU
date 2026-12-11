
"""
OJT MANAGER — PHASE 7.5
FACULTY ADVISER AND SYSTEM ADMINISTRATOR DASHBOARD SERVICES

PURPOSE
    Aggregate read-only information for the Faculty Adviser and
    System Administrator dashboards.

GLOSSARY
    Advised Placement:
        InternshipPlacement assigned to the authenticated Faculty Adviser.

    Evidence Readiness:
        Existing Phase 6.5 assessment of whether required OJT evidence
        satisfies institutional grade-release conditions.

    Latest Submission:
        Highest-numbered milestone submission attempt.

    Workplace Evaluation:
        An assessment created by the assigned Industry Mentor.
        Advisers may inspect submitted/finalized evaluations only.

    Academic Evaluation Draft:
        Faculty Adviser-owned draft used by the Phase 6.5 workflow.

    Configuration Metadata:
        Setting key, description, updater, and timestamp.

    Audit Metadata:
        Actor, action, entity, object identifier, and timestamp.

    Aggregation:
        Combining information from existing database models.

SECURITY AND BUSINESS BOUNDARIES
    - Faculty Advisers see only placements assigned to them.
    - Mentor drafts remain private.
    - Grade-release readiness uses the existing Phase 6.5 service.
    - System Administrators see platform-level summaries only.
    - System Administrators receive no operational approval,
      grading, evaluation, or grade-release controls.
    - Neither dashboard changes operational records.

SIDE EFFECTS
    Read-only. No approvals, grades, settings, or audit records
    are created or modified by these dashboard functions.
"""

from datetime import timedelta
from decimal import Decimal, ROUND_HALF_UP

from django.contrib.auth import get_user_model
from django.db.models import Count, F, Q
from django.utils import timezone

from ..models import (
    AuditLog,
    Evaluation,
    EvaluationCriterion,
    InternshipPlacement,
    Milestone,
    MilestoneSubmission,
    Organization,
    SystemSetting,
    UserProfile,
    WeeklyReport,
)

from ..ownership import get_accessible_placements
from ..permissions import has_permission

from ..roles import (
    ROLE_FACULTY_ADVISER,
    ROLE_SYSTEM_ADMIN,
    get_user_role,
)

from .academic_evaluation_service import get_academic_evaluation_evidence
from .progress_service import calculate_placement_progress
from .risk_service import calculate_placement_risk


User = get_user_model()

ZERO = Decimal("0.00")
PERCENT_PRECISION = Decimal("0.01")

MAX_RECENT_ITEMS = 10
MAX_AUDIT_ITEMS = 20
MAX_SETTING_ITEMS = 20


FACULTY_ADVISER_REQUIRED_PERMISSIONS = (
    "placement.view_advised",
    "attendance.view_advised",
    "weekly_report.view_advised",
    "weekly_report.review",
    "milestone.view_advised",
    "milestone.manage",
    "milestone.grade",
    "evaluation.view_advised",
    "evaluation.review_mentor",
    "evaluation.final_grade",
    "progress.view_assigned",
)

SYSTEM_ADMIN_REQUIRED_PERMISSIONS = (
    "user.manage",
    "organization.manage",
    "placement.manage",
    "system_settings.manage",
    "audit_log.view",
)


class StaffDashboardAccessError(Exception):
    """
    Raised when an Adviser or System Administrator
    lacks the permissions required for dashboard access.
    """


# ============================================================
# COMMON AUTHORIZATION AND SERIALIZATION HELPERS
# ============================================================

def _require_role_and_permissions(
    user,
    expected_role,
    required_permissions,
    role_label,
):
    """
    PURPOSE:
        Enforce authentication, the expected OJT role,
        and all required dashboard permissions.

    PARAMETERS:
        user:
            Authenticated Django user.

        expected_role:
            Required UserProfile.role value.

        required_permissions:
            Iterable of registered permission identifiers.

        role_label:
            Human-readable role name.

    RETURNS:
        None when all checks pass.

    RAISES:
        StaffDashboardAccessError when authentication,
        role, or permission requirements fail.

    SECURITY:
        Repeats authorization at service level even though
        the API view uses role_required().
    """

    if not user or not getattr(user, "is_authenticated", False):
        raise StaffDashboardAccessError(
            "Authentication is required."
        )

    if get_user_role(user) != expected_role:
        raise StaffDashboardAccessError(
            f"Only an authorized {role_label} may access this dashboard."
        )

    missing = [
        permission
        for permission in required_permissions
        if not has_permission(user, permission)
    ]

    if missing:
        raise StaffDashboardAccessError(
            f"The account lacks permissions required for "
            f"the {role_label} dashboard."
        )


def require_faculty_adviser_dashboard_access(adviser):
    """
    PURPOSE:
        Authorize the Faculty Adviser dashboard service.

    PARAMETERS:
        adviser:
            Authenticated Faculty Adviser.

    RETURNS:
        None if the Adviser has all required permissions.

    SECURITY:
        Does not grant additional write permissions.
        Existing workflow services remain responsible for changes.
    """

    _require_role_and_permissions(
        adviser,
        ROLE_FACULTY_ADVISER,
        FACULTY_ADVISER_REQUIRED_PERMISSIONS,
        "Faculty Adviser",
    )


def require_system_admin_dashboard_access(admin_user):
    """
    PURPOSE:
        Authorize the System Administrator dashboard service.

    PARAMETERS:
        admin_user:
            Authenticated System Administrator.

    RETURNS:
        None if all platform oversight permissions are present.

    SECURITY:
        Does not confer operational OJT approval or grading permissions.
    """

    _require_role_and_permissions(
        admin_user,
        ROLE_SYSTEM_ADMIN,
        SYSTEM_ADMIN_REQUIRED_PERMISSIONS,
        "System Administrator",
    )


def _serialize_user_identity(user):
    """
    PURPOSE:
        Serialize a user reference without exposing authentication data.

    PARAMETERS:
        user:
            Django user instance or None.

    RETURNS:
        Dictionary containing ID, username, and display name,
        or None when no user is associated.

    SECURITY:
        Passwords, password hashes, session data, groups,
        permissions, and security flags are never returned.
    """

    if user is None:
        return None

    full_name = user.get_full_name().strip()

    return {
        "id": user.pk,
        "username": user.username,
        "display_name": full_name or user.username,
    }


def _status_counts(queryset, choices):
    """
    PURPOSE:
        Count records by workflow status.

    PARAMETERS:
        queryset:
            QuerySet for a model with a status field.

        choices:
            Model STATUS_CHOICES list.

    RETURNS:
        Dictionary containing every declared status,
        including statuses with zero records.

    PERFORMANCE:
        Uses one grouped database aggregation query.
    """

    counts = {
        value: 0
        for value, _label in choices
    }

    # Clear existing ordering before GROUP BY aggregation.
    for row in (
        queryset.order_by()
        .values("status")
        .annotate(total=Count("pk"))
    ):
        if row["status"] in counts:
            counts[row["status"]] = row["total"]

    return counts


def _serialize_progress(placement):
    """
    PURPOSE:
        Obtain authoritative approved, pending, rejected,
        and remaining OJT hour totals.

    PARAMETERS:
        placement:
            InternshipPlacement being summarized.

    RETURNS:
        Progress values converted into JSON-compatible values.

    BUSINESS RULE:
        Reuses calculate_placement_progress().

        Attendance counts as approved only when Attendance
        and its linked DailyLog are both approved.
    """

    progress = calculate_placement_progress(placement)

    return {
        key: str(value) if isinstance(value, Decimal) else value
        for key, value in progress.items()
    }


def _serialize_risk(placement):
    """
    PURPOSE:
        Produce the existing Phase 7.2 risk assessment.

    PARAMETERS:
        placement:
            InternshipPlacement assigned to the Adviser.

    RETURNS:
        Risk classification, progress gap, and configuration status.

    BUSINESS RULE:
        Uses institution-configured thresholds.
        Missing or invalid thresholds remain explicitly identified.
        No institutional policy defaults are invented.
    """

    result = calculate_placement_risk(placement)

    return {
        "classification": result["classification"],
        "label": result["classification_label"],
        "reason": result["reason"],

        "expected_progress_percentage": (
            result["expected_progress_percentage"]
        ),

        "actual_approved_progress_percentage": (
            result["actual_approved_progress_percentage"]
        ),

        "progress_gap_percentage_points": (
            result["progress_gap_percentage_points"]
        ),

        "pending_review_may_explain_gap": (
            result["pending_review_may_explain_gap"]
        ),

        "schedule_overdue": result["schedule_overdue"],

        "threshold_configuration_status": (
            result["threshold_configuration_status"]
        ),

        "as_of_date": result["as_of_date"],
    }


# ============================================================
# FACULTY ADVISER DASHBOARD
# ============================================================

def get_adviser_assigned_placements(adviser):
    """
    PURPOSE:
        Retrieve internship placements assigned to one Adviser.

    PARAMETERS:
        adviser:
            Authenticated Faculty Adviser.

    RETURNS:
        QuerySet containing only placements assigned to that Adviser.

    SECURITY:
        Reuses the Phase 3 get_accessible_placements() ownership helper
        and adds an explicit faculty_adviser filter as a second boundary.

    PERFORMANCE:
        Uses select_related() to avoid repeated related-object queries.
    """

    return (
        get_accessible_placements(adviser)
        .filter(faculty_adviser=adviser)
        .select_related(
            "student",
            "organization",
            "industry_mentor",
            "faculty_adviser",
        )
        .order_by("-created_at", "-pk")
    )


# ------------------------------------------------------------
# WEEKLY REPORTS
# ------------------------------------------------------------

def _serialize_adviser_weekly_report(report):
    """
    PURPOSE:
        Serialize a weekly report visible to its assigned Adviser.

    PARAMETERS:
        report:
            WeeklyReport instance.

    RETURNS:
        Report period, status, review feedback, file metadata,
        and protected download/review endpoint references.

    SECURITY:
        Never exposes pdf_file.name or a physical storage path.
    """

    return {
        "id": report.pk,
        "placement_id": report.placement_id,

        "student": _serialize_user_identity(
            report.placement.student
        ),

        "week_start": report.week_start.isoformat(),
        "week_end": report.week_end.isoformat(),

        "status": report.status,
        "file_size_bytes": report.file_size_bytes,

        "uploaded_at": report.uploaded_at.isoformat(),

        "reviewer_remarks": report.reviewer_remarks,

        "reviewed_by": _serialize_user_identity(
            report.reviewed_by
        ),

        "reviewed_at": (
            report.reviewed_at.isoformat()
            if report.reviewed_at else None
        ),

        "download_endpoint": (
            f"/api/auth/weekly-reports/{report.pk}/download/"
        ),

        "review_endpoint": (
            f"/api/auth/weekly-reports/{report.pk}/review/"
        ),
    }


def get_adviser_weekly_report_data(placement_ids):
    """
    PURPOSE:
        Aggregate weekly report statuses and create
        the pending report review queue.

    PARAMETERS:
        placement_ids:
            Adviser-owned placement identifiers only.

    RETURNS:
        Dictionary containing:
            status_counts
            status_counts_by_placement
            total
            pending_review_total
            pending_review_items
            items_truncated

    BUSINESS RULE:
        Actual review decisions remain in the existing Phase 5 service.

    PERFORMANCE:
        Uses grouped queries for status counts and caps the
        detailed review queue at MAX_RECENT_ITEMS.
    """

    empty_counts = {
        value: 0
        for value, _label in WeeklyReport.STATUS_CHOICES
    }

    if not placement_ids:
        return {
            "status_counts": empty_counts,
            "status_counts_by_placement": {},
            "total": 0,
            "pending_review_total": 0,
            "pending_review_items": [],
            "items_truncated": False,
        }

    queryset = (
        WeeklyReport.objects
        .filter(placement_id__in=placement_ids)
        .select_related(
            "placement",
            "placement__student",
            "reviewed_by",
        )
        .order_by("-uploaded_at", "-pk")
    )

    counts = _status_counts(
        queryset,
        WeeklyReport.STATUS_CHOICES,
    )

    counts_by_placement = {
        placement_id: {
            value: 0
            for value, _label in WeeklyReport.STATUS_CHOICES
        }
        for placement_id in placement_ids
    }

    for row in (
        queryset.order_by()
        .values("placement_id", "status")
        .annotate(total=Count("pk"))
    ):
        if row["status"] in counts_by_placement[row["placement_id"]]:
            counts_by_placement[row["placement_id"]][row["status"]] = (
                row["total"]
            )

    pending = queryset.filter(status="pending")
    pending_total = pending.count()

    pending_items = [
        _serialize_adviser_weekly_report(report)
        for report in pending[:MAX_RECENT_ITEMS]
    ]

    return {
        "status_counts": counts,
        "status_counts_by_placement": counts_by_placement,
        "total": sum(counts.values()),
        "pending_review_total": pending_total,
        "pending_review_items": pending_items,
        "items_truncated": pending_total > MAX_RECENT_ITEMS,
    }


# ------------------------------------------------------------
# MILESTONES AND SUBMISSION HISTORY
# ------------------------------------------------------------

def _serialize_adviser_milestone_submission(submission):
    """
    PURPOSE:
        Serialize a Student milestone submission for Adviser review.

    PARAMETERS:
        submission:
            MilestoneSubmission instance.

    RETURNS:
        Attempt metadata, feedback, optional score,
        and protected document download endpoint.

    SECURITY:
        Does not expose the private document storage path.
    """

    return {
        "id": submission.pk,
        "attempt_number": submission.attempt_number,
        "status": submission.status,

        "submission_notes": submission.submission_notes,

        "original_filename": submission.original_filename,
        "file_size_bytes": submission.file_size_bytes,

        "has_document": bool(submission.document),

        "download_endpoint": (
            f"/api/auth/milestone-submissions/{submission.pk}/download/"
            if submission.document else None
        ),

        "feedback": submission.feedback,

        "score": (
            str(submission.score)
            if submission.score is not None else None
        ),

        "maximum_score": (
            str(submission.maximum_score)
            if submission.maximum_score is not None else None
        ),

        "student": _serialize_user_identity(
            submission.submitted_by
        ),

        "reviewed_by": _serialize_user_identity(
            submission.reviewed_by
        ),

        "submitted_at": submission.submitted_at.isoformat(),

        "reviewed_at": (
            submission.reviewed_at.isoformat()
            if submission.reviewed_at else None
        ),

        "grading_endpoint": (
            f"/api/auth/milestone-submissions/{submission.pk}/grade/"
        ),
    }


def get_adviser_milestone_data(placement_ids):
    """
    PURPOSE:
        Retrieve advised milestones, complete submission history,
        and the latest pending submissions awaiting grading.

    PARAMETERS:
        placement_ids:
            Adviser-owned placement identifiers only.

    RETURNS:
        Milestone summaries, submission counts,
        and a capped latest-pending grading queue.

    BUSINESS RULE:
        Only the latest attempt for a Student/milestone pair enters
        the grading queue. Previous attempts remain in the history.

    PERFORMANCE:
        Loads milestones and their submission attempts in ordered queries,
        then groups the already ordered results by milestone.
    """

    status_counts = {
        value: 0
        for value, _label in Milestone.STATUS_CHOICES
    }

    submission_status_counts = {
        value: 0
        for value, _label in MilestoneSubmission.STATUS_CHOICES
    }

    if not placement_ids:
        return {
            "milestone_status_counts": status_counts,
            "submission_status_counts": submission_status_counts,
            "total_milestones": 0,
            "total_submissions": 0,
            "latest_pending_grading_total": 0,
            "latest_pending_grading_items": [],
            "items_truncated": False,
            "milestones": [],
        }

    milestones = list(
        Milestone.objects
        .filter(placement_id__in=placement_ids)
        .select_related(
            "placement",
            "placement__student",
        )
        .order_by("due_date", "pk")
    )

    milestone_ids = [
        milestone.pk
        for milestone in milestones
    ]

    if not milestone_ids:
        return {
            "milestone_status_counts": status_counts,
            "submission_status_counts": submission_status_counts,
            "total_milestones": 0,
            "total_submissions": 0,
            "latest_pending_grading_total": 0,
            "latest_pending_grading_items": [],
            "items_truncated": False,
            "milestones": [],
        }

    for row in (
        Milestone.objects
        .filter(pk__in=milestone_ids)
        .values("status")
        .annotate(total=Count("pk"))
    ):
        if row["status"] in status_counts:
            status_counts[row["status"]] = row["total"]

    submissions = list(
        MilestoneSubmission.objects
        .filter(
            milestone_id__in=milestone_ids,
            submitted_by=F("milestone__placement__student"),
        )
        .select_related(
            "milestone",
            "submitted_by",
            "reviewed_by",
        )
        .order_by(
            "milestone_id",
            "submitted_by_id",
            "-attempt_number",
            "-submitted_at",
            "-pk",
        )
    )

    submissions_by_milestone = {
        milestone_id: []
        for milestone_id in milestone_ids
    }

    latest_by_student_milestone = {}

    for submission in submissions:
        submissions_by_milestone[
            submission.milestone_id
        ].append(submission)

        key = (
            submission.milestone_id,
            submission.submitted_by_id,
        )

        latest_by_student_milestone.setdefault(
            key,
            submission,
        )

        if submission.status in submission_status_counts:
            submission_status_counts[submission.status] += 1

    latest_pending = [
        submission
        for submission in latest_by_student_milestone.values()
        if submission.status == "pending"
    ]

    latest_pending.sort(
        key=lambda item: (
            item.submitted_at,
            item.pk,
        )
    )

    latest_queue_items = [
        {
            **_serialize_adviser_milestone_submission(submission),

            "milestone": {
                "id": submission.milestone_id,
                "title": submission.milestone.title,
            },

            "placement_id": submission.milestone.placement_id,
        }
        for submission in latest_pending[:MAX_RECENT_ITEMS]
    ]

    milestone_results = []

    for milestone in milestones:
        history = submissions_by_milestone[milestone.pk]

        latest = history[0] if history else None

        milestone_results.append({
            "id": milestone.pk,
            "placement_id": milestone.placement_id,

            "student": _serialize_user_identity(
                milestone.placement.student
            ),

            "title": milestone.title,
            "description": milestone.description,

            "due_date": (
                milestone.due_date.isoformat()
                if milestone.due_date else None
            ),

            "status": milestone.status,
            "created_at": milestone.created_at.isoformat(),

            "submission_attempt_count": len(history),

            "latest_submission": (
                _serialize_adviser_milestone_submission(latest)
                if latest else None
            ),

            "submission_history": [
                _serialize_adviser_milestone_submission(item)
                for item in history
            ],
        })

    return {
        "milestone_status_counts": status_counts,
        "submission_status_counts": submission_status_counts,
        "total_milestones": len(milestones),
        "total_submissions": len(submissions),
        "latest_pending_grading_total": len(latest_pending),
        "latest_pending_grading_items": latest_queue_items,
        "items_truncated": (
            len(latest_pending) > MAX_RECENT_ITEMS
        ),
        "milestones": milestone_results,
    }


# ------------------------------------------------------------
# SUBMITTED MENTOR WORKPLACE EVALUATIONS
# ------------------------------------------------------------

def _serialize_submitted_workplace_evaluation(evaluation):
    """
    PURPOSE:
        Serialize a submitted Mentor workplace evaluation
        for Faculty Adviser review.

    PARAMETERS:
        evaluation:
            Workplace Evaluation created by the assigned Mentor.

    RETURNS:
        Workplace score, comments, rubric criteria, saved scores,
        and evaluation metadata.

    SECURITY:
        The calling query includes only submitted/finalized records.
        Mentor drafts remain private.

        The workplace result is not labelled an academic grade.
    """

    score_rows = list(
        evaluation.scores.select_related("criterion").all()
    )

    saved_scores = {
        row.criterion_id: row
        for row in score_rows
    }

    saved_ids = list(saved_scores)

    criteria = (
        EvaluationCriterion.objects
        .filter(evaluator_role="industry_mentor")
        .filter(
            Q(is_active=True)
            | Q(pk__in=saved_ids)
        )
        .order_by("pk")
    )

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
                if saved else None
            ),

            "remarks": (
                saved.remarks
                if saved else ""
            ),
        })

    return {
        "id": evaluation.pk,
        "placement_id": evaluation.placement_id,
        "evaluation_type": "workplace",
        "status": evaluation.status,

        "student": _serialize_user_identity(
            evaluation.placement.student
        ),

        "industry_mentor": _serialize_user_identity(
            evaluation.evaluator
        ),

        "period_start": (
            evaluation.period_start.isoformat()
            if evaluation.period_start else None
        ),

        "period_end": (
            evaluation.period_end.isoformat()
            if evaluation.period_end else None
        ),

        "workplace_score_percent": (
            str(evaluation.final_grade)
            if evaluation.final_grade is not None else None
        ),

        "comments": evaluation.comments,
        "criteria": criterion_results,

        "created_at": evaluation.created_at.isoformat(),
        "updated_at": evaluation.updated_at.isoformat(),
    }


def get_adviser_workplace_evaluations(adviser, placement_ids):
    """
    PURPOSE:
        Retrieve workplace evaluations formally submitted by assigned Mentors.

    PARAMETERS:
        adviser:
            Authenticated Faculty Adviser.

        placement_ids:
            Placements assigned to this Adviser.

    RETURNS:
        Dictionary keyed by placement ID with visible evaluation records.

    SECURITY:
        Requires all of the following:
            - Placement belongs to the Adviser.
            - Evaluation evaluator is the placement's assigned Mentor.
            - Evaluation type is workplace.
            - Status is submitted or finalized.

        Mentor drafts are excluded.
    """

    result = {
        placement_id: []
        for placement_id in placement_ids
    }

    if not placement_ids:
        return result

    evaluations = (
        Evaluation.objects
        .filter(
            placement_id__in=placement_ids,
            placement__faculty_adviser=adviser,
            evaluation_type="workplace",
            evaluator=F("placement__industry_mentor"),
            status__in=("submitted", "finalized"),
        )
        .select_related(
            "placement",
            "placement__student",
            "placement__industry_mentor",
            "evaluator",
        )
        .prefetch_related("scores__criterion")
        .order_by("-updated_at", "-pk")
    )

    for evaluation in evaluations:
        result[evaluation.placement_id].append(
            _serialize_submitted_workplace_evaluation(evaluation)
        )

    return result


# ------------------------------------------------------------
# ACADEMIC EVALUATION AND RELEASE READINESS
# ------------------------------------------------------------

def get_adviser_academic_evaluations(adviser, placement_ids):
    """
    PURPOSE:
        Retrieve the Adviser-owned academic evaluation record
        for each advised placement.

    PARAMETERS:
        adviser:
            Authenticated Faculty Adviser.

        placement_ids:
            Adviser's own placement identifiers.

    RETURNS:
        Dictionary keyed by placement ID.

        Each entry contains academic evaluation metadata,
        release audit information, and existing API references.

    BUSINESS RULE:
        The Phase 6.5 evaluation service owns grade-release readiness.
        This dashboard does not reproduce the evidence calculation.
    """

    result = {
        placement_id: None
        for placement_id in placement_ids
    }

    if not placement_ids:
        return result

    evaluations = (
        Evaluation.objects
        .filter(
            placement_id__in=placement_ids,
            placement__faculty_adviser=adviser,
            evaluator=adviser,
            evaluation_type="academic",
        )
        .select_related("placement")
        .order_by("-updated_at", "-pk")
    )

    for evaluation in evaluations:
        result.setdefault(evaluation.placement_id, None)

        # If more than one historical record exists, use the most
        # recently updated Adviser-owned academic evaluation.
        if result[evaluation.placement_id] is not None:
            continue

        released_at = (
            AuditLog.objects
            .filter(
                entity="Evaluation",
                object_id=str(evaluation.pk),
                action="academic_evaluation.grade_released",
            )
            .order_by("-created_at")
            .values_list("created_at", flat=True)
            .first()
        )

        result[evaluation.placement_id] = {
            "id": evaluation.pk,
            "status": evaluation.status,
            "comments": evaluation.comments,

            "final_grade_percent": (
                str(evaluation.final_grade)
                if evaluation.final_grade is not None else None
            ),

            "released_at": (
                released_at.isoformat()
                if released_at else None
            ),

            "release_recorded": bool(released_at),

            "created_at": evaluation.created_at.isoformat(),
            "updated_at": evaluation.updated_at.isoformat(),

            "detail_endpoint": (
                f"/api/auth/academic-evaluations/{evaluation.pk}/"
            ),

            "release_endpoint": (
                f"/api/auth/academic-evaluations/{evaluation.pk}/release/"
                if evaluation.status == "draft" else None
            ),
        }

    return result


# ------------------------------------------------------------
# MAIN FACULTY ADVISER DASHBOARD AGGREGATOR
# ------------------------------------------------------------

def build_faculty_adviser_dashboard(adviser):
    """
    PURPOSE:
        Build the complete read-only Faculty Adviser dashboard response.

    PARAMETERS:
        adviser:
            Authenticated Faculty Adviser Django user.

    RETURNS:
        Dictionary containing:
            - Adviser identity.
            - Overall summary.
            - Advised placements.
            - Progress and risk assessments.
            - Weekly report review queue.
            - Milestone submission history.
            - Latest pending grading queue.
            - Submitted Mentor workplace evaluations.
            - Academic evaluation draft information.
            - Grade-release readiness and blockers.

    PROCESS:
        1. Verify Adviser role and dashboard permissions.
        2. Retrieve only Adviser-assigned placements.
        3. Calculate progress and risk using existing services.
        4. Aggregate weekly report review information.
        5. Retrieve milestone history and latest pending attempts.
        6. Retrieve submitted evaluations from assigned Mentors.
        7. Retrieve Adviser-owned academic evaluation records.
        8. Reuse the Phase 6.5 evidence-readiness service.
        9. Assemble dashboard-level totals.

    SECURITY:
        Private Mentor drafts are inspected internally by the Phase 6.5
        readiness service but are not exposed in this dashboard response.

    SIDE EFFECTS:
        Read-only. No grading, report approval, evaluation update,
        or grade release occurs here.
    """

    require_faculty_adviser_dashboard_access(adviser)

    placements = list(
        get_adviser_assigned_placements(adviser)
    )

    placement_ids = [
        placement.pk
        for placement in placements
    ]

    weekly_data = get_adviser_weekly_report_data(
        placement_ids
    )

    milestone_data = get_adviser_milestone_data(
        placement_ids
    )

    workplace_by_placement = get_adviser_workplace_evaluations(
        adviser,
        placement_ids,
    )

    academic_by_placement = get_adviser_academic_evaluations(
        adviser,
        placement_ids,
    )

    placement_status_counts = {
        value: 0
        for value, _label in InternshipPlacement.STATUS_CHOICES
    }

    risk_counts = {
        "on_track": 0,
        "at_risk": 0,
        "critical": 0,
        "awaiting_review": 0,
        "not_configured": 0,
        "configuration_invalid": 0,
        "not_applicable": 0,
        "unavailable": 0,
    }

    total_required_hours = ZERO
    total_approved_hours = ZERO
    total_pending_hours = ZERO
    total_remaining_hours = ZERO

    placement_results = []

    ready_for_release_count = 0
    blocked_release_count = 0
    draft_evaluation_count = 0
    released_academic_grade_count = 0
    submitted_workplace_evaluation_count = 0

    for placement in placements:
        placement_status_counts[placement.status] += 1

        progress = _serialize_progress(placement)
        risk = _serialize_risk(placement)

        if risk["classification"] in risk_counts:
            risk_counts[risk["classification"]] += 1

        total_required_hours += Decimal(
            progress["required_hours"]
        )

        total_approved_hours += Decimal(
            progress["approved_hours"]
        )

        total_pending_hours += Decimal(
            progress["pending_hours"]
        )

        total_remaining_hours += Decimal(
            progress["remaining_hours"]
        )

        # The Phase 6.5 service remains authoritative for evidence readiness.
        evidence = get_academic_evaluation_evidence(placement)

        academic_evaluation = academic_by_placement.get(
            placement.pk
        )

        visible_workplace_evaluations = (
            workplace_by_placement.get(placement.pk, [])
        )

        # Phase 6 allows Advisers to inspect submitted/finalized Mentor
        # evaluations only. The evidence service internally sees all Mentor
        # records to calculate blockers, so its private drafts must be
        # removed before constructing the API response.
        evidence["workplace_evaluations"] = [
            {
                "evaluation_id": item["id"],
                "period_start": item["period_start"],
                "period_end": item["period_end"],
                "status": item["status"],
                "workplace_score_percent": (
                    item["workplace_score_percent"]
                ),
                "comments": item["comments"],
            }
            for item in visible_workplace_evaluations
        ]

        draft_exists = bool(
            academic_evaluation
            and academic_evaluation["status"] == "draft"
        )

        grade_already_released = bool(
            academic_evaluation
            and academic_evaluation["status"] == "finalized"
            and academic_evaluation["release_recorded"]
        )

        if draft_exists:
            draft_evaluation_count += 1

        if grade_already_released:
            released_academic_grade_count += 1

        elif draft_exists and evidence["ready_for_release"]:
            ready_for_release_count += 1

        else:
            blocked_release_count += 1

            if not academic_evaluation:
                evidence["ready_for_release"] = False
                evidence["release_blockers"].append(
                    "An academic evaluation draft must be created "
                    "before the final grade can be released."
                )

            elif (
                academic_evaluation["status"] == "finalized"
                and not academic_evaluation["release_recorded"]
            ):
                evidence["ready_for_release"] = False
                evidence["release_blockers"].append(
                    "The academic evaluation is finalized but has no "
                    "matching grade-release audit event. Verify the "
                    "record before treating it as released."
                )

        workplace_evaluations = visible_workplace_evaluations

        submitted_workplace_evaluation_count += len(
            workplace_evaluations
        )

        weekly_counts = (
            weekly_data["status_counts_by_placement"].get(
                placement.pk,
                {
                    value: 0
                    for value, _label in WeeklyReport.STATUS_CHOICES
                },
            )
        )

        placement_milestones = [
            milestone
            for milestone in milestone_data["milestones"]
            if milestone["placement_id"] == placement.pk
        ]

        placement_results.append({
            "placement": {
                "id": placement.pk,

                "student": _serialize_user_identity(
                    placement.student
                ),

                "organization": placement.organization.name,

                "industry_mentor": _serialize_user_identity(
                    placement.industry_mentor
                ),

                "required_hours": str(
                    placement.required_hours
                ),

                "start_date": placement.start_date.isoformat(),

                "end_date": (
                    placement.end_date.isoformat()
                    if placement.end_date else None
                ),

                "status": placement.status,
            },

            "progress": progress,

            "risk_assessment": risk,

            "weekly_reports": {
                "status_counts": weekly_counts,
                "review_endpoint": "/api/auth/weekly-reports/",
            },

            "milestones": placement_milestones,

            "submitted_workplace_evaluations": (
                workplace_evaluations
            ),

            "academic_evaluation": academic_evaluation,

            "academic_evaluation_setup_endpoint": (
                f"/api/auth/placements/{placement.pk}/academic-evaluations/"
            ),

            "academic_evidence": evidence,
        })

    if total_required_hours > ZERO:
        overall_completion = min(
            (
                total_approved_hours
                / total_required_hours
            ) * Decimal("100"),
            Decimal("100"),
        ).quantize(
            PERCENT_PRECISION,
            rounding=ROUND_HALF_UP,
        )

    else:
        overall_completion = ZERO

    summary = {
        "advised_placements": len(placements),

        "active_placements": placement_status_counts["active"],

        "placement_status_counts": placement_status_counts,

        "progress": {
            "required_hours": str(total_required_hours),
            "approved_hours": str(total_approved_hours),
            "pending_hours": str(total_pending_hours),
            "remaining_hours": str(total_remaining_hours),
            "overall_completion_percentage": str(overall_completion),
        },

        "weekly_reports": {
            "total": weekly_data["total"],
            "pending_review": weekly_data["pending_review_total"],
            "status_counts": weekly_data["status_counts"],
        },

        "milestones": {
            "total": milestone_data["total_milestones"],
            "status_counts": milestone_data["milestone_status_counts"],
            "submission_total": milestone_data["total_submissions"],
            "submission_status_counts": (
                milestone_data["submission_status_counts"]
            ),
            "latest_pending_grading": (
                milestone_data["latest_pending_grading_total"]
            ),
        },

        "workplace_evaluations": {
            "submitted_visible_to_adviser": (
                submitted_workplace_evaluation_count
            ),
        },

        "academic_evaluations": {
            "drafts": draft_evaluation_count,
            "grades_already_released": released_academic_grade_count,
            "placements_ready_for_release": ready_for_release_count,
            "placements_with_release_blockers": blocked_release_count,
        },

        "risk_classifications": risk_counts,
    }

    return {
        "generated_at": timezone.now().isoformat(),

        "faculty_adviser": {
            "id": adviser.pk,
            "username": adviser.username,
            "first_name": adviser.first_name,
            "last_name": adviser.last_name,
            "full_name": adviser.get_full_name().strip(),
        },

        "summary": summary,

        "review_queues": {
            "weekly_reports": {
                "total": weekly_data["pending_review_total"],
                "items": weekly_data["pending_review_items"],
                "items_truncated": weekly_data["items_truncated"],
            },

            "milestone_submissions": {
                "total": milestone_data["latest_pending_grading_total"],
                "items": milestone_data["latest_pending_grading_items"],
                "items_truncated": milestone_data["items_truncated"],
            },
        },

        "placements": placement_results,
    }


# ============================================================
# SYSTEM ADMINISTRATOR DASHBOARD
# ============================================================

def _serialize_setting_metadata(setting):
    """
    PURPOSE:
        Serialize non-secret metadata about one SystemSetting record.

    PARAMETERS:
        setting:
            SystemSetting instance.

    RETURNS:
        Key, description, updater, update timestamp, and value type.

    SECURITY:
        The arbitrary JSON value itself is deliberately omitted.
        Configuration management remains in Django Admin.
    """

    return {
        "key": setting.key,
        "description": setting.description,

        "updated_by": _serialize_user_identity(
            setting.updated_by
        ),

        "updated_at": setting.updated_at.isoformat(),

        "value_type": type(setting.value).__name__,

        "value_present": setting.value is not None,
    }


def _serialize_audit_metadata(event):
    """
    PURPOSE:
        Serialize one audit event for platform oversight.

    PARAMETERS:
        event:
            AuditLog instance.

    RETURNS:
        Actor, action, entity, object ID, and timestamp.

    SECURITY:
        Raw AuditLog.details is omitted.
        Full audit inspection remains in read-only Django Admin.
    """

    return {
        "id": event.pk,

        "actor": _serialize_user_identity(event.actor),

        "action": event.action,

        "entity": event.entity,

        "object_id": event.object_id,

        "created_at": event.created_at.isoformat(),
    }


# ------------------------------------------------------------
# ACCOUNT STATISTICS
# ------------------------------------------------------------

def get_system_admin_account_summary():
    """
    PURPOSE:
        Aggregate account activity and OJT role counts.

    RETURNS:
        Total, active, inactive, role-specific,
        and role-less account counts.

    SECURITY:
        Returns counts only, not account credentials
        or personal record dumps.
    """

    role_counts = {
        value: 0
        for value, _label in UserProfile.ROLE_CHOICES
    }

    for row in (
        UserProfile.objects
        .values("role")
        .annotate(total=Count("pk"))
    ):
        if row["role"] in role_counts:
            role_counts[row["role"]] = row["total"]

    return {
        "total": User.objects.count(),

        "active": User.objects.filter(
            is_active=True
        ).count(),

        "inactive": User.objects.filter(
            is_active=False
        ).count(),

        "without_ojt_profile": User.objects.filter(
            profile__isnull=True
        ).count(),

        "role_counts": role_counts,
    }


# ------------------------------------------------------------
# ORGANIZATION STATISTICS
# ------------------------------------------------------------

def get_system_admin_organization_summary():
    """
    PURPOSE:
        Aggregate organization activity and placement usage.

    RETURNS:
        Total active/inactive organizations and a capped
        organization list with placement counts.

    PERFORMANCE:
        Uses database Count aggregation instead of
        querying every organization's placements separately.
    """

    queryset = (
        Organization.objects
        .annotate(
            placement_count=Count("placements")
        )
        .order_by("name")
    )

    return {
        "total": Organization.objects.count(),

        "active": Organization.objects.filter(
            is_active=True
        ).count(),

        "inactive": Organization.objects.filter(
            is_active=False
        ).count(),

        "items": [
            {
                "id": organization.pk,
                "name": organization.name,
                "is_active": organization.is_active,
                "placement_count": organization.placement_count,
            }
            for organization in queryset[:MAX_RECENT_ITEMS]
        ],

        "items_truncated": (
            queryset.count() > MAX_RECENT_ITEMS
        ),
    }


# ------------------------------------------------------------
# PLACEMENT STATISTICS
# ------------------------------------------------------------

def get_system_admin_placement_summary():
    """
    PURPOSE:
        Aggregate placement statuses and recent assignments.

    RETURNS:
        Placement total, status counts, and recent placement summaries.

    BUSINESS BOUNDARY:
        This is platform oversight only. No attendance approval,
        milestone grading, or evaluation controls are provided.
    """

    counts = {
        value: 0
        for value, _label in InternshipPlacement.STATUS_CHOICES
    }

    for row in (
        InternshipPlacement.objects
        .values("status")
        .annotate(total=Count("pk"))
    ):
        if row["status"] in counts:
            counts[row["status"]] = row["total"]

    recent_queryset = (
        InternshipPlacement.objects
        .select_related(
            "student",
            "organization",
            "industry_mentor",
            "faculty_adviser",
        )
        .order_by("-created_at", "-pk")
    )

    items = [
        {
            "id": placement.pk,

            "student": _serialize_user_identity(
                placement.student
            ),

            "organization": placement.organization.name,

            "industry_mentor": _serialize_user_identity(
                placement.industry_mentor
            ),

            "faculty_adviser": _serialize_user_identity(
                placement.faculty_adviser
            ),

            "required_hours": str(
                placement.required_hours
            ),

            "start_date": placement.start_date.isoformat(),

            "end_date": (
                placement.end_date.isoformat()
                if placement.end_date else None
            ),

            "status": placement.status,

            "created_at": placement.created_at.isoformat(),
        }

        for placement in recent_queryset[:MAX_RECENT_ITEMS]
    ]

    return {
        "total": sum(counts.values()),

        "status_counts": counts,

        "recent_items": items,

        "items_truncated": (
            recent_queryset.count() > MAX_RECENT_ITEMS
        ),
    }


# ------------------------------------------------------------
# SYSTEM SETTING INVENTORY
# ------------------------------------------------------------

def get_system_admin_setting_summary():
    """
    PURPOSE:
        Provide a configuration inventory without disclosing setting values.

    RETURNS:
        Total settings and recently updated setting metadata.

    SECURITY:
        Does not return SystemSetting.value.
        Django Admin remains the configuration-management interface.
    """

    queryset = (
        SystemSetting.objects
        .select_related("updated_by")
        .order_by("-updated_at", "key")
    )

    return {
        "total": SystemSetting.objects.count(),

        "recently_updated": [
            _serialize_setting_metadata(setting)
            for setting in queryset[:MAX_SETTING_ITEMS]
        ],

        "items_truncated": (
            queryset.count() > MAX_SETTING_ITEMS
        ),
    }


# ------------------------------------------------------------
# AUDIT ACTIVITY
# ------------------------------------------------------------

def get_system_admin_audit_summary():
    """
    PURPOSE:
        Aggregate audit activity and retrieve recent audit metadata.

    RETURNS:
        Total event count, recent seven-day count,
        frequent action counts, and recent audit events.

    SECURITY:
        Raw event details are not included.
        Full audit inspection remains available through
        the read-only Django Admin AuditLog interface.
    """

    now = timezone.now()

    seven_days_ago = now - timedelta(days=7)

    queryset = (
        AuditLog.objects
        .select_related("actor")
        .order_by("-created_at", "-pk")
    )

    recent_queryset = queryset.filter(
        created_at__gte=seven_days_ago
    )

    action_counts = list(
        recent_queryset
        .order_by()
        .values("action")
        .annotate(total=Count("pk"))
        .order_by("-total", "action")[:10]
    )

    latest_events = [
        _serialize_audit_metadata(event)
        for event in queryset[:MAX_AUDIT_ITEMS]
    ]

    return {
        "total": queryset.count(),

        "last_seven_days": recent_queryset.count(),

        "top_actions_last_seven_days": action_counts,

        "recent_events": latest_events,

        "items_truncated": (
            queryset.count() > MAX_AUDIT_ITEMS
        ),
    }


# ------------------------------------------------------------
# MAIN SYSTEM ADMINISTRATOR DASHBOARD AGGREGATOR
# ------------------------------------------------------------

def build_system_admin_dashboard(admin_user):
    """
    PURPOSE:
        Build the read-only System Administrator platform overview.

    PARAMETERS:
        admin_user:
            Authenticated System Administrator account.

    RETURNS:
        Account, organization, placement, configuration-metadata,
        and audit summaries, along with the Django Admin entry point.

    PROCESS:
        1. Verify System Administrator role and permissions.
        2. Aggregate OJT user accounts by active state and role.
        3. Aggregate organization activity and placement use.
        4. Aggregate placement statuses and recent assignments.
        5. Retrieve safe system-setting metadata only.
        6. Retrieve recent audit metadata only.

    BUSINESS BOUNDARY:
        No Mentor or Adviser evaluation, approval, grading,
        or grade-release controls are included.

    SIDE EFFECTS:
        Read-only. No operational records are changed.
    """

    require_system_admin_dashboard_access(admin_user)

    return {
        "generated_at": timezone.now().isoformat(),

        "administrator": {
            "id": admin_user.pk,
            "username": admin_user.username,
            "first_name": admin_user.first_name,
            "last_name": admin_user.last_name,
            "full_name": admin_user.get_full_name().strip(),
        },

        "summary": {
            "accounts": get_system_admin_account_summary(),

            "organizations": get_system_admin_organization_summary(),

            "placements": get_system_admin_placement_summary(),

            "system_settings": get_system_admin_setting_summary(),

            "audit_activity": get_system_admin_audit_summary(),
        },

        "management": {
            "django_admin_path": "/admin/",
            "operational_workflows_managed_elsewhere": True,
        },
    }
