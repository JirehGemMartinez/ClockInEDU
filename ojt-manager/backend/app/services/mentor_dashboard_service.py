
"""
OJT MANAGER — PHASE 7.4
INDUSTRY MENTOR DASHBOARD SERVICE

PURPOSE
    Aggregate assigned Student, attendance, daily-log,
    progress, risk, and workplace evaluation information.

GLOSSARY

    Assigned Placement:
        InternshipPlacement where industry_mentor equals
        the authenticated Mentor.

    Reviewable Attendance:
        Pending attendance with a valid completed clock-in
        and clock-out interval.

    Reviewable Daily Log:
        Pending daily log whose linked attendance has a
        valid completed clock-in and clock-out interval.

    Progress Assessment:
        Approved, pending, rejected, and remaining rendered hours.

    Workplace Evaluation:
        Mentor-owned assessment of actual workplace performance.

    Academic Evaluation:
        Faculty Adviser-controlled academic assessment.
        It is deliberately excluded from this service.

    Risk Classification:
        The result of the Phase 7.2 risk assessment service.

SECURITY
    Every query is limited to placements assigned to the
    authenticated Industry Mentor.

    The service does not grant access to Student placements
    assigned to other Mentors.

BUSINESS RULES
    - Mentor can review attendance and daily logs.
    - Mentor can monitor assigned Student progress.
    - Mentor can manage their own workplace evaluations.
    - Mentor cannot grade academic milestones.
    - Mentor cannot release academic grades.
    - Weekly report review remains a Faculty Adviser responsibility.

SIDE EFFECTS
    Read-only. This service does not approve, reject,
    modify, or submit any records.
"""

from decimal import Decimal, ROUND_HALF_UP

from django.db.models import Count, F, Q
from django.utils import timezone

from ..models import (
    Attendance,
    DailyLog,
    Evaluation,
    EvaluationCriterion,
    InternshipPlacement,
)

from ..ownership import get_accessible_placements
from ..permissions import has_permission

from ..roles import (
    ROLE_INDUSTRY_MENTOR,
    get_user_role,
)

from .progress_service import calculate_placement_progress

from .risk_service import calculate_placement_risk


# ============================================================
# CONFIGURATION
# ============================================================

MENTOR_REQUIRED_PERMISSIONS = (
    "placement.view_assigned",
    "attendance.view_assigned",
    "attendance.review",
    "daily_log.view_assigned",
    "daily_log.review",
    "progress.view_assigned",
    "evaluation.mentor_submit",
)

MAX_REVIEW_QUEUE_ITEMS = 10


RISK_CLASSIFICATIONS = (
    "on_track",
    "at_risk",
    "critical",
    "awaiting_review",
    "not_configured",
    "configuration_invalid",
    "not_applicable",
    "unavailable",
)


# ============================================================
# CUSTOM EXCEPTIONS
# ============================================================

class MentorDashboardAccessError(Exception):
    """
    Raised when an account cannot access the Mentor dashboard.
    """


# ============================================================
# AUTHORIZATION
# ============================================================

def require_mentor_dashboard_access(mentor):
    """
    PURPOSE:
        Verify that the requester is an authorized Industry Mentor.

    PARAMETERS:
        mentor:
            Authenticated Django user requesting dashboard data.

    RETURNS:
        None if the account has the required role and permissions.

    RAISES:
        MentorDashboardAccessError if authentication, role,
        or permission requirements fail.

    SECURITY:
        The dashboard requires all permissions associated with
        its assigned-placement monitoring and review responsibilities.
    """

    if not mentor or not mentor.is_authenticated:
        raise MentorDashboardAccessError(
            "Authentication is required."
        )

    if get_user_role(mentor) != ROLE_INDUSTRY_MENTOR:
        raise MentorDashboardAccessError(
            "Only Industry Mentors may access this dashboard."
        )

    missing_permissions = [
        permission
        for permission in MENTOR_REQUIRED_PERMISSIONS
        if not has_permission(mentor, permission)
    ]

    if missing_permissions:
        raise MentorDashboardAccessError(
            "The account lacks permissions required for "
            "the complete Mentor dashboard."
        )


# ============================================================
# BASIC SERIALIZATION
# ============================================================

def serialize_mentor_student(student):
    """
    PURPOSE:
        Serialize a Student's basic identity for Mentor monitoring.

    PARAMETERS:
        student:
            Django user representing the assigned Student.

    RETURNS:
        Dictionary containing ID, username, and display name.

    SECURITY:
        Does not expose password, authentication, or session data.
    """

    full_name = student.get_full_name().strip()

    return {
        "id": student.pk,
        "username": student.username,
        "display_name": full_name or student.username,
    }


def initialize_status_counts(statuses):
    """
    PURPOSE:
        Create a zero-filled status count dictionary.

    PARAMETERS:
        statuses:
            Iterable of recognized database status strings.

    RETURNS:
        Dictionary containing each status initialized to zero.
    """

    return {
        status: 0
        for status in statuses
    }


# ============================================================
# ASSIGNED PLACEMENTS
# ============================================================

def get_mentor_assigned_placements(mentor):
    """
    PURPOSE:
        Retrieve all internship placements assigned to the Mentor.

    PARAMETERS:
        mentor:
            Authenticated Industry Mentor.

    RETURNS:
        QuerySet of InternshipPlacement records.

    BUSINESS RULE:
        Only records accessible to the authenticated Mentor
        are returned.

        The explicit industry_mentor filter provides an additional
        assignment restriction.

    SECURITY:
        Reuses the centralized Phase 3 ownership mechanism.

    PERFORMANCE:
        Uses select_related to retrieve Student, Organization,
        and Faculty Adviser information efficiently.
    """

    return (
        get_accessible_placements(mentor)

        # Defense-in-depth:
        # Even after applying the shared ownership helper,
        # explicitly require this Mentor to own the assignment.
        .filter(industry_mentor=mentor)

        .select_related(
            "student",
            "organization",
            "faculty_adviser",
        )
        .order_by(
            "-created_at",
            "-pk",
        )
    )


# ============================================================
# ATTENDANCE STATUS AGGREGATION
# ============================================================

def get_attendance_summaries(placement_ids):
    """
    PURPOSE:
        Calculate attendance and review status counts per placement.

    PARAMETERS:
        placement_ids:
            IDs of placements assigned to the Mentor.

    RETURNS:
        Dictionary indexed by placement ID.

    SUMMARY FIELDS:
        total
        pending
        approved
        rejected
        pending_reviewable
        pending_incomplete

    IMPORTANT:
        An incomplete pending attendance session is counted as pending,
        but is not placed in the actionable review queue.

        The actual approval/rejection logic remains in approval_service.py.
    """

    results = {
        placement_id: {
            "total": 0,
            "pending": 0,
            "approved": 0,
            "rejected": 0,
            "pending_reviewable": 0,
            "pending_incomplete": 0,
        }
        for placement_id in placement_ids
    }

    if not placement_ids:
        return results

    valid_completed_interval = (
        Q(clock_in__isnull=False)
        & Q(clock_out__isnull=False)
        & Q(clock_out__gt=F("clock_in"))
    )

    incomplete_interval = (
        Q(clock_in__isnull=True)
        | Q(clock_out__isnull=True)
        | Q(clock_out__lte=F("clock_in"))
    )

    rows = (
        Attendance.objects
        .filter(placement_id__in=placement_ids)
        .values("placement_id")
        .annotate(
            total=Count("pk"),

            pending=Count(
                "pk",
                filter=Q(status="pending"),
            ),

            approved=Count(
                "pk",
                filter=Q(status="approved"),
            ),

            rejected=Count(
                "pk",
                filter=Q(status="rejected"),
            ),

            pending_reviewable=Count(
                "pk",
                filter=(
                    Q(status="pending")
                    & valid_completed_interval
                ),
            ),

            pending_incomplete=Count(
                "pk",
                filter=(
                    Q(status="pending")
                    & incomplete_interval
                ),
            ),
        )
    )

    for row in rows:
        placement_id = row["placement_id"]

        for field in results[placement_id]:
            results[placement_id][field] = row[field]

    return results


def get_pending_attendance_reviews(placement_ids):
    """
    PURPOSE:
        Retrieve attendance records currently actionable by the Mentor.

    PARAMETERS:
        placement_ids:
            Mentor-assigned placement identifiers.

    RETURNS:
        Dictionary containing:
            total
            items
            items_truncated

    BUSINESS RULE:
        Only pending records with a valid completed attendance interval
        are included.

    PERFORMANCE:
        Returns at most MAX_REVIEW_QUEUE_ITEMS records.
    """

    valid_interval = (
        Q(clock_in__isnull=False)
        & Q(clock_out__isnull=False)
        & Q(clock_out__gt=F("clock_in"))
    )

    queryset = (
        Attendance.objects
        .filter(
            placement_id__in=placement_ids,
            status="pending",
        )
        .filter(valid_interval)
        .select_related(
            "placement",
            "placement__student",
            "placement__organization",
        )
        .order_by(
            "work_date",
            "pk",
        )
    )

    total = queryset.count()

    items = [
        {
            "id": attendance.pk,

            "placement_id": attendance.placement_id,

            "student": serialize_mentor_student(
                attendance.placement.student
            ),

            "organization": (
                attendance.placement.organization.name
            ),

            "work_date": attendance.work_date.isoformat(),

            "clock_in": (
                attendance.clock_in.isoformat()
            ),

            "clock_out": (
                attendance.clock_out.isoformat()
            ),

            "rendered_hours": str(
                attendance.rendered_hours
            ),

            "break_deduction_minutes": (
                attendance.break_deduction_minutes
            ),

            "status": attendance.status,

            "remarks": attendance.remarks,

            "detail_endpoint": (
                f"/api/auth/attendance/{attendance.pk}/"
            ),

            "review_endpoint": (
                f"/api/auth/attendance/{attendance.pk}/review/"
            ),
        }

        for attendance in queryset[:MAX_REVIEW_QUEUE_ITEMS]
    ]

    return {
        "total": total,
        "items": items,
        "items_truncated": total > MAX_REVIEW_QUEUE_ITEMS,
    }


# ============================================================
# DAILY-LOG STATUS AGGREGATION
# ============================================================

def get_daily_log_summaries(placement_ids):
    """
    PURPOSE:
        Aggregate daily-log records and reviewable pending logs.

    PARAMETERS:
        placement_ids:
            Mentor-assigned placement identifiers.

    RETURNS:
        Dictionary indexed by placement ID.

    SUMMARY FIELDS:
        total
        pending
        approved
        rejected
        pending_reviewable

    BUSINESS RULE:
        A pending daily log is actionable only if its linked
        attendance has a valid completed interval.
    """

    results = {
        placement_id: {
            "total": 0,
            "pending": 0,
            "approved": 0,
            "rejected": 0,
            "pending_reviewable": 0,
        }
        for placement_id in placement_ids
    }

    if not placement_ids:
        return results

    valid_attendance = (
        Q(attendance__clock_in__isnull=False)
        & Q(attendance__clock_out__isnull=False)
        & Q(
            attendance__clock_out__gt=F(
                "attendance__clock_in"
            )
        )
    )

    rows = (
        DailyLog.objects
        .filter(placement_id__in=placement_ids)
        .values("placement_id")
        .annotate(
            total=Count("pk"),

            pending=Count(
                "pk",
                filter=Q(status="pending"),
            ),

            approved=Count(
                "pk",
                filter=Q(status="approved"),
            ),

            rejected=Count(
                "pk",
                filter=Q(status="rejected"),
            ),

            pending_reviewable=Count(
                "pk",
                filter=(
                    Q(status="pending")
                    & valid_attendance
                ),
            ),
        )
    )

    for row in rows:
        placement_id = row["placement_id"]

        for field in results[placement_id]:
            results[placement_id][field] = row[field]

    return results


def get_pending_daily_log_reviews(placement_ids):
    """
    PURPOSE:
        Retrieve pending daily logs that the Mentor can review.

    PARAMETERS:
        placement_ids:
            Mentor-assigned placement identifiers.

    RETURNS:
        Dictionary with total count, records and truncation indicator.

    SECURITY:
        Only logs belonging to the Mentor's assigned placements
        are retrieved.

    BUSINESS RULE:
        The linked attendance must have a valid completed
        clock-in/clock-out interval.
    """

    valid_attendance = (
        Q(attendance__clock_in__isnull=False)
        & Q(attendance__clock_out__isnull=False)
        & Q(
            attendance__clock_out__gt=F(
                "attendance__clock_in"
            )
        )
    )

    queryset = (
        DailyLog.objects
        .filter(
            placement_id__in=placement_ids,
            status="pending",
        )
        .filter(valid_attendance)
        .select_related(
            "placement",
            "placement__student",
            "placement__organization",
            "attendance",
        )
        .order_by(
            "work_date",
            "pk",
        )
    )

    total = queryset.count()

    items = [
        {
            "id": daily_log.pk,

            "placement_id": daily_log.placement_id,

            "attendance_id": daily_log.attendance_id,

            "student": serialize_mentor_student(
                daily_log.placement.student
            ),

            "organization": daily_log.placement.organization.name,

            "work_date": daily_log.work_date.isoformat(),

            "task_description": daily_log.task_description,

            "rendered_hours": str(
                daily_log.attendance.rendered_hours
            ),

            "status": daily_log.status,

            "reviewer_remarks": daily_log.reviewer_remarks,

            "detail_endpoint": (
                f"/api/auth/daily-logs/{daily_log.pk}/"
            ),

            "review_endpoint": (
                f"/api/auth/daily-logs/{daily_log.pk}/review/"
            ),
        }

        for daily_log in queryset[:MAX_REVIEW_QUEUE_ITEMS]
    ]

    return {
        "total": total,
        "items": items,
        "items_truncated": total > MAX_REVIEW_QUEUE_ITEMS,
    }


# ============================================================
# WORKPLACE EVALUATIONS
# ============================================================

def serialize_mentor_workplace_evaluation(evaluation):
    """
    PURPOSE:
        Convert a Mentor-owned workplace evaluation to dashboard data.

    PARAMETERS:
        evaluation:
            Evaluation with evaluation_type='workplace'.

    RETURNS:
        Evaluation identity, status, period, workplace score,
        and existing API endpoint references.

    BUSINESS RULE:
        The score is the workplace evaluation percentage.
        It is NOT the final academic OJT grade.

    SECURITY:
        Academic evaluation records are excluded.
    """

    is_draft = evaluation.status == "draft"

    return {
        "id": evaluation.pk,

        "placement_id": evaluation.placement_id,

        "evaluation_type": "workplace",

        "status": evaluation.status,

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
            if evaluation.final_grade is not None
            else None
        ),

        "comments": evaluation.comments,

        "can_edit": is_draft,

        "can_submit": is_draft,

        "detail_endpoint": (
            f"/api/auth/workplace-evaluations/{evaluation.pk}/"
        ),

        "submit_endpoint": (
            f"/api/auth/workplace-evaluations/{evaluation.pk}/submit/"
            if is_draft else None
        ),

        "created_at": evaluation.created_at.isoformat(),

        "updated_at": evaluation.updated_at.isoformat(),
    }


def get_mentor_workplace_evaluations(mentor, placement_ids):
    """
    PURPOSE:
        Retrieve workplace evaluations owned by the requesting Mentor.

    PARAMETERS:
        mentor:
            Authenticated Industry Mentor.

        placement_ids:
            Only placements assigned to that Mentor.

    RETURNS:
        Dictionary indexed by placement ID.

    SECURITY:
        Requires BOTH:
            Evaluation.evaluator == mentor
            Evaluation.placement.industry_mentor == mentor

        Academic evaluations are excluded.

    WORKFLOW:
        Draft -> Submitted -> Possibly Finalized through
        the existing academic assessment process.
    """

    results = {
        placement_id: []
        for placement_id in placement_ids
    }

    if not placement_ids:
        return results

    evaluations = (
        Evaluation.objects
        .filter(
            placement_id__in=placement_ids,
            placement__industry_mentor=mentor,
            evaluator=mentor,
            evaluation_type="workplace",
        )
        .select_related(
            "placement",
            "placement__student",
            "placement__organization",
        )
        .order_by(
            "-updated_at",
            "-pk",
        )
    )

    for evaluation in evaluations:

        results[evaluation.placement_id].append(
            serialize_mentor_workplace_evaluation(
                evaluation
            )
        )

    return results


# ============================================================
# RISK ASSESSMENT SERIALIZATION
# ============================================================

def serialize_mentor_risk_assessment(placement):
    """
    PURPOSE:
        Retrieve the placement's authoritative Phase 7.2 risk result.

    PARAMETERS:
        placement:
            Mentor-assigned InternshipPlacement.

    RETURNS:
        Risk classification, expected progress, actual progress,
        progress gap, and configuration status.

    BUSINESS RULE:
        Risk thresholds are obtained from the existing
        institutional configuration.

        Missing thresholds must remain unconfigured.

    SECURITY:
        This function is called only after Mentor authorization
        and assigned-placement retrieval.
    """

    assessment = calculate_placement_risk(placement)

    return {
        "classification": assessment["classification"],

        "label": assessment["classification_label"],

        "reason": assessment["reason"],

        "expected_progress_percentage": (
            assessment["expected_progress_percentage"]
        ),

        "actual_approved_progress_percentage": (
            assessment["actual_approved_progress_percentage"]
        ),

        "progress_gap_percentage_points": (
            assessment["progress_gap_percentage_points"]
        ),

        "pending_review_may_explain_gap": (
            assessment["pending_review_may_explain_gap"]
        ),

        "schedule_overdue": assessment["schedule_overdue"],

        "threshold_configuration_status": (
            assessment["threshold_configuration_status"]
        ),

        "as_of_date": assessment["as_of_date"],
    }


# ============================================================
# PROGRESS SERIALIZATION
# ============================================================

def serialize_mentor_progress(placement):
    """
    PURPOSE:
        Get the Student's authoritative progress figures.

    PARAMETERS:
        placement:
            Mentor-assigned InternshipPlacement.

    RETURNS:
        Required, approved, pending, rejected and remaining hours,
        plus completion percentage.

    BUSINESS RULE:
        Reuses the Phase 4 progress calculation service.
        Both attendance and linked daily-log approval are required
        for hours to become officially approved.
    """

    progress = calculate_placement_progress(placement)

    return {
        key: str(value)
        for key, value in progress.items()
        if key != "placement_id"
    }


# ============================================================
# MAIN MENTOR DASHBOARD AGGREGATOR
# ============================================================

def build_mentor_dashboard(mentor):
    """
    PURPOSE:
        Build the complete Industry Mentor dashboard response.

    PARAMETERS:
        mentor:
            Authenticated Industry Mentor Django user.

    RETURNS:
        Dictionary containing:
            mentor
            generated_at
            summary
            review_queues
            placements

    PROCESS:
        1. Verify Mentor role and permissions.
        2. Retrieve only Mentor-assigned placements.
        3. Aggregate attendance review counts.
        4. Aggregate daily-log review counts.
        5. Retrieve actionable pending-review queues.
        6. Calculate progress using the existing Phase 4 service.
        7. Calculate risk using the existing Phase 7.2 service.
        8. Retrieve Mentor-owned workplace evaluations.
        9. Assemble placement-level information.
        10. Calculate dashboard-wide totals.

    SECURITY:
        No client-supplied placement or Student ID is trusted.
        Placement ownership is resolved from the authenticated Mentor.

    SIDE EFFECTS:
        Read-only. No attendance, daily-log, or evaluation record
        is created, changed, approved, rejected, or submitted.
    """

    require_mentor_dashboard_access(mentor)

    placements = list(
        get_mentor_assigned_placements(mentor)
    )

    placement_ids = [
        placement.pk
        for placement in placements
    ]

    # --------------------------------------------------------
    # 1. Retrieve dashboard summaries.
    # --------------------------------------------------------

    attendance_summaries = get_attendance_summaries(
        placement_ids
    )

    daily_log_summaries = get_daily_log_summaries(
        placement_ids
    )

    pending_attendance_queue = (
        get_pending_attendance_reviews(
            placement_ids
        )
    )

    pending_daily_log_queue = (
        get_pending_daily_log_reviews(
            placement_ids
        )
    )

    workplace_evaluations = (
        get_mentor_workplace_evaluations(
            mentor,
            placement_ids,
        )
    )

    # --------------------------------------------------------
    # 2. Check whether the institution has an active Mentor rubric.
    # --------------------------------------------------------

    active_criteria_count = (
        EvaluationCriterion.objects
        .filter(
            evaluator_role=ROLE_INDUSTRY_MENTOR,
            is_active=True,
        )
        .count()
    )

    rubric_configured = active_criteria_count > 0

    # --------------------------------------------------------
    # 3. Initialize dashboard-level counters.
    # --------------------------------------------------------

    placement_status_counts = {
        status: 0
        for status, _ in InternshipPlacement.STATUS_CHOICES
    }

    risk_counts = initialize_status_counts(
        RISK_CLASSIFICATIONS
    )

    total_approved_hours = Decimal("0.00")
    total_pending_hours = Decimal("0.00")
    total_required_hours = Decimal("0.00")
    total_remaining_hours = Decimal("0.00")

    evaluation_status_counts = {
        "draft": 0,
        "submitted": 0,
        "finalized": 0,
    }

    placement_results = []

    # --------------------------------------------------------
    # 4. Assemble each assigned placement.
    # --------------------------------------------------------

    for placement in placements:

        placement_status_counts[placement.status] += 1

        progress = serialize_mentor_progress(
            placement
        )

        risk = serialize_mentor_risk_assessment(
            placement
        )

        classification = risk["classification"]

        if classification in risk_counts:
            risk_counts[classification] += 1

        # Build numeric totals from the authoritative progress
        # values. Python Decimal maintains precision.

        total_approved_hours += Decimal(
            progress["approved_hours"]
        )

        total_pending_hours += Decimal(
            progress["pending_hours"]
        )

        total_required_hours += Decimal(
            progress["required_hours"]
        )

        total_remaining_hours += Decimal(
            progress["remaining_hours"]
        )

        attendance_summary = attendance_summaries[
            placement.pk
        ]

        daily_log_summary = daily_log_summaries[
            placement.pk
        ]

        evaluation_items = workplace_evaluations[
            placement.pk
        ]

        evaluation_summary = {
            "total": len(evaluation_items),
            "draft": 0,
            "submitted": 0,
            "finalized": 0,
        }

        for evaluation in evaluation_items:

            status = evaluation["status"]

            if status in evaluation_status_counts:
                evaluation_status_counts[status] += 1
                evaluation_summary[status] += 1

        placement_results.append({
            "placement": {
                "id": placement.pk,

                "student": serialize_mentor_student(
                    placement.student
                ),

                "organization": placement.organization.name,

                "faculty_adviser": {
                    "id": placement.faculty_adviser_id,
                    "username": placement.faculty_adviser.username,
                },

                "required_hours": str(
                    placement.required_hours
                ),

                "start_date": (
                    placement.start_date.isoformat()
                ),

                "end_date": (
                    placement.end_date.isoformat()
                    if placement.end_date else None
                ),

                "status": placement.status,
            },

            "progress": progress,

            "risk_assessment": risk,

            "attendance_summary": attendance_summary,

            "daily_log_summary": daily_log_summary,

            "workplace_evaluation_summary": {
                **evaluation_summary,

                "rubric_configured": rubric_configured,

                "active_criteria_count": active_criteria_count,

                "creation_endpoint": (
                    f"/api/auth/placements/{placement.pk}/"
                    "workplace-evaluations/"
                ),

                "creation_available": (
                    rubric_configured
                    and placement.status in {
                        "active",
                        "completed",
                        "terminated",
                    }
                ),
            },

            "workplace_evaluations": evaluation_items,
        })

    # --------------------------------------------------------
    # 5. Assemble summary values.
    # --------------------------------------------------------

    if total_required_hours > 0:

        overall_completion = (
            total_approved_hours / total_required_hours
        ) * Decimal("100")

        overall_completion = min(
            overall_completion,
            Decimal("100"),
        ).quantize(
            Decimal("0.01"),
            rounding=ROUND_HALF_UP,
        )

    else:
        overall_completion = Decimal("0.00")

    summary = {
        "assigned_placements": len(placements),

        "active_placements": placement_status_counts["active"],

        "placement_status_counts": placement_status_counts,

        "progress": {
            "total_required_hours": str(total_required_hours),

            "total_approved_hours": str(total_approved_hours),

            "total_pending_hours": str(total_pending_hours),

            "total_remaining_hours": str(total_remaining_hours),

            "overall_completion_percentage": str(
                overall_completion
            ),
        },

        "attendance": {
            "pending_total": sum(
                item["pending"]
                for item in attendance_summaries.values()
            ),

            "pending_reviewable": sum(
                item["pending_reviewable"]
                for item in attendance_summaries.values()
            ),

            "pending_incomplete": sum(
                item["pending_incomplete"]
                for item in attendance_summaries.values()
            ),

            "approved": sum(
                item["approved"]
                for item in attendance_summaries.values()
            ),

            "rejected": sum(
                item["rejected"]
                for item in attendance_summaries.values()
            ),
        },

        "daily_logs": {
            "pending_total": sum(
                item["pending"]
                for item in daily_log_summaries.values()
            ),

            "pending_reviewable": sum(
                item["pending_reviewable"]
                for item in daily_log_summaries.values()
            ),

            "approved": sum(
                item["approved"]
                for item in daily_log_summaries.values()
            ),

            "rejected": sum(
                item["rejected"]
                for item in daily_log_summaries.values()
            ),
        },

        "risk_classifications": risk_counts,

        "workplace_evaluations": {
            **evaluation_status_counts,

            "total": sum(
                evaluation_status_counts.values()
            ),

            "active_rubric_criteria": active_criteria_count,

            "rubric_configured": rubric_configured,
        },
    }

    return {
        "generated_at": timezone.now().isoformat(),

        "mentor": {
            "id": mentor.pk,
            "username": mentor.username,
            "first_name": mentor.first_name,
            "last_name": mentor.last_name,
            "full_name": mentor.get_full_name().strip(),
        },

        "summary": summary,

        "review_queues": {
            "attendance": pending_attendance_queue,

            "daily_logs": pending_daily_log_queue,
        },

        "placements": placement_results,
    }
