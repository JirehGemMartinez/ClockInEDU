import hashlib
import json

from django.contrib.auth import (
    authenticate,
    login,
    logout,
    update_session_auth_hash,
)
from django.contrib.auth.forms import PasswordChangeForm
from django.core.cache import cache
from django.http import JsonResponse
from django.middleware.csrf import get_token
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_POST

from .models import (
    Attendance,
    DailyLog,
    InternshipPlacement,
    UserProfile,
)

from .ownership import filter_queryset_for_user
from .permissions import has_permission, role_required
from .roles import (
    ROLE_STUDENT,
    ROLE_INDUSTRY_MENTOR,
    ROLE_FACULTY_ADVISER,
    ROLE_SYSTEM_ADMIN,
    get_user_role,
    get_role_display,
)


# Five incorrect password attempts for the same username/IP pair
# trigger a temporary 15-minute cooldown.

LOGIN_FAILURE_LIMIT = 5
LOGIN_FAILURE_WINDOW = 15 * 60


def read_request_data(request):
    """Read JSON or standard form-encoded request data."""

    if request.content_type == "application/json":
        try:
            data = json.loads(request.body or b"{}")
        except (json.JSONDecodeError, UnicodeDecodeError):
            return None

        return data if isinstance(data, dict) else None

    return request.POST


def serialize_user(user):
    """
    Return safe user information, including the assigned OJT role.
    """

    role = get_user_role(user)

    return {
        "id": user.pk,
        "username": user.username,
        "email": user.email,
        "first_name": user.first_name,
        "last_name": user.last_name,
        "role": role,
        "role_display": get_role_display(role),
    }


def get_login_attempt_key(request, username):
    """Create a cache key without storing the raw username or IP address."""

    ip_address = request.META.get("REMOTE_ADDR", "unknown")

    identifier = f"{username.casefold()}|{ip_address}"

    digest = hashlib.sha256(
        identifier.encode("utf-8")
    ).hexdigest()

    return f"ojt_login_fail:{digest}"


def register_failed_login(key):
    """Increment a failed-login counter while retaining its original expiry."""

    if cache.add(
        key,
        1,
        timeout=LOGIN_FAILURE_WINDOW
    ):
        return 1

    try:
        return cache.incr(key)

    except ValueError:
        # The key may have expired between the initial check and increment.
        cache.set(
            key,
            1,
            timeout=LOGIN_FAILURE_WINDOW
        )

        return 1


def password_form_errors(form):
    """Return password form validation errors in a frontend-friendly shape."""

    return {
        field: [
            error["message"]
            for error in errors
        ]
        for field, errors in form.errors.get_json_data().items()
    }


@require_GET
@ensure_csrf_cookie
def csrf_token(request):
    """Provide a CSRF token for frontend Fetch requests."""

    return JsonResponse({
        "csrfToken": get_token(request)
    })


@require_POST
def login_view(request):
    """Authenticate a user, apply login throttling, and establish a session."""

    data = read_request_data(request)

    if data is None:
        return JsonResponse({
            "detail": "Invalid request data."
        }, status=400)

    username = str(data.get("username", "")).strip()
    password = data.get("password", "")

    if not username or not isinstance(password, str) or not password:
        return JsonResponse({
            "detail": "Username and password are required."
        }, status=400)

    # Generate a unique key for the username and requesting IP address.
    attempt_key = get_login_attempt_key(
        request,
        username
    )

    failed_attempts = cache.get(
        attempt_key,
        0
    )

    # Reject login attempts during the cooldown period.
    if failed_attempts >= LOGIN_FAILURE_LIMIT:
        response = JsonResponse({
            "detail": "Too many failed login attempts. Please try again later.",
            "retry_after": LOGIN_FAILURE_WINDOW,
        }, status=429)

        response["Retry-After"] = str(LOGIN_FAILURE_WINDOW)

        return response

    # Authenticate the submitted credentials.
    user = authenticate(
        request,
        username=username,
        password=password,
    )

    # Invalid credentials increase the failed-login counter.
    if user is None:
        failed_attempts = register_failed_login(
            attempt_key
        )

        if failed_attempts >= LOGIN_FAILURE_LIMIT:
            return JsonResponse({
                "detail": "Invalid username or password. Too many failed attempts; try again later.",
                "retry_after": LOGIN_FAILURE_WINDOW,
            }, status=401)

        return JsonResponse({
            "detail": "Invalid username or password."
        }, status=401)

    # Correct credentials reset the counter.
    cache.delete(attempt_key)

    # Accounts must have an assigned OJT role before login.
    profile = UserProfile.objects.filter(
        user=user
    ).first()

    if profile is None:
        return JsonResponse({
            "detail": (
                "Your account has not been assigned an OJT role. "
                "Contact the system administrator."
            )
        }, status=403)

    # Django manages session creation and session-key rotation.
    login(request, user)

    return JsonResponse({
        "success": True,
        "message": "Login successful.",
        "user": serialize_user(user),
    }, status=200)


@require_POST
def change_password_view(request):
    """Change the current user's password after validating the old password."""

    # Only authenticated users may change their passwords.
    if not request.user.is_authenticated:
        return JsonResponse({
            "detail": "Authentication required."
        }, status=401)

    data = read_request_data(request)

    if data is None:
        return JsonResponse({
            "detail": "Invalid request data."
        }, status=400)

    # Django's PasswordChangeForm checks:
    # 1. The old password is correct.
    # 2. Both new passwords match.
    # 3. The new password passes AUTH_PASSWORD_VALIDATORS.
    form = PasswordChangeForm(
        user=request.user,
        data={
            "old_password": data.get("old_password", ""),
            "new_password1": data.get("new_password1", ""),
            "new_password2": data.get("new_password2", ""),
        },
    )

    if not form.is_valid():
        return JsonResponse({
            "success": False,
            "detail": "Password change failed. Check the supplied password details.",
            "errors": password_form_errors(form),
        }, status=400)

    # Save the new password using Django's password hashing system.
    updated_user = form.save()

    # Keep the current session authenticated after the password hash changes.
    update_session_auth_hash(
        request,
        updated_user
    )

    return JsonResponse({
        "success": True,
        "message": "Password changed successfully.",
    }, status=200)


@require_GET
def current_user(request):
    """Return the currently authenticated account."""

    if not request.user.is_authenticated:
        return JsonResponse({
            "detail": "Authentication required."
        }, status=401)

    profile = UserProfile.objects.filter(
        user=request.user
    ).first()

    if profile is None:
        return JsonResponse({
            "detail": "Account role configuration is missing."
        }, status=403)

    return JsonResponse({
        "authenticated": True,
        "user": serialize_user(request.user),
    })


@require_POST
def logout_view(request):
    """Destroy the current authenticated session."""

    logout(request)

    return JsonResponse({
        "success": True,
        "message": "Logout successful.",
    })


# PROTECTED RESOURCE ENDPOINTS


PLACEMENT_READ_PERMISSIONS = {
    ROLE_STUDENT: "placement.view_own",
    ROLE_INDUSTRY_MENTOR: "placement.view_assigned",
    ROLE_FACULTY_ADVISER: "placement.view_advised",
    ROLE_SYSTEM_ADMIN: "placement.manage",
}

ATTENDANCE_READ_PERMISSIONS = {
    ROLE_STUDENT: "attendance.view_own",
    ROLE_INDUSTRY_MENTOR: "attendance.view_assigned",
    ROLE_FACULTY_ADVISER: "attendance.view_advised",
}

DAILY_LOG_READ_PERMISSIONS = {
    ROLE_STUDENT: "daily_log.view_own",
    ROLE_INDUSTRY_MENTOR: "daily_log.view_assigned",
}


def authorize_resource_access(request, permission_map):
    """
    Check authentication and the specific resource permission.

    Returns a JsonResponse when access is denied.
    Returns None when access is permitted.
    """

    if not request.user.is_authenticated:
        return JsonResponse(
            {
                "success": False,
                "detail": "Authentication required.",
            },
            status=401,
        )

    role = get_user_role(request.user)
    required_permission = permission_map.get(role)

    if (
        required_permission is None
        or not has_permission(request.user, required_permission)
    ):
        return JsonResponse(
            {
                "success": False,
                "detail": "You are not authorized to access this resource.",
            },
            status=403,
        )

    return None


# ============================================================
# SERIALIZERS
# ============================================================

def serialize_placement(placement):
    return {
        "id": placement.pk,
        "student": placement.student.username,
        "organization": placement.organization.name,
        "industry_mentor": placement.industry_mentor.username,
        "faculty_adviser": placement.faculty_adviser.username,
        "required_hours": str(placement.required_hours),
        "start_date": placement.start_date.isoformat(),
        "end_date": (
            placement.end_date.isoformat()
            if placement.end_date else None
        ),
        "status": placement.status,
    }


def serialize_attendance(attendance):
    return {
        "id": attendance.pk,
        "placement_id": attendance.placement_id,
        "student": attendance.placement.student.username,
        "work_date": attendance.work_date.isoformat(),
        "clock_in": (
            attendance.clock_in.isoformat()
            if attendance.clock_in else None
        ),
        "clock_out": (
            attendance.clock_out.isoformat()
            if attendance.clock_out else None
        ),
        "rendered_hours": str(attendance.rendered_hours),
        "status": attendance.status,
        "remarks": attendance.remarks,
    }


def serialize_daily_log(daily_log):
    return {
        "id": daily_log.pk,
        "placement_id": daily_log.placement_id,
        "student": daily_log.placement.student.username,
        "work_date": daily_log.work_date.isoformat(),
        "task_description": daily_log.task_description,
        "status": daily_log.status,
        "reviewer_remarks": daily_log.reviewer_remarks,
    }


# ============================================================
# PROTECTED PLACEMENT ENDPOINTS
# ============================================================

@role_required(
    ROLE_STUDENT,
    ROLE_INDUSTRY_MENTOR,
    ROLE_FACULTY_ADVISER,
    ROLE_SYSTEM_ADMIN,
)
@require_GET
def placement_list(request):
    """
    GET /api/auth/placements/

    Returns placements within the authenticated user's scope.
    """

    error = authorize_resource_access(
        request,
        PLACEMENT_READ_PERMISSIONS,
    )

    if error:
        return error

    placements = filter_queryset_for_user(
        InternshipPlacement.objects.select_related(
            "student",
            "organization",
            "industry_mentor",
            "faculty_adviser",
        ).order_by("-created_at"),
        request.user,
    )

    results = [
        serialize_placement(placement)
        for placement in placements
    ]

    return JsonResponse({
        "success": True,
        "count": len(results),
        "results": results,
    })


@role_required(
    ROLE_STUDENT,
    ROLE_INDUSTRY_MENTOR,
    ROLE_FACULTY_ADVISER,
    ROLE_SYSTEM_ADMIN,
)
@require_GET
def placement_detail(request, record_id):
    """
    GET /api/auth/placements/<record_id>/

    Returns one placement only when it belongs to the
    authenticated user's permitted scope.
    """

    error = authorize_resource_access(
        request,
        PLACEMENT_READ_PERMISSIONS,
    )

    if error:
        return error

    placement = filter_queryset_for_user(
        InternshipPlacement.objects.select_related(
            "student",
            "organization",
            "industry_mentor",
            "faculty_adviser",
        ),
        request.user,
    ).filter(pk=record_id).first()

    if placement is None:
        return JsonResponse(
            {
                "success": False,
                "detail": "Placement not found.",
            },
            status=404,
        )

    return JsonResponse({
        "success": True,
        "result": serialize_placement(placement),
    })


# ============================================================
# PROTECTED ATTENDANCE ENDPOINTS
# ============================================================

@role_required(
    ROLE_STUDENT,
    ROLE_INDUSTRY_MENTOR,
    ROLE_FACULTY_ADVISER,
)
@require_GET
def attendance_list(request):
    """
    GET /api/auth/attendance/

    Returns attendance records within the user's placement scope.
    """

    error = authorize_resource_access(
        request,
        ATTENDANCE_READ_PERMISSIONS,
    )

    if error:
        return error

    attendance_records = filter_queryset_for_user(
        Attendance.objects.select_related(
            "placement",
            "placement__student",
        ).order_by("-work_date"),
        request.user,
    )

    results = [
        serialize_attendance(record)
        for record in attendance_records
    ]

    return JsonResponse({
        "success": True,
        "count": len(results),
        "results": results,
    })


@role_required(
    ROLE_STUDENT,
    ROLE_INDUSTRY_MENTOR,
    ROLE_FACULTY_ADVISER,
)
@require_GET
def attendance_detail(request, record_id):
    """
    GET /api/auth/attendance/<record_id>/

    Returns an attendance record only if it belongs to
    the user's permitted placement scope.
    """

    error = authorize_resource_access(
        request,
        ATTENDANCE_READ_PERMISSIONS,
    )

    if error:
        return error

    attendance = filter_queryset_for_user(
        Attendance.objects.select_related(
            "placement",
            "placement__student",
        ),
        request.user,
    ).filter(pk=record_id).first()

    if attendance is None:
        return JsonResponse(
            {
                "success": False,
                "detail": "Attendance record not found.",
            },
            status=404,
        )

    return JsonResponse({
        "success": True,
        "result": serialize_attendance(attendance),
    })


# ============================================================
# PROTECTED DAILY LOG ENDPOINTS
# ============================================================

@role_required(
    ROLE_STUDENT,
    ROLE_INDUSTRY_MENTOR,
)
@require_GET
def daily_log_list(request):
    """
    GET /api/auth/daily-logs/

    Students see their own daily logs.
    Industry Mentors see logs belonging to assigned students.
    """

    error = authorize_resource_access(
        request,
        DAILY_LOG_READ_PERMISSIONS,
    )

    if error:
        return error

    daily_logs = filter_queryset_for_user(
        DailyLog.objects.select_related(
            "placement",
            "placement__student",
        ).order_by("-work_date"),
        request.user,
    )

    results = [
        serialize_daily_log(record)
        for record in daily_logs
    ]

    return JsonResponse({
        "success": True,
        "count": len(results),
        "results": results,
    })


@role_required(
    ROLE_STUDENT,
    ROLE_INDUSTRY_MENTOR,
)
@require_GET
def daily_log_detail(request, record_id):
    """
    GET /api/auth/daily-logs/<record_id>/

    Returns a daily log only if it belongs to
    the user's permitted placement scope.
    """

    error = authorize_resource_access(
        request,
        DAILY_LOG_READ_PERMISSIONS,
    )

    if error:
        return error

    daily_log = filter_queryset_for_user(
        DailyLog.objects.select_related(
            "placement",
            "placement__student",
        ),
        request.user,
    ).filter(pk=record_id).first()

    if daily_log is None:
        return JsonResponse(
            {
                "success": False,
                "detail": "Daily log not found.",
            },
            status=404,
        )

    return JsonResponse({
        "success": True,
        "result": serialize_daily_log(daily_log),
    })