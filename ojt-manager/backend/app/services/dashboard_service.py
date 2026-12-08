
"""
OJT MANAGER — PHASE 7.3
STUDENT DASHBOARD DATA SERVICE

PURPOSE
    Assemble the authenticated Student's dashboard information
    from existing OJT records and business services.

ARCHITECTURE
    Dashboard API View
        |
        v
    Student Dashboard Service
        |
        +-- Progress Service
        +-- Attendance Records
        +-- Daily Logs
        +-- Weekly Reports
        +-- Milestones and Submission History
        +-- Released Academic Evaluations
        |
        v
    Structured JSON-compatible dashboard data

GLOSSARY

    Dashboard Aggregation:
        Combining information from different database models
        into one dashboard response.

    Placement:
        The Student's official internship assignment.

    Approved Hours:
        Hours for which both Attendance and its linked DailyLog
        have been approved.

    Pending Hours:
        Completed rendered hours awaiting the required approvals.

    Submission Attempt:
        One individual attempt to complete an academic milestone.

    Released Academic Evaluation:
        An academic evaluation finalized and recorded as released.

    Serialization:
        Converting database records into safe, JSON-compatible data.

    IDOR:
        Insecure Direct Object Reference. A security vulnerability
        that allows access to another user's records.

IMPORTANT
    This service is read-only.

    It does not:
        - Approve attendance.
        - Approve daily logs.
        - Grade milestones.
        - Release academic grades.
        - Modify student submissions.
        - Expose private physical file paths.
"""

from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP

from django.db.models import Count, Prefetch, Q
from django.utils import timezone

from ..models import (
    Attendance,
    AuditLog,
    DailyLog,
    Evaluation,
    EvaluationCriterion,
    InternshipPlacement,
    Milestone,
    MilestoneSubmission,
    WeeklyReport,
)

from ..permissions import has_permission
from ..roles import ROLE_STUDENT, get_user_role

from .progress_service import calculate_placement_progress


# ============================================================
# CONFIGURATION
# ============================================================

ZERO = Decimal("0.00")

PERCENT_PRECISION = Decimal("0.01")

ACADEMIC_GRADE_RELEASE_ACTION = (
    "academic_evaluation.grade_released"
)

# Permissions required to construct the complete Student dashboard.
#
# The dashboard aggregates resources from several previous phases.
# It must not silently bypass the permissions of those resources.

STUDENT_DASHBOARD_REQUIRED_PERMISSIONS = (
    "placement.view_own",
    "progress.view_own",
    "attendance.view_own",
    "daily_log.view_own",
    "weekly_report.view_own",
    "milestone.view_own",
    "evaluation.view_own",
)


# ============================================================
# CUSTOM EXCEPTIONS
# ============================================================

class StudentDashboardAccessError(Exception):
    """
    Raised when an account is not authorized to access
    the Student dashboard aggregation service.
    """


# ============================================================
# AUTHORIZATION
# ============================================================

def require_student_dashboard_access(student):
    """
    PURPOSE:
        Verify that the requesting account is an authorized Student.

    PARAMETERS:
        student:
            Authenticated Django user requesting dashboard data.

    RETURNS:
        None when every required permission is present.

    RAISES:
        StudentDashboardAccessError when the account is invalid,
        unauthenticated, assigned another role, or lacks permission.

    SECURITY:
        All required dashboard permissions are checked.
        The dashboard does not rely exclusively on its API view
        for authorization.
    """

    if not student or not student.is_authenticated:
        raise StudentDashboardAccessError(
            "Authentication is required."
        )

    if get_user_role(student) != ROLE_STUDENT:
        raise StudentDashboardAccessError(
            "Only Student Trainees may access this dashboard."
        )

    missing_permissions = [
        permission
        for permission in STUDENT_DASHBOARD_REQUIRED_PERMISSIONS
        if not has_permission(student, permission)
    ]

    if missing_permissions:
        raise StudentDashboardAccessError(
            "The account lacks one or more permissions required "
            "to access the complete Student dashboard."
        )


# ============================================================
# COMMON SERIALIZATION HELPERS
# ============================================================

def serialize_dashboard_user(user):
    """
    PURPOSE:
        Convert a related user into safe dashboard information.

    PARAMETERS:
        user:
            Django user instance.

    RETURNS:
        Dictionary containing the user's ID and display information.

    SECURITY:
        Passwords, password hashes, session information,
        and authentication credentials are never returned.
    """

    if user is None:
        return None

    full_name = user.get_full_name().strip()

    return {
        "id": user.pk,
        "username": user.username,
        "display_name": full_name or user.username,
    }


def serialize_dashboard_progress(placement):
    """
    PURPOSE:
        Obtain authoritative internship progress for one placement.

    PARAMETERS:
        placement:
            InternshipPlacement instance.

    RETURNS:
        Dictionary of required, approved, pending, rejected,
        and remaining hours, plus completion percentage.

    BUSINESS RULE:
        Reuses the existing Phase 4 progress service.

        Does not independently calculate attendance approval.
    """

    progress = calculate_placement_progress(placement)

    return {
        key: (
            str(value)
            if isinstance(value, Decimal)
            else value
        )
        for key, value in progress.items()
    }


def initialize_status_counts(status_choices):
    """
    PURPOSE:
        Create a zero-filled dictionary for model status counters.

    PARAMETERS:
        status_choices:
            Django model STATUS_CHOICES list.

    RETURNS:
        Dictionary with each available status initialized to zero.
    """

    return {
        status_value: 0
        for status_value, _ in status_choices
    }


def count_placement_record_statuses(
    model,
    placement_ids,
    status_choices,
):
    """
    PURPOSE:
        Count records grouped by placement and workflow status.

    PARAMETERS:
        model:
            Model with a direct placement foreign key.

        placement_ids:
            Placement identifiers being summarized.

        status_choices:
            The model's STATUS_CHOICES.

    RETURNS:
        Dictionary keyed by placement ID.

    BUSINESS LOGIC:
        Uses database aggregation instead of loading every record
        solely to calculate status totals.

    PERFORMANCE:
        One grouped database query for the supplied model.
    """

    results = {
        placement_id: initialize_status_counts(status_choices)
        for placement_id in placement_ids
    }

    if not placement_ids:
        return results

    rows = (
        model.objects
        .filter(placement_id__in=placement_ids)
        .values("placement_id", "status")
        .annotate(total=Count("pk"))
    )

    for row in rows:
        placement_id = row["placement_id"]
        status = row["status"]

        if status in results[placement_id]:
            results[placement_id][status] = row["total"]

    return results


# ============================================================
# ATTENDANCE AND DAILY-LOG SUMMARIES
# ============================================================

def get_attendance_summaries(placement_ids):
    """
    PURPOSE:
        Aggregate attendance counts for each placement.

    PARAMETERS:
        placement_ids:
            List of Student-owned placement identifiers.

    RETURNS:
        Dictionary containing:
            total
            pending
            approved
            rejected
            incomplete_sessions

    NOTE:
        Incomplete sessions are counted separately.
        They are not treated as completed rendered hours.
    """

    results = {
        placement_id: {
            "total": 0,
            "pending": 0,
            "approved": 0,
            "rejected": 0,
            "incomplete_sessions": 0,
        }
        for placement_id in placement_ids
    }

    if not placement_ids:
        return results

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
            incomplete_sessions=Count(
                "pk",
                filter=Q(
                    clock_in__isnull=False,
                    clock_out__isnull=True,
                ),
            ),
        )
    )

    for row in rows:
        results[row["placement_id"]].update(row)

    # Avoid exposing an aggregate grouping key in the output.
    for summary in results.values():
        summary.pop("placement_id", None)

    return results


def get_daily_log_summaries(placement_ids):
    """
    PURPOSE:
        Aggregate daily-log status counts per placement.

    PARAMETERS:
        placement_ids:
            Student-owned placement identifiers.

    RETURNS:
        Dictionary of total, pending, approved, and rejected logs.

    SECURITY:
        Only placement IDs belonging to the authenticated Student
        are passed to this function.
    """

    results = {
        placement_id: {
            "total": 0,
            "pending": 0,
            "approved": 0,
            "rejected": 0,
        }
        for placement_id in placement_ids
    }

    if not placement_ids:
        return results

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
        )
    )

    for row in rows:
        results[row["placement_id"]].update(row)

    for summary in results.values():
        summary.pop("placement_id", None)

    return results


# ============================================================
# WEEKLY REPORT SERIALIZATION
# ============================================================

def serialize_student_weekly_report(report):
    """
    PURPOSE:
        Serialize a Student-owned weekly report.

    PARAMETERS:
        report:
            WeeklyReport instance.

    RETURNS:
        Safe report information, review status, remarks,
        and its protected download endpoint.

    SECURITY:
        Never exposes pdf_file.name or the physical storage path.
        Downloading must continue through the protected endpoint.
    """

    return {
        "id": report.pk,

        "week_start": report.week_start.isoformat(),
        "week_end": report.week_end.isoformat(),

        "status": report.status,

        "file_size_bytes": report.file_size_bytes,

        "uploaded_at": (
            report.uploaded_at.isoformat()
            if report.uploaded_at else None
        ),

        "reviewer_remarks": report.reviewer_remarks,

        "reviewed_by": (
            serialize_dashboard_user(report.reviewed_by)
            if report.reviewed_by else None
        ),

        "reviewed_at": (
            report.reviewed_at.isoformat()
            if report.reviewed_at else None
        ),

        "download_endpoint": (
            f"/api/auth/weekly-reports/{report.pk}/download/"
        ),
    }


def get_recent_weekly_reports(placement_ids):
    """
    PURPOSE:
        Retrieve the five most recent weekly reports per placement.

    PARAMETERS:
        placement_ids:
            Student-owned placement identifiers.

    RETURNS:
        Dictionary mapping each placement to its recent reports.

    RULE:
        Reports remain read-only dashboard information.
        Their review workflow remains in Phase 5.
    """

    results = {
        placement_id: []
        for placement_id in placement_ids
    }

    if not placement_ids:
        return results

    reports = (
        WeeklyReport.objects
        .filter(placement_id__in=placement_ids)
        .select_related("reviewed_by")
        .order_by(
            "-week_start",
            "-uploaded_at",
            "-pk",
        )
    )

    for report in reports:

        recent = results[report.placement_id]

        if len(recent) >= 5:
            continue

        recent.append(
            serialize_student_weekly_report(report)
        )

    return results


# ============================================================
# MILESTONE SUBMISSION SERIALIZATION
# ============================================================

def serialize_student_milestone_submission(submission):
    """
    PURPOSE:
        Serialize one Student milestone submission attempt.

    PARAMETERS:
        submission:
            MilestoneSubmission database object.

    RETURNS:
        Attempt number, status, feedback, grading results,
        document metadata, and timestamps.

    SECURITY:
        Does not expose internal document storage paths.
        Does not generate public document URLs.
    """

    return {
        "id": submission.pk,

        "attempt_number": submission.attempt_number,

        "previous_submission_id": (
            submission.previous_submission_id
        ),

        "original_filename": submission.original_filename,

        "file_size_bytes": submission.file_size_bytes,

        "has_document": bool(submission.document),

        "download_endpoint": (
            f"/api/auth/milestone-submissions/"
            f"{submission.pk}/download/"
            if submission.document else None
        ),

        "submission_notes": submission.submission_notes,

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
            serialize_dashboard_user(submission.reviewed_by)
            if submission.reviewed_by else None
        ),

        "submitted_at": (
            submission.submitted_at.isoformat()
            if submission.submitted_at else None
        ),

        "reviewed_at": (
            submission.reviewed_at.isoformat()
            if submission.reviewed_at else None
        ),
    }


def get_student_milestones(placement_ids, student):
    """
    PURPOSE:
        Retrieve milestones and all their Student submission attempts.

    PARAMETERS:
        placement_ids:
            Placements belonging to the Student.

        student:
            Authenticated Student account.

    RETURNS:
        Dictionary of milestone summaries grouped by placement.

    BUSINESS RULE:
        Submission attempts are ordered newest first.
        The first attempt is the latest submission.

    SECURITY:
        Submission history is restricted to the authenticated Student.
    """

    results = {
        placement_id: []
        for placement_id in placement_ids
    }

    if not placement_ids:
        return results

    submission_queryset = (
        MilestoneSubmission.objects
        .filter(submitted_by=student)
        .select_related("reviewed_by")
        .order_by(
            "-attempt_number",
            "-submitted_at",
            "-pk",
        )
    )

    milestones = (
        Milestone.objects
        .filter(placement_id__in=placement_ids)
        .prefetch_related(
            Prefetch(
                "submissions",
                queryset=submission_queryset,
                to_attr="student_submission_history",
            )
        )
        .order_by("due_date", "pk")
    )

    for milestone in milestones:

        history = [
            serialize_student_milestone_submission(submission)
            for submission in milestone.student_submission_history
        ]

        latest_submission = (
            history[0]
            if history
            else None
        )

        results[milestone.placement_id].append({
            "id": milestone.pk,

            "title": milestone.title,

            "description": milestone.description,

            "due_date": (
                milestone.due_date.isoformat()
                if milestone.due_date else None
            ),

            "status": milestone.status,

            "created_at": (
                milestone.created_at.isoformat()
                if milestone.created_at else None
            ),

            "submission_attempt_count": len(history),

            "latest_submission": latest_submission,

            "submission_history": history,
        })

    return results


# ============================================================
# RELEASED ACADEMIC EVALUATION SERIALIZATION
# ============================================================

def get_released_academic_evaluations(placement_ids):
    """
    PURPOSE:
        Retrieve the Student's released academic evaluation results.

    PARAMETERS:
        placement_ids:
            Student-owned placement identifiers.

    RETURNS:
        Dictionary of released academic evaluations grouped
        by placement.

    SECURITY RULES:
        - Only academic evaluations with finalized status are eligible.
        - A matching grade-release audit event must exist.
        - Workplace evaluations are excluded.
        - Draft and submitted academic evaluations are excluded.
        - Internal evidence diagnostics are never returned.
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
            evaluation_type="academic",
            status="finalized",
        )
        .select_related(
            "placement",
            "evaluator",
        )
        .prefetch_related(
            "scores__criterion"
        )
        .order_by(
            "-updated_at",
            "-pk",
        )
    )

    evaluation_list = list(evaluations)

    if not evaluation_list:
        return results

    evaluation_ids = [
        str(evaluation.pk)
        for evaluation in evaluation_list
    ]

    release_events = (
        AuditLog.objects
        .filter(
            entity="Evaluation",
            action=ACADEMIC_GRADE_RELEASE_ACTION,
            object_id__in=evaluation_ids,
        )
        .order_by(
            "object_id",
            "-created_at",
        )
    )

    released_at_by_id = {}

    for event in release_events:
        released_at_by_id.setdefault(
            event.object_id,
            event.created_at,
        )

    for evaluation in evaluation_list:

        released_at = released_at_by_id.get(
            str(evaluation.pk)
        )

        # Finalized status without the required release audit
        # is not sufficient for dashboard disclosure.
        if released_at is None:
            continue

        criteria = []

        for saved_score in evaluation.scores.all():

            criterion = saved_score.criterion

            if criterion.evaluator_role != "faculty_adviser":
                continue

            criteria.append({
                "criterion_id": criterion.pk,

                "name": criterion.name,

                "description": criterion.description,

                "weight": str(criterion.weight),

                "maximum_score": str(criterion.maximum_score),

                "score": str(saved_score.score),

                "remarks": saved_score.remarks,
            })

        results[evaluation.placement_id].append({
            "id": evaluation.pk,

            "evaluation_type": evaluation.evaluation_type,

            "status": evaluation.status,

            "final_grade_percent": (
                str(evaluation.final_grade)
                if evaluation.final_grade is not None
                else None
            ),

            "comments": evaluation.comments,

            "evaluator": serialize_dashboard_user(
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

            "released_at": released_at.isoformat(),

            "criteria": criteria,
        })

    return results


# ============================================================
# DASHBOARD SUMMARY CALCULATION
# ============================================================

def calculate_overall_dashboard_summary(placement_data):
    """
    PURPOSE:
        Calculate dashboard-wide totals across the Student's placements.

    PARAMETERS:
        placement_data:
            Fully assembled list of Student placement summaries.

    RETURNS:
        Aggregated hours, attendance, daily-log, report,
        milestone, and evaluation counts.

    BUSINESS RULE:
        Overall completion is calculated from total approved hours
        divided by total required hours.

        Individual placement percentages are NOT averaged.
    """

    total_required = ZERO
    total_approved = ZERO
    total_pending = ZERO
    total_rejected = ZERO
    total_remaining = ZERO

    attendance_totals = {
        "total": 0,
        "pending": 0,
        "approved": 0,
        "rejected": 0,
        "incomplete_sessions": 0,
    }

    daily_log_totals = {
        "total": 0,
        "pending": 0,
        "approved": 0,
        "rejected": 0,
    }

    weekly_report_totals = {
        "total": 0,
        "pending": 0,
        "approved": 0,
        "revision_requested": 0,
        "rejected": 0,
    }

    milestone_totals = {
        "total": 0,
        "open": 0,
        "completed": 0,
        "cancelled": 0,
        "submission_attempts": 0,
    }

    released_evaluation_count = 0

    active_placement_count = 0

    for item in placement_data:

        progress = item["progress"]

        total_required += Decimal(progress["required_hours"])
        total_approved += Decimal(progress["approved_hours"])
        total_pending += Decimal(progress["pending_hours"])
        total_rejected += Decimal(progress["rejected_hours"])
        total_remaining += Decimal(progress["remaining_hours"])

        if item["placement"]["status"] == "active":
            active_placement_count += 1

        for key in attendance_totals:
            attendance_totals[key] += (
                item["attendance_summary"][key]
            )

        for key in daily_log_totals:
            daily_log_totals[key] += (
                item["daily_log_summary"][key]
            )

        for key in weekly_report_totals:
            weekly_report_totals[key] += (
                item["weekly_report_summary"][key]
            )

        for key in ("open", "completed", "cancelled"):
            milestone_totals[key] += (
                item["milestone_summary"][key]
            )

        milestone_totals["total"] += (
            item["milestone_summary"]["total"]
        )

        milestone_totals["submission_attempts"] += sum(
            milestone["submission_attempt_count"]
            for milestone in item["milestones"]
        )

        released_evaluation_count += len(
            item["released_academic_evaluations"]
        )

    if total_required > ZERO:

        overall_completion = (
            total_approved / total_required
        ) * Decimal("100")

        overall_completion = min(
            overall_completion,
            Decimal("100"),
        ).quantize(
            PERCENT_PRECISION,
            rounding=ROUND_HALF_UP,
        )

    else:
        overall_completion = ZERO

    return {
        "placement_count": len(placement_data),

        "active_placement_count": active_placement_count,

        "hours": {
            "required": str(total_required),
            "approved": str(total_approved),
            "pending": str(total_pending),
            "rejected": str(total_rejected),
            "remaining": str(total_remaining),
            "completion_percentage": str(overall_completion),
        },

        "attendance": attendance_totals,

        "daily_logs": daily_log_totals,

        "weekly_reports": {
            "total": sum(
                weekly_report_totals.values()
            ),
            **weekly_report_totals,
        },

        "milestones": milestone_totals,

        "released_academic_evaluations": (
            released_evaluation_count
        ),
    }


# ============================================================
# MAIN STUDENT DASHBOARD AGGREGATOR
# ============================================================

def build_student_dashboard(student):
    """
    PURPOSE:
        Build the complete Student dashboard response.

    PARAMETERS:
        student:
            Authenticated Student Django user.

    RETURNS:
        Dictionary containing:
            student
            generated_at
            summary
            placements

    PROCESS:
        1. Validate Student role and permissions.
        2. Retrieve only the Student's own placements.
        3. Calculate progress using the existing service.
        4. Aggregate attendance and daily-log summaries.
        5. Retrieve weekly reports.
        6. Retrieve milestones and submission history.
        7. Retrieve only released academic evaluations.
        8. Calculate dashboard-wide totals.

    SECURITY:
        The Student identity comes from the authenticated request.
        No client-supplied student ID is accepted.

        Every underlying record is restricted to placements
        belonging to that Student.

    SIDE EFFECTS:
        Read-only. This function does not modify database records.
    """

    require_student_dashboard_access(student)

    placements = list(
        InternshipPlacement.objects
        .filter(student=student)
        .select_related(
            "organization",
            "industry_mentor",
            "faculty_adviser",
        )
        .order_by(
            "-created_at",
            "-pk",
        )
    )

    placement_ids = [
        placement.pk
        for placement in placements
    ]

    attendance_summaries = get_attendance_summaries(
        placement_ids
    )

    daily_log_summaries = get_daily_log_summaries(
        placement_ids
    )

    weekly_report_statuses = count_placement_record_statuses(
        WeeklyReport,
        placement_ids,
        WeeklyReport.STATUS_CHOICES,
    )

    milestone_statuses = count_placement_record_statuses(
        Milestone,
        placement_ids,
        Milestone.STATUS_CHOICES,
    )

    submission_statuses = {
        placement_id: initialize_status_counts(
            MilestoneSubmission.STATUS_CHOICES
        )
        for placement_id in placement_ids
    }

    if placement_ids:

        submission_rows = (
            MilestoneSubmission.objects
            .filter(
                milestone__placement_id__in=placement_ids,
                submitted_by=student,
            )
            .values(
                "milestone__placement_id",
                "status",
            )
            .annotate(total=Count("pk"))
        )

        for row in submission_rows:

            placement_id = row["milestone__placement_id"]
            status = row["status"]

            if status in submission_statuses[placement_id]:
                submission_statuses[placement_id][status] = (
                    row["total"]
                )

    recent_reports = get_recent_weekly_reports(
        placement_ids
    )

    milestones_by_placement = get_student_milestones(
        placement_ids,
        student,
    )

    grades_by_placement = get_released_academic_evaluations(
        placement_ids
    )

    # --------------------------------------------------------
    # Assemble one complete dashboard entry per placement.
    # --------------------------------------------------------

    placement_data = []

    for placement in placements:

        placement_id = placement.pk

        progress = serialize_dashboard_progress(
            placement
        )

        weekly_status = weekly_report_statuses[placement_id]

        milestone_status = milestone_statuses[placement_id]

        placement_milestones = milestones_by_placement[
            placement_id
        ]

        placement_data.append({
            "placement": {
                "id": placement.pk,

                "organization": placement.organization.name,

                "industry_mentor": serialize_dashboard_user(
                    placement.industry_mentor
                ),

                "faculty_adviser": serialize_dashboard_user(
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

            },

            "progress": progress,

            "attendance_summary": (
                attendance_summaries[placement_id]
            ),

            "daily_log_summary": (
                daily_log_summaries[placement_id]
            ),

            "weekly_report_summary": {
                "total": sum(weekly_status.values()),
                **weekly_status,
            },

            "recent_weekly_reports": (
                recent_reports[placement_id]
            ),

            "milestone_summary": {
                "total": sum(milestone_status.values()),
                **milestone_status,

                "submission_statuses": (
                    submission_statuses[placement_id]
                ),
            },

            "milestones": placement_milestones,

            "released_academic_evaluations": (
                grades_by_placement[placement_id]
            ),
        })

    # --------------------------------------------------------
    # Build dashboard-wide summary.
    # --------------------------------------------------------

    overall_summary = calculate_overall_dashboard_summary(
        placement_data
    )

    return {
        "generated_at": timezone.now().isoformat(),

        "student": {
            "id": student.pk,
            "username": student.username,
            "first_name": student.first_name,
            "last_name": student.last_name,
            "full_name": student.get_full_name().strip(),
        },

        "summary": overall_summary,

        "placements": placement_data,
    }
