from .roles import VALID_ROLES, get_user_role


# ============================================================
# ROLE PERMISSION REGISTRY
# ============================================================

ROLE_PERMISSIONS = {
    "student": {
        "placement.view_own",
        "attendance.submit",
        "attendance.view_own",
        "daily_log.submit",
        "daily_log.view_own",
        "weekly_report.submit",
        "weekly_report.view_own",
        "milestone.submit",
        "milestone.view_own",
        "progress.view_own",
        "evaluation.view_own",
    },

    "industry_mentor": {
        "placement.view_assigned",
        "attendance.view_assigned",
        "attendance.review",
        "attendance.approve",
        "attendance_correction.review",
        "daily_log.view_assigned",
        "daily_log.review",
        "evaluation.mentor_submit",
        "progress.view_assigned",
    },

    "faculty_adviser": {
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
    },

    "system_admin": {
        "user.manage",
        "organization.manage",
        "placement.manage",
        "system_settings.manage",
        "audit_log.view",
    },
}


# Collect every registered permission.
ALL_PERMISSIONS = frozenset(
    permission
    for permissions in ROLE_PERMISSIONS.values()
    for permission in permissions
)


# ============================================================
# PERMISSION CHECKING
# ============================================================

def has_permission(user, permission):
    """
    Check whether an authenticated user has a permission
    through their assigned OJT role.
    """

    if not user or not user.is_authenticated:
        return False

    role = get_user_role(user)

    if role not in VALID_ROLES:
        return False

    return permission in ROLE_PERMISSIONS.get(role, set())


# ============================================================
# ROLE REQUIREMENT DECORATOR
# ============================================================

def role_required(*allowed_roles):
    """
    Declare which OJT roles may access a Django view.
    RBACMiddleware enforces this declaration.
    """

    if not allowed_roles:
        raise ValueError("At least one role must be specified.")

    invalid_roles = set(allowed_roles) - VALID_ROLES

    if invalid_roles:
        raise ValueError(
            f"Invalid OJT role(s): {', '.join(sorted(invalid_roles))}"
        )

    def decorator(view_func):
        view_func.required_roles = frozenset(allowed_roles)
        return view_func

    return decorator


# ============================================================
# PERMISSION REQUIREMENT DECORATOR
# ============================================================

def permission_required(permission):
    """
    Declare the permission required to access a Django view.
    RBACMiddleware enforces this declaration.
    """

    if permission not in ALL_PERMISSIONS:
        raise ValueError(f"Unknown permission: {permission}")

    def decorator(view_func):
        view_func.required_permission = permission
        return view_func

    return decorator