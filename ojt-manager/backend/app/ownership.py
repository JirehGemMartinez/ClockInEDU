from .models import (
    Attendance,
    AttendanceCorrection,
    DailyLog,
    Evaluation,
    EvaluationScore,
    InternshipPlacement,
    Milestone,
    MilestoneSubmission,
    WeeklyReport,
)

from .roles import (
    ROLE_STUDENT,
    ROLE_INDUSTRY_MENTOR,
    ROLE_FACULTY_ADVISER,
    ROLE_SYSTEM_ADMIN,
    get_user_role,
)


# ============================================================
# RECORD-TO-PLACEMENT RELATIONSHIPS
# ============================================================

RECORD_PLACEMENT_LOOKUPS = {
    Attendance: "placement",
    AttendanceCorrection: "attendance__placement",
    DailyLog: "placement",
    WeeklyReport: "placement",
    Milestone: "placement",
    MilestoneSubmission: "milestone__placement",
    Evaluation: "placement",
    EvaluationScore: "evaluation__placement",
}


# ============================================================
# ACCESSIBLE PLACEMENTS
# ============================================================

def get_accessible_placements(user):
    """
    Return only the placements accessible to the authenticated user.

    Students:
        Placements where they are the student.

    Industry Mentors:
        Placements where they are the assigned mentor.

    Faculty Advisers:
        Placements where they are the assigned adviser.

    System Administrators:
        All placement records for placement administration.
    """

    if not user or not user.is_authenticated:
        return InternshipPlacement.objects.none()

    role = get_user_role(user)

    if role == ROLE_STUDENT:
        return InternshipPlacement.objects.filter(
            student=user
        )

    if role == ROLE_INDUSTRY_MENTOR:
        return InternshipPlacement.objects.filter(
            industry_mentor=user
        )

    if role == ROLE_FACULTY_ADVISER:
        return InternshipPlacement.objects.filter(
            faculty_adviser=user
        )

    if role == ROLE_SYSTEM_ADMIN:
        return InternshipPlacement.objects.all()

    return InternshipPlacement.objects.none()


# ============================================================
# RECORD-LEVEL PLACEMENT RESOLUTION
# ============================================================

def get_record_placement(record):
    """
    Resolve the InternshipPlacement associated with a record.

    Supports direct and indirect relationships, including:

        Attendance -> Placement
        AttendanceCorrection -> Attendance -> Placement
        DailyLog -> Placement
        WeeklyReport -> Placement
        Milestone -> Placement
        MilestoneSubmission -> Milestone -> Placement
        Evaluation -> Placement
        EvaluationScore -> Evaluation -> Placement
    """

    if not record:
        return None

    if isinstance(record, InternshipPlacement):
        return record

    lookup = RECORD_PLACEMENT_LOOKUPS.get(type(record))

    if not lookup:
        return None

    current_object = record

    for field in lookup.split("__"):
        current_object = getattr(
            current_object,
            field,
            None,
        )

        if current_object is None:
            return None

    return current_object


# ============================================================
# VERIFY ACCESS TO A SPECIFIC RECORD
# ============================================================

def can_access_record(user, record):
    """
    Verify whether the authenticated user is associated with
    the placement containing the requested record.

    This function verifies record ownership/assignment.
    It does not replace the permission checks from Task 3.4.
    """

    if not user or not user.is_authenticated:
        return False

    if not record:
        return False

    placement = get_record_placement(record)

    if not placement:
        return False

    # System administrators can manage placement records,
    # but are not automatically granted access to operational
    # student records through this ownership helper.
    if (
        get_user_role(user) == ROLE_SYSTEM_ADMIN
        and not isinstance(record, InternshipPlacement)
    ):
        return False

    return get_accessible_placements(user).filter(
        pk=placement.pk
    ).exists()


# ============================================================
# FILTER QUERYSETS BY USER OWNERSHIP
# ============================================================

def filter_queryset_for_user(queryset, user):
    """
    Restrict a Django QuerySet to records associated with
    placements accessible to the authenticated user.

    Unknown models are denied by default.
    """

    if not user or not user.is_authenticated:
        return queryset.none()

    model = queryset.model

    accessible_placements = get_accessible_placements(user)

    # InternshipPlacement has its own ownership relationships.
    if model == InternshipPlacement:
        return queryset.filter(
            pk__in=accessible_placements.values("pk")
        )

    # System administrators do not automatically access
    # operational student records.
    if get_user_role(user) == ROLE_SYSTEM_ADMIN:
        return queryset.none()

    # Find the relationship between the record and placement.
    lookup = RECORD_PLACEMENT_LOOKUPS.get(model)

    if not lookup:
        return queryset.none()

    return queryset.filter(
        **{
            f"{lookup}__in": accessible_placements.values("pk")
        }
    )