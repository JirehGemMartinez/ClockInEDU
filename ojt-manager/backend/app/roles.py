from .models import UserProfile


# Central role identifiers
ROLE_STUDENT = "student"
ROLE_INDUSTRY_MENTOR = "industry_mentor"
ROLE_FACULTY_ADVISER = "faculty_adviser"
ROLE_SYSTEM_ADMIN = "system_admin"


# All valid roles defined in the UserProfile model
VALID_ROLES = {
    role_value
    for role_value, role_label in UserProfile.ROLE_CHOICES
}


def get_user_role(user):
    """
    Retrieve the OJT role assigned to an authenticated user.

    Returns:
        str: The user's role value.
        None: If the user is unauthenticated or has no profile.
    """

    if not user or not user.is_authenticated:
        return None

    return UserProfile.objects.filter(
        user=user
    ).values_list(
        "role",
        flat=True
    ).first()


def get_role_display(role):
    """
    Convert a role value into its human-readable display name.

    Example:
        industry_mentor -> Industry Mentor
    """

    return dict(UserProfile.ROLE_CHOICES).get(role)


def has_role(user, *allowed_roles):
    """
    Check whether an authenticated user has one of the specified roles.

    This is an identification helper, not yet an access-control mechanism.
    """

    user_role = get_user_role(user)

    return user_role in allowed_roles


def is_valid_role(role):
    """
    Check whether a role value exists in the project's role definitions.
    """

    return role in VALID_ROLES