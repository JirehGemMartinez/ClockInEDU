
"""
OJT MANAGER — PHASE 7.6
ROLE-AWARE CHART DATA SERVICE

PURPOSE
    Produce backend-calculated, Chart.js-compatible datasets for the
    authenticated Student, Industry Mentor, Faculty Adviser, or
    System Administrator.

GLOSSARY
    Chart-ready data:
        JSON data arranged as labels and datasets. The frontend may pass
        this data to Chart.js without recalculating OJT business rules.

    Dataset:
        A named series of numeric values associated with chart labels.

    Placement scoping:
        Restricting operational data to records associated with placements
        the authenticated user is permitted to access.

    Approved hours:
        Rendered hours for which both Attendance and the linked DailyLog
        are approved. The existing progress service is authoritative.

    Risk distribution:
        Counts of placements grouped by the Phase 7.2 risk classifications.

    Release readiness:
        The existing Phase 6.5 evidence gate result, not a new grade formula.

    Audit trend:
        Count of audit events grouped by calendar day. Raw audit details
        are never included in chart responses.

ROLE BOUNDARIES
    Student:
        Own placements and own submissions only.

    Industry Mentor:
        Assigned placements and Mentor-owned workplace evaluations only.

    Faculty Adviser:
        Advised placements, weekly reports, milestones, and academic
        release readiness for those placements.

    System Administrator:
        Platform aggregates only. No operational student-record charts.

IMPORTANT
    This service returns data, not chart styling. Colors, fonts, axes,
    legends, responsive behavior, and chart rendering belong to the frontend.

    The service is read-only. It does not modify OJT records.
"""

from datetime import timedelta
from decimal import Decimal
from math import isfinite

from django.contrib.auth import get_user_model
from django.db.models import Count, F
from django.utils import timezone

from ..models import (
    Attendance,
    AuditLog,
    DailyLog,
    Evaluation,
    InternshipPlacement,
    Milestone,
    MilestoneSubmission,
    Organization,
    UserProfile,
    WeeklyReport,
)

from ..roles import (
    ROLE_FACULTY_ADVISER,
    ROLE_INDUSTRY_MENTOR,
    ROLE_STUDENT,
    ROLE_SYSTEM_ADMIN,
    get_user_role,
)

from ..ownership import get_accessible_placements

from .academic_evaluation_service import get_academic_evaluation_evidence
from .dashboard_service import require_student_dashboard_access
from .mentor_dashboard_service import require_mentor_dashboard_access
from .progress_service import calculate_placement_progress
from .risk_service import calculate_placement_risk
from .staff_dashboard_service import (
    require_faculty_adviser_dashboard_access,
    require_system_admin_dashboard_access,
)


User = get_user_model()

CHART_TYPE_CHOICES = {"bar", "line", "doughnut", "pie"}
MAX_PLACEMENT_CHART_ITEMS = 20
AUDIT_TREND_DAYS = 7

RISK_STATUS_CHOICES = (
    ("on_track", "On Track"),
    ("at_risk", "At Risk"),
    ("critical", "Critical"),
    ("awaiting_review", "Awaiting Approval Review"),
    ("not_configured", "Thresholds Not Configured"),
    ("configuration_invalid", "Configuration Invalid"),
    ("not_applicable", "Not Applicable"),
    ("unavailable", "Unavailable"),
)


class ChartDataAccessError(Exception):
    """Raised when the current user cannot access chart data for their role."""


# ============================================================
# CHART BUILDING HELPERS
# ============================================================

def _chart(
    *,
    chart_id,
    title,
    chart_type,
    labels,
    datasets,
    description,
    unit,
    source,
    notes=None,
):
    """
    PURPOSE:
        Build one validated, Chart.js-compatible chart payload.

    PARAMETERS:
        chart_id:
            Stable identifier for the chart.
        title:
            Human-readable chart title.
        chart_type:
            Chart.js type: bar, line, doughnut, or pie.
        labels:
            Ordered labels matching dataset values.
        datasets:
            List of dataset dictionaries with label and numeric data.
        description:
            Meaning and calculation basis of the chart.
        unit:
            Unit represented by the numeric values.
        source:
            Backend model or business service that supplied the data.
        notes:
            Optional caveats about interpretation.

    RETURNS:
        JSON-compatible chart dictionary.

    VALIDATION:
        Every dataset must contain one numeric value per label.
        Non-finite or non-numeric values are rejected before serialization.
    """

    if chart_type not in CHART_TYPE_CHOICES:
        raise ValueError(f"Unsupported chart type: {chart_type}")

    normalized_datasets = []

    for dataset in datasets:
        values = dataset.get("data", [])

        if len(values) != len(labels):
            raise ValueError(
                f"Dataset '{dataset.get('label', 'unnamed')}' must contain "
                "the same number of values as chart labels."
            )

        for value in values:
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError(
                    "Chart datasets may contain numeric values only."
                )

            if isinstance(value, float) and not isfinite(value):
                raise ValueError(
                    "Chart datasets cannot contain NaN or infinity."
                )

        normalized_datasets.append({
            "label": str(dataset["label"]),
            "data": values,
        })

    return {
        "id": chart_id,
        "title": title,
        "type": chart_type,
        "description": description,
        "unit": unit,
        "source": source,
        "data": {
            "labels": list(labels),
            "datasets": normalized_datasets,
        },
        "is_empty": not any(
            value != 0
            for dataset in normalized_datasets
            for value in dataset["data"]
        ),
        "notes": notes or [],
    }


def _number(value):
    """
    PURPOSE:
        Convert Decimal or integer aggregates into JSON numeric values.

    RETURNS:
        Integer for integral counts; float for decimal hours/percentages.

    NOTE:
        The frontend receives actual numeric values, not formatted strings.
    """

    if isinstance(value, Decimal):
        return float(value.quantize(Decimal("0.01")))

    return int(value)


def _status_counts(queryset, choices):
    """
    PURPOSE:
        Count rows by status while preserving declared status-choice order.

    PARAMETERS:
        queryset:
            Scoped model QuerySet containing a status field.
        choices:
            Model STATUS_CHOICES.

    RETURNS:
        Tuple of labels and values, including zero-count statuses.
    """

    counts = {
        value: 0
        for value, _label in choices
    }

    for row in (
        queryset.order_by()
        .values("status")
        .annotate(total=Count("pk"))
    ):
        if row["status"] in counts:
            counts[row["status"]] = row["total"]

    labels = [
        label
        for _value, label in choices
    ]

    values = [
        counts[value]
        for value, _label in choices
    ]

    return labels, values


def _status_chart(
    *,
    chart_id,
    title,
    queryset,
    choices,
    dataset_label,
    description,
    source,
):
    """
    PURPOSE:
        Build a doughnut chart from one safely scoped status QuerySet.

    RETURNS:
        Complete Chart.js-compatible chart data.
    """

    labels, values = _status_counts(
        queryset,
        choices,
    )

    return _chart(
        chart_id=chart_id,
        title=title,
        chart_type="doughnut",
        labels=labels,
        datasets=[{
            "label": dataset_label,
            "data": values,
        }],
        description=description,
        unit="records",
        source=source,
    )


def _accessible_placements(user):
    """
    PURPOSE:
        Retrieve placements through the shared Phase 3 ownership helper.

    SECURITY:
        The helper scopes Students, Mentors, and Advisers to their own
        placement relationships. The Admin chart path does not call this
        function for operational charts.
    """

    return list(
        get_accessible_placements(user)
        .select_related(
            "student",
            "organization",
            "industry_mentor",
            "faculty_adviser",
        )
        .order_by("-created_at", "-pk")
    )


def _placement_ids(placements):
    """
    PURPOSE:
        Extract primary keys from an already-authorized placement list.

    RETURNS:
        List of placement IDs.
    """

    return [
        placement.pk
        for placement in placements
    ]


def _aggregate_progress(placements):
    """
    PURPOSE:
        Reuse the canonical progress service for each authorized placement.

    RETURNS:
        Decimal totals for required, approved, pending, rejected,
        and remaining hours.

    BUSINESS RULE:
        No approval rule is recalculated here. Phase 4's progress service
        is the sole authority for hour classification.
    """

    totals = {
        "required_hours": Decimal("0.00"),
        "approved_hours": Decimal("0.00"),
        "pending_hours": Decimal("0.00"),
        "rejected_hours": Decimal("0.00"),
        "remaining_hours": Decimal("0.00"),
    }

    for placement in placements:
        progress = calculate_placement_progress(placement)

        for key in totals:
            totals[key] += Decimal(progress[key])

    return totals


# ============================================================
# SHARED PROGRESS CHARTS
# ============================================================

def _hours_status_chart(placements):
    """
    PURPOSE:
        Generate a chart of completed rendered hours by approval status.

    BUSINESS RULE:
        Reuses Phase 4 approved/pending/rejected hour calculations.

    IMPORTANT:
        Remaining required hours are not added to this chart because
        they overlap with pending and rejected rendered hours.
    """

    totals = _aggregate_progress(placements)

    return _chart(
        chart_id="rendered_hours_by_approval_status",
        title="Rendered Hours by Approval Status",
        chart_type="doughnut",
        labels=["Approved", "Pending", "Rejected"],
        datasets=[{
            "label": "Rendered hours",
            "data": [
                _number(totals["approved_hours"]),
                _number(totals["pending_hours"]),
                _number(totals["rejected_hours"]),
            ],
        }],
        description=(
            "Completed rendered attendance hours grouped by the authoritative "
            "Phase 4 approval rules. Incomplete sessions contribute zero."
        ),
        unit="hours",
        source=(
            "app.services.progress_service."
            "calculate_placement_progress"
        ),
        notes=[
            "Remaining required hours are not included in this chart because "
            "they overlap with pending and rejected rendered hours."
        ],
    )


def _progress_by_placement_chart(placements):
    """
    PURPOSE:
        Produce a bar chart comparing approved and remaining required hours
        for each authorized placement.

    PARAMETERS:
        placements:
            Already-scoped placements.

    RETURNS:
        Chart payload and truncation metadata.

    PERFORMANCE:
        Displays at most MAX_PLACEMENT_CHART_ITEMS placements.
    """

    visible = placements[:MAX_PLACEMENT_CHART_ITEMS]

    labels = []
    approved_values = []
    remaining_values = []

    for placement in visible:
        name = placement.student.get_full_name().strip()
        name = name or placement.student.username

        labels.append(
            f"{name} — {placement.organization.name}"
        )

        progress = calculate_placement_progress(placement)

        approved_values.append(
            _number(progress["approved_hours"])
        )

        remaining_values.append(
            _number(progress["remaining_hours"])
        )

    chart = _chart(
        chart_id="approved_and_remaining_hours_by_placement",
        title="Approved and Remaining Hours by Placement",
        chart_type="bar",
        labels=labels,
        datasets=[
            {
                "label": "Approved hours",
                "data": approved_values,
            },
            {
                "label": "Remaining required hours",
                "data": remaining_values,
            },
        ],
        description=(
            "Compares officially approved hours with hours still required "
            "for each placement. Remaining hours are capped at zero."
        ),
        unit="hours",
        source=(
            "app.services.progress_service."
            "calculate_placement_progress"
        ),
        notes=[
            "Remaining hours equal max(required hours minus approved hours, 0).",
        ],
    )

    chart["metadata"] = {
        "total_items": len(placements),
        "items_returned": len(visible),
        "items_truncated": (
            len(placements) > MAX_PLACEMENT_CHART_ITEMS
        ),
    }

    return {
        "chart": chart,
        "total_items": len(placements),
        "items_truncated": (
            len(placements) > MAX_PLACEMENT_CHART_ITEMS
        ),
    }


def _risk_distribution_chart(placements):
    """
    PURPOSE:
        Count authorized placements by Phase 7.2 risk classification.

    BUSINESS RULE:
        Each classification comes from calculate_placement_risk().
        This function does not invent or reinterpret risk thresholds.
    """

    counts = {
        value: 0
        for value, _label in RISK_STATUS_CHOICES
    }

    for placement in placements:
        assessment = calculate_placement_risk(placement)
        classification = assessment["classification"]

        if classification in counts:
            counts[classification] += 1

    return _chart(
        chart_id="placement_risk_distribution",
        title="Placement Risk Distribution",
        chart_type="doughnut",
        labels=[
            label
            for _value, label in RISK_STATUS_CHOICES
        ],
        datasets=[{
            "label": "Placements",
            "data": [
                counts[value]
                for value, _label in RISK_STATUS_CHOICES
            ],
        }],
        description=(
            "Counts placements by the existing Phase 7.2 risk assessment. "
            "Unconfigured thresholds remain visible as their own category."
        ),
        unit="placements",
        source="app.services.risk_service.calculate_placement_risk",
    )


def _status_chart_for_placements(
    *,
    chart_id,
    title,
    model,
    choices,
    placement_ids,
    dataset_label,
    description,
    source,
    extra_filter=None,
):
    """
    PURPOSE:
        Create a status chart restricted to a supplied authorized placement list.

    PARAMETERS:
        model:
            Django model containing the status field.
        placement_ids:
            Already-authorized placement IDs.
        extra_filter:
            Optional additional ORM filters.

    RETURNS:
        Chart.js-compatible doughnut chart.
    """

    queryset = model.objects.filter(
        placement_id__in=placement_ids
    )

    if extra_filter:
        queryset = queryset.filter(**extra_filter)

    return _status_chart(
        chart_id=chart_id,
        title=title,
        queryset=queryset,
        choices=choices,
        dataset_label=dataset_label,
        description=description,
        source=source,
    )


# ============================================================
# STUDENT CHART DATA
# ============================================================

def _build_student_charts(student):
    """
    PURPOSE:
        Build charts using only the authenticated Student's records.

    CHARTS:
        1. Rendered hours by approval status.
        2. Attendance status.
        3. Weekly report status.
        4. Milestone status.
        5. Student's milestone submission status.
        6. Approved and remaining hours by placement.
    """

    require_student_dashboard_access(student)

    placements = _accessible_placements(student)
    ids = _placement_ids(placements)

    submission_queryset = MilestoneSubmission.objects.filter(
        milestone__placement_id__in=ids,
        submitted_by=student,
    )

    return [
        _hours_status_chart(placements),

        _status_chart_for_placements(
            chart_id="attendance_status",
            title="Attendance Status",
            model=Attendance,
            choices=Attendance.STATUS_CHOICES,
            placement_ids=ids,
            dataset_label="Attendance records",
            description=(
                "Attendance records belonging to the Student's own placements."
            ),
            source="Attendance",
        ),

        _status_chart_for_placements(
            chart_id="weekly_report_status",
            title="Weekly Report Status",
            model=WeeklyReport,
            choices=WeeklyReport.STATUS_CHOICES,
            placement_ids=ids,
            dataset_label="Weekly reports",
            description=(
                "Weekly report workflow statuses for the Student's own placements."
            ),
            source="WeeklyReport",
        ),

        _status_chart_for_placements(
            chart_id="milestone_status",
            title="Milestone Status",
            model=Milestone,
            choices=Milestone.STATUS_CHOICES,
            placement_ids=ids,
            dataset_label="Milestones",
            description=(
                "Academic milestone statuses for the Student's own placements."
            ),
            source="Milestone",
        ),

        _status_chart(
            chart_id="milestone_submission_status",
            title="My Milestone Submission Status",
            queryset=submission_queryset,
            choices=MilestoneSubmission.STATUS_CHOICES,
            dataset_label="My submission attempts",
            description=(
                "All submission attempts made by this Student "
                "across their own placements."
            ),
            source=(
                "MilestoneSubmission filtered by submitted_by=request.user"
            ),
        ),

        _progress_by_placement_chart(placements)["chart"],
    ]


# ============================================================
# INDUSTRY MENTOR CHART DATA
# ============================================================

def _build_mentor_charts(mentor):
    """
    PURPOSE:
        Build charts for the authenticated Mentor's assigned placements.

    CHARTS:
        1. Rendered hours by approval status.
        2. Attendance status.
        3. Daily-log status.
        4. Placement risk distribution.
        5. Approved and remaining hours by assigned Student.
        6. Mentor-owned workplace evaluation status.
    """

    require_mentor_dashboard_access(mentor)

    placements = _accessible_placements(mentor)
    ids = _placement_ids(placements)

    return [
        _hours_status_chart(placements),

        _status_chart_for_placements(
            chart_id="attendance_status",
            title="Assigned Students' Attendance Status",
            model=Attendance,
            choices=Attendance.STATUS_CHOICES,
            placement_ids=ids,
            dataset_label="Attendance records",
            description=(
                "Attendance statuses for placements assigned to this Mentor."
            ),
            source="Attendance filtered by assigned placements",
        ),

        _status_chart_for_placements(
            chart_id="daily_log_status",
            title="Assigned Students' Daily-log Status",
            model=DailyLog,
            choices=DailyLog.STATUS_CHOICES,
            placement_ids=ids,
            dataset_label="Daily logs",
            description=(
                "Daily-log statuses for placements assigned to this Mentor."
            ),
            source="DailyLog filtered by assigned placements",
        ),

        _risk_distribution_chart(placements),

        _progress_by_placement_chart(placements)["chart"],

        _status_chart(
            chart_id="workplace_evaluation_status",
            title="My Workplace Evaluation Status",
            queryset=Evaluation.objects.filter(
                placement_id__in=ids,
                placement__industry_mentor=mentor,
                evaluator=mentor,
                evaluation_type="workplace",
            ),
            choices=Evaluation.STATUS_CHOICES,
            dataset_label="My workplace evaluations",
            description=(
                "Only workplace evaluations created by the authenticated "
                "assigned Mentor."
            ),
            source=(
                "Evaluation filtered by evaluator and assigned placement"
            ),
        ),
    ]


# ============================================================
# FACULTY ADVISER CHART DATA
# ============================================================

def _build_adviser_release_readiness_chart(adviser, placements):
    """
    PURPOSE:
        Summarize academic grade-release readiness for advised placements.

    CATEGORIES:
        Released:
            Adviser academic evaluation is finalized and a matching release
            audit event exists.

        Ready for release:
            An Adviser-owned draft exists and Phase 6.5 evidence is ready.

        Blocked:
            No valid released grade exists and release requirements are
            not yet satisfied.

    BUSINESS RULE:
        Readiness is sourced from get_academic_evaluation_evidence().
        This function does not recreate the Phase 6.5 evidence formula.
    """

    placement_ids = _placement_ids(placements)

    evaluations = list(
        Evaluation.objects.filter(
            placement_id__in=placement_ids,
            placement__faculty_adviser=adviser,
            evaluator=adviser,
            evaluation_type="academic",
        ).order_by(
            "placement_id",
            "-updated_at",
            "-pk",
        )
    )

    latest_by_placement = {}

    for evaluation in evaluations:
        latest_by_placement.setdefault(
            evaluation.placement_id,
            evaluation,
        )

    evaluation_ids = [
        str(item.pk)
        for item in latest_by_placement.values()
    ]

    released_ids = set(
        AuditLog.objects.filter(
            entity="Evaluation",
            action="academic_evaluation.grade_released",
            object_id__in=evaluation_ids,
        ).values_list(
            "object_id",
            flat=True,
        )
    )

    counts = {
        "released": 0,
        "ready": 0,
        "blocked": 0,
    }

    for placement in placements:
        evaluation = latest_by_placement.get(placement.pk)

        released = bool(
            evaluation
            and evaluation.status == "finalized"
            and str(evaluation.pk) in released_ids
        )

        if released:
            counts["released"] += 1
            continue

        evidence = get_academic_evaluation_evidence(placement)

        draft_exists = bool(
            evaluation
            and evaluation.status == "draft"
        )

        if draft_exists and evidence["ready_for_release"]:
            counts["ready"] += 1
        else:
            counts["blocked"] += 1

    return _chart(
        chart_id="academic_grade_release_readiness",
        title="Academic Grade-release Readiness",
        chart_type="doughnut",
        labels=[
            "Released",
            "Ready for Release",
            "Blocked",
        ],
        datasets=[{
            "label": "Advised placements",
            "data": [
                counts["released"],
                counts["ready"],
                counts["blocked"],
            ],
        }],
        description=(
            "Placement counts grouped by grade-release state. Readiness uses "
            "the existing Phase 6.5 evidence service and release audit record."
        ),
        unit="placements",
        source=(
            "Phase 6.5 get_academic_evaluation_evidence and AuditLog"
        ),
        notes=[
            "This chart reports readiness only; it does not create, "
            "finalize, or release grades."
        ],
    )


def _build_adviser_charts(adviser):
    """
    PURPOSE:
        Build charts for the authenticated Faculty Adviser's placements.

    CHARTS:
        1. Rendered hours by approval status.
        2. Weekly report status.
        3. Milestone status.
        4. Milestone submission status across assigned placements.
        5. Placement risk distribution.
        6. Approved and remaining hours by placement.
        7. Academic grade-release readiness.
    """

    require_faculty_adviser_dashboard_access(adviser)

    placements = _accessible_placements(adviser)
    ids = _placement_ids(placements)

    submission_queryset = MilestoneSubmission.objects.filter(
        milestone__placement_id__in=ids,
        submitted_by=F("milestone__placement__student"),
    )

    return [
        _hours_status_chart(placements),

        _status_chart_for_placements(
            chart_id="weekly_report_status",
            title="Advised Weekly Report Status",
            model=WeeklyReport,
            choices=WeeklyReport.STATUS_CHOICES,
            placement_ids=ids,
            dataset_label="Weekly reports",
            description=(
                "Weekly report statuses for placements assigned to this Adviser."
            ),
            source="WeeklyReport filtered by advised placements",
        ),

        _status_chart_for_placements(
            chart_id="milestone_status",
            title="Advised Milestone Status",
            model=Milestone,
            choices=Milestone.STATUS_CHOICES,
            placement_ids=ids,
            dataset_label="Milestones",
            description=(
                "Milestone statuses for the Adviser's assigned placements."
            ),
            source="Milestone filtered by advised placements",
        ),

        _status_chart(
            chart_id="milestone_submission_status",
            title="Milestone Submission-attempt Status",
            queryset=submission_queryset,
            choices=MilestoneSubmission.STATUS_CHOICES,
            dataset_label="Submission attempts",
            description=(
                "All submission attempts by the Student assigned to "
                "each advised placement."
            ),
            source=(
                "MilestoneSubmission filtered by advised placement "
                "and assigned Student"
            ),
        ),

        _risk_distribution_chart(placements),

        _progress_by_placement_chart(placements)["chart"],

        _build_adviser_release_readiness_chart(
            adviser,
            placements,
        ),
    ]


# ============================================================
# SYSTEM ADMINISTRATOR CHART DATA
# ============================================================

def _build_admin_account_role_chart():
    """
    PURPOSE:
        Count user accounts by OJT role, including users without a profile.

    RETURNS:
        Doughnut chart containing role counts.
    """

    counts = {
        value: 0
        for value, _label in UserProfile.ROLE_CHOICES
    }

    for row in (
        UserProfile.objects
        .order_by()
        .values("role")
        .annotate(total=Count("pk"))
    ):
        if row["role"] in counts:
            counts[row["role"]] = row["total"]

    labels = [
        label
        for _value, label in UserProfile.ROLE_CHOICES
    ]

    values = [
        counts[value]
        for value, _label in UserProfile.ROLE_CHOICES
    ]

    unassigned = User.objects.filter(
        profile__isnull=True
    ).count()

    labels.append("No OJT Profile")
    values.append(unassigned)

    return _chart(
        chart_id="accounts_by_ojt_role",
        title="Accounts by OJT Role",
        chart_type="doughnut",
        labels=labels,
        datasets=[{
            "label": "User accounts",
            "data": values,
        }],
        description=(
            "Platform account counts grouped by UserProfile role."
        ),
        unit="accounts",
        source="UserProfile and User",
    )


def _build_admin_account_activity_chart():
    """
    PURPOSE:
        Compare active and inactive Django user accounts.

    RETURNS:
        Doughnut chart with account activity counts.
    """

    active = User.objects.filter(
        is_active=True
    ).count()

    inactive = User.objects.filter(
        is_active=False
    ).count()

    return _chart(
        chart_id="account_activity",
        title="Account Activity",
        chart_type="doughnut",
        labels=["Active", "Inactive"],
        datasets=[{
            "label": "User accounts",
            "data": [active, inactive],
        }],
        description="Counts Django accounts by the is_active flag.",
        unit="accounts",
        source="User",
    )


def _build_admin_organization_chart():
    """
    PURPOSE:
        Compare active and inactive organizations.

    RETURNS:
        Doughnut chart with organization activity counts.
    """

    active = Organization.objects.filter(
        is_active=True
    ).count()

    inactive = Organization.objects.filter(
        is_active=False
    ).count()

    return _chart(
        chart_id="organization_activity",
        title="Organization Activity",
        chart_type="doughnut",
        labels=["Active", "Inactive"],
        datasets=[{
            "label": "Organizations",
            "data": [active, inactive],
        }],
        description="Organization counts grouped by is_active.",
        unit="organizations",
        source="Organization",
    )


def _build_admin_placement_chart():
    """
    PURPOSE:
        Count platform placements by their declared workflow status.

    RETURNS:
        Bar chart with placement status totals.
    """

    labels, values = _status_counts(
        InternshipPlacement.objects.all(),
        InternshipPlacement.STATUS_CHOICES,
    )

    return _chart(
        chart_id="placement_status",
        title="Internship Placement Status",
        chart_type="bar",
        labels=labels,
        datasets=[{
            "label": "Placements",
            "data": values,
        }],
        description=(
            "Platform placement counts grouped by placement status."
        ),
        unit="placements",
        source="InternshipPlacement",
    )


def _build_admin_audit_trend_chart():
    """
    PURPOSE:
        Count audit events per day for the most recent seven calendar days.

    RETURNS:
        Line-chart-compatible date labels and event counts.

    SECURITY:
        Only aggregate counts are returned. Actor identities, object IDs,
        and AuditLog.details are not included in this dataset.
    """

    today = timezone.localdate()

    first_day = today - timedelta(
        days=AUDIT_TREND_DAYS - 1
    )

    counts = {
        first_day + timedelta(days=offset): 0
        for offset in range(AUDIT_TREND_DAYS)
    }

    rows = (
        AuditLog.objects
        .filter(
            created_at__date__gte=first_day,
            created_at__date__lte=today,
        )
        .order_by()
        .values("created_at__date")
        .annotate(total=Count("pk"))
    )

    for row in rows:
        event_date = row["created_at__date"]

        if event_date in counts:
            counts[event_date] = row["total"]

    return _chart(
        chart_id="audit_events_last_seven_days",
        title="Audit Activity — Last Seven Days",
        chart_type="line",
        labels=[
            day.isoformat()
            for day in counts
        ],
        datasets=[{
            "label": "Audit events",
            "data": list(counts.values()),
        }],
        description=(
            "Daily audit-event counts for the last seven local calendar days."
        ),
        unit="events",
        source="AuditLog grouped by created_at date",
        notes=[
            "This is an aggregate trend; raw audit details are not returned.",
        ],
    )


def _build_admin_charts():
    """
    PURPOSE:
        Build platform-level charts for the System Administrator.

    RETURNS:
        Account, organization, placement, and audit charts.

    SECURITY:
        Does not query or chart individual student attendance,
        daily logs, milestone submissions, or evaluation scores.
    """

    return [
        _build_admin_account_role_chart(),
        _build_admin_account_activity_chart(),
        _build_admin_organization_chart(),
        _build_admin_placement_chart(),
        _build_admin_audit_trend_chart(),
    ]


# ============================================================
# PUBLIC ROLE-AWARE ENTRY POINT
# ============================================================

def build_dashboard_chart_data(user):
    """
    PURPOSE:
        Return chart datasets for the authenticated user's OJT role.

    PARAMETERS:
        user:
            Authenticated Django user.

    RETURNS:
        Dictionary containing role, generated_at, and charts.

    SECURITY:
        Calls the existing role-specific dashboard authorization checks.
        Operational charts are built only from role-accessible placements.
        System Administrator receives platform aggregates only.

    IMPORTANT:
        The browser receives already-calculated values. It must not
        reproduce progress, risk, scoring, or release-readiness formulas.
    """

    if not user or not getattr(user, "is_authenticated", False):
        raise ChartDataAccessError(
            "Authentication is required."
        )

    role = get_user_role(user)

    try:
        if role == ROLE_STUDENT:
            charts = _build_student_charts(user)

        elif role == ROLE_INDUSTRY_MENTOR:
            charts = _build_mentor_charts(user)

        elif role == ROLE_FACULTY_ADVISER:
            charts = _build_adviser_charts(user)

        elif role == ROLE_SYSTEM_ADMIN:
            require_system_admin_dashboard_access(user)
            charts = _build_admin_charts()

        else:
            raise ChartDataAccessError(
                "The account does not have a supported OJT dashboard role."
            )

    except ChartDataAccessError:
        raise

    except Exception as exc:
        # Preserve permission failures as a controlled access response.
        # Unexpected programming/database errors are not hidden here.
        from .dashboard_service import StudentDashboardAccessError
        from .mentor_dashboard_service import MentorDashboardAccessError
        from .staff_dashboard_service import StaffDashboardAccessError

        if isinstance(
            exc,
            (
                StudentDashboardAccessError,
                MentorDashboardAccessError,
                StaffDashboardAccessError,
            ),
        ):
            raise ChartDataAccessError(str(exc)) from exc

        raise

    return {
        "role": role,
        "generated_at": timezone.now().isoformat(),
        "chart_format": "chartjs_data_v1",
        "charts": charts,
    }
