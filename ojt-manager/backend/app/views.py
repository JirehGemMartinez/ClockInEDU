# ============================================================
# STANDARD LIBRARY
# ============================================================

import hashlib
import json
from decimal import Decimal


# ============================================================
# DJANGO IMPORTS
# ============================================================

from django.contrib.auth import (
    authenticate,
    login,
    logout,
    update_session_auth_hash,
)
from django.contrib.auth.forms import PasswordChangeForm
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.http import FileResponse, JsonResponse
from django.middleware.csrf import get_token
from django.utils.dateparse import parse_date
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import (
    require_GET,
    require_POST,
    require_http_methods,
)


# ============================================================
# APPLICATION MODELS
# ============================================================

from .models import (
    Attendance,
    DailyLog,
    InternshipPlacement,
    Milestone,
    MilestoneSubmission,
    UserProfile,
    WeeklyReport,
)

from .services.milestone_submission_service import (
    submit_milestone_submission,

    UnauthorizedMilestoneSubmissionAction,
    MilestoneForSubmissionNotFoundError,
    InvalidMilestoneSubmissionError,
    MilestoneSubmissionConflictError,
)


# ============================================================
# APPLICATION UTILITIES
# ============================================================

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


# ============================================================
# APPLICATION SERVICES
# ============================================================

from .services.approval_service import (
    review_attendance,
    review_daily_log,
    UnauthorizedReviewAction,
    ReviewRecordNotFoundError,
    ReviewAlreadyCompletedError,
    IncompleteAttendanceReviewError,
    InvalidReviewDecisionError,
    RejectionCommentRequiredError,
)

from .services.attendance_service import (
    clock_in,
    clock_out,
    UnauthorizedAttendanceAction,
    InvalidPlacementError,
    OutsidePlacementPeriodError,
    AttendanceAlreadyExistsError,
    AttendanceNotFoundError,
    AlreadyClockedOutError,
    InvalidAttendanceStateError,
)

from .services.daily_log_service import (
    submit_daily_log,
    UnauthorizedDailyLogAction,
    AttendanceNotFoundError as DailyLogAttendanceNotFoundError,
    IncompleteAttendanceError,
    InvalidDailyLogDescriptionError,
    DailyLogAlreadyExistsError,
)

from .services.progress_service import calculate_placement_progress

from .services.weekly_report_service import (
    submit_weekly_report,
    review_weekly_report,
    UnauthorizedWeeklyReportAction,
    WeeklyReportPlacementNotFoundError,
    InvalidReportingPeriodError,
    DuplicateWeeklyReportError,
    WeeklyReportNotFoundError,
    WeeklyReportAlreadyReviewedError,
    InvalidWeeklyReportDecisionError,
    WeeklyReportRemarksRequiredError,
)

from .services.milestone_service import (
    create_milestone,
    update_milestone,
    cancel_milestone,

    UnauthorizedMilestoneAction,
    MilestonePlacementNotFoundError,
    MilestoneNotFoundError,
    InvalidMilestoneDataError,
    MilestoneStateConflictError,
)


# ============================================================
# AUTHENTICATION CONFIGURATION
# ============================================================

LOGIN_FAILURE_LIMIT = 5
LOGIN_FAILURE_WINDOW = 15 * 60


# ============================================================
# SHARED REQUEST HELPERS
# ============================================================

def read_request_data(request):
    """Read JSON or standard form-encoded request data."""

    if request.content_type == "application/json":
        try:
            data = json.loads(request.body or b"{}")
        except (json.JSONDecodeError, UnicodeDecodeError):
            return None

        return data if isinstance(data, dict) else None

    return request.POST


def api_error(message, status):
    """Return a consistent API error response."""

    return JsonResponse(
        {
            "success": False,
            "detail": message,
        },
        status=status,
    )


def parse_positive_integer(value):
    """Convert a positive integer input or return None."""

    try:
        result = int(value)
    except (TypeError, ValueError):
        return None

    return result if result > 0 else None


def serialize_progress(progress):
    """Convert Decimal values into JSON-compatible strings."""

    return {
        key: str(value) if isinstance(value, Decimal) else value
        for key, value in progress.items()
    }


# ============================================================
# USER SERIALIZATION
# ============================================================

def serialize_user(user):
    """Return safe user information, including the assigned OJT role."""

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


# ============================================================
# LOGIN THROTTLING
# ============================================================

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


# ============================================================
# CSRF ENDPOINT
# ============================================================

@require_GET
@ensure_csrf_cookie
def csrf_token(request):
    """Provide a CSRF token for frontend Fetch requests."""

    return JsonResponse({
        "csrfToken": get_token(request)
    })


# ============================================================
# LOGIN ENDPOINT
# ============================================================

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

    attempt_key = get_login_attempt_key(
        request,
        username
    )

    failed_attempts = cache.get(
        attempt_key,
        0
    )

    if failed_attempts >= LOGIN_FAILURE_LIMIT:
        response = JsonResponse({
            "detail": "Too many failed login attempts. Please try again later.",
            "retry_after": LOGIN_FAILURE_WINDOW,
        }, status=429)

        response["Retry-After"] = str(LOGIN_FAILURE_WINDOW)

        return response

    user = authenticate(
        request,
        username=username,
        password=password,
    )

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

    cache.delete(attempt_key)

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

    login(request, user)

    return JsonResponse({
        "success": True,
        "message": "Login successful.",
        "user": serialize_user(user),
    }, status=200)


# ============================================================
# PASSWORD CHANGE ENDPOINT
# ============================================================

@require_POST
def change_password_view(request):
    """Change the current user's password after validating the old password."""

    if not request.user.is_authenticated:
        return JsonResponse({
            "detail": "Authentication required."
        }, status=401)

    data = read_request_data(request)

    if data is None:
        return JsonResponse({
            "detail": "Invalid request data."
        }, status=400)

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

    updated_user = form.save()

    update_session_auth_hash(
        request,
        updated_user
    )

    return JsonResponse({
        "success": True,
        "message": "Password changed successfully.",
    }, status=200)


# ============================================================
# CURRENT USER ENDPOINT
# ============================================================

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


# ============================================================
# LOGOUT ENDPOINT
# ============================================================

@require_POST
def logout_view(request):
    """Destroy the current authenticated session."""

    logout(request)

    return JsonResponse({
        "success": True,
        "message": "Logout successful.",
    })


# ============================================================
# RESOURCE PERMISSION MAPS
# ============================================================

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

PROGRESS_READ_PERMISSIONS = {
    ROLE_STUDENT: "progress.view_own",
    ROLE_INDUSTRY_MENTOR: "progress.view_assigned",
    ROLE_FACULTY_ADVISER: "progress.view_assigned",
}


# ============================================================
# RESOURCE ACCESS AUTHORIZATION
# ============================================================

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
        "break_deduction_minutes": attendance.break_deduction_minutes,
        "rendered_hours": str(attendance.rendered_hours),
        "status": attendance.status,
        "reviewed_by": (
            attendance.reviewed_by.username
            if attendance.reviewed_by else None
        ),
        "reviewed_at": (
            attendance.reviewed_at.isoformat()
            if attendance.reviewed_at else None
        ),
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
        "reviewed_by": (
            daily_log.reviewed_by.username
            if daily_log.reviewed_by else None
        ),
        "reviewed_at": (
            daily_log.reviewed_at.isoformat()
            if daily_log.reviewed_at else None
        ),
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
@require_http_methods(["GET", "POST"])
def daily_log_list(request):
    """
    GET /api/auth/daily-logs/

    Students see their own daily logs.
    Industry Mentors see logs belonging to assigned students.

    POST requests are reserved for Student daily-log submission.
    """

    # --------------------------------------------------------
    # POST: STUDENT DAILY-LOG SUBMISSION
    # --------------------------------------------------------

    if request.method == "POST":
        error = authorize_resource_access(
            request,
            {ROLE_STUDENT: "daily_log.submit"},
        )

        if error:
            return error

        data = read_request_data(request)

        if data is None:
            return api_error("Invalid request data.", 400)

        attendance_id = parse_positive_integer(
            data.get("attendance_id")
        )

        if attendance_id is None:
            return api_error(
                "A valid attendance_id is required.",
                400,
            )

        try:
            daily_log = submit_daily_log(
                student=request.user,
                attendance_id=attendance_id,
                task_description=data.get("task_description"),
            )

        except UnauthorizedDailyLogAction as exc:
            return api_error(str(exc), 403)

        except DailyLogAttendanceNotFoundError as exc:
            return api_error(str(exc), 404)

        except IncompleteAttendanceError as exc:
            return api_error(str(exc), 400)

        except InvalidDailyLogDescriptionError as exc:
            return api_error(str(exc), 400)

        except DailyLogAlreadyExistsError as exc:
            return api_error(str(exc), 409)

        return JsonResponse(
            {
                "success": True,
                "message": "Daily log submitted successfully.",
                "result": serialize_daily_log(daily_log),
            },
            status=201,
        )

    # --------------------------------------------------------
    # GET: LIST ACCESSIBLE DAILY LOGS
    # --------------------------------------------------------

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


# ============================================================
# PHASE 4 — STUDENT ATTENDANCE ACTIONS
# ============================================================

@role_required(ROLE_STUDENT)
@require_POST
def attendance_clock_in(request):
    """
    POST /api/auth/attendance/clock-in/

    Student clock-in.
    """

    error = authorize_resource_access(
        request,
        {ROLE_STUDENT: "attendance.submit"},
    )

    if error:
        return error

    data = read_request_data(request)

    if data is None:
        return api_error("Invalid request data.", 400)

    placement_id = parse_positive_integer(
        data.get("placement_id")
    )

    if placement_id is None:
        return api_error(
            "A valid placement_id is required.",
            400,
        )

    try:
        attendance = clock_in(
            student=request.user,
            placement_id=placement_id,
        )

    except UnauthorizedAttendanceAction as exc:
        return api_error(str(exc), 403)

    except InvalidPlacementError as exc:
        return api_error(str(exc), 404)

    except OutsidePlacementPeriodError as exc:
        return api_error(str(exc), 400)

    except AttendanceAlreadyExistsError as exc:
        return api_error(str(exc), 409)

    return JsonResponse(
        {
            "success": True,
            "message": "Clock-in recorded successfully.",
            "result": serialize_attendance(attendance),
        },
        status=201,
    )


@role_required(ROLE_STUDENT)
@require_POST
def attendance_clock_out(request, record_id):
    """
    POST /api/auth/attendance/<record_id>/clock-out/

    Student clock-out.
    """

    error = authorize_resource_access(
        request,
        {ROLE_STUDENT: "attendance.submit"},
    )

    if error:
        return error

    try:
        attendance = clock_out(
            student=request.user,
            attendance_id=record_id,
        )

    except UnauthorizedAttendanceAction as exc:
        return api_error(str(exc), 403)

    except AttendanceNotFoundError as exc:
        return api_error(str(exc), 404)

    except AlreadyClockedOutError as exc:
        return api_error(str(exc), 409)

    except InvalidAttendanceStateError as exc:
        return api_error(str(exc), 400)

    return JsonResponse(
        {
            "success": True,
            "message": "Clock-out recorded successfully.",
            "result": serialize_attendance(attendance),
        },
        status=200,
    )


# ============================================================
# PHASE 4 — INDUSTRY MENTOR REVIEW ACTIONS
# ============================================================

@role_required(ROLE_INDUSTRY_MENTOR)
@require_POST
def attendance_review_view(request, record_id):
    """
    POST /api/auth/attendance/<record_id>/review/

    Assigned Industry Mentor approves or rejects attendance.
    """

    error = authorize_resource_access(
        request,
        {ROLE_INDUSTRY_MENTOR: "attendance.review"},
    )

    if error:
        return error

    data = read_request_data(request)

    if data is None:
        return api_error("Invalid request data.", 400)

    try:
        attendance = review_attendance(
            mentor=request.user,
            attendance_id=record_id,
            decision=data.get("decision"),
            remarks=data.get("remarks", ""),
        )

    except UnauthorizedReviewAction as exc:
        return api_error(str(exc), 403)

    except ReviewRecordNotFoundError as exc:
        return api_error(str(exc), 404)

    except ReviewAlreadyCompletedError as exc:
        return api_error(str(exc), 409)

    except IncompleteAttendanceReviewError as exc:
        return api_error(str(exc), 400)

    except (
        InvalidReviewDecisionError,
        RejectionCommentRequiredError,
    ) as exc:
        return api_error(str(exc), 400)

    return JsonResponse(
        {
            "success": True,
            "message": "Attendance review recorded successfully.",
            "result": serialize_attendance(attendance),
        },
        status=200,
    )


@role_required(ROLE_INDUSTRY_MENTOR)
@require_POST
def daily_log_review_view(request, record_id):
    """
    POST /api/auth/daily-logs/<record_id>/review/

    Assigned Industry Mentor approves or rejects a daily log.
    """

    error = authorize_resource_access(
        request,
        {ROLE_INDUSTRY_MENTOR: "daily_log.review"},
    )

    if error:
        return error

    data = read_request_data(request)

    if data is None:
        return api_error("Invalid request data.", 400)

    try:
        daily_log = review_daily_log(
            mentor=request.user,
            daily_log_id=record_id,
            decision=data.get("decision"),
            remarks=data.get("remarks", ""),
        )

    except UnauthorizedReviewAction as exc:
        return api_error(str(exc), 403)

    except ReviewRecordNotFoundError as exc:
        return api_error(str(exc), 404)

    except ReviewAlreadyCompletedError as exc:
        return api_error(str(exc), 409)

    except IncompleteAttendanceReviewError as exc:
        return api_error(str(exc), 400)

    except (
        InvalidReviewDecisionError,
        RejectionCommentRequiredError,
    ) as exc:
        return api_error(str(exc), 400)

    return JsonResponse(
        {
            "success": True,
            "message": "Daily log review recorded successfully.",
            "result": serialize_daily_log(daily_log),
        },
        status=200,
    )


# ============================================================
# PHASE 4 — PLACEMENT PROGRESS
# ============================================================

@role_required(
    ROLE_STUDENT,
    ROLE_INDUSTRY_MENTOR,
    ROLE_FACULTY_ADVISER,
)
@require_GET
def placement_progress_view(request):
    """
    GET /api/auth/progress/

    Returns progress for placements accessible to the user.

    Optional query parameter:
        ?placement_id=1
    """

    error = authorize_resource_access(
        request,
        PROGRESS_READ_PERMISSIONS,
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

    requested_id = request.GET.get("placement_id")

    if requested_id:
        placement_id = parse_positive_integer(requested_id)

        if placement_id is None:
            return api_error("Invalid placement_id.", 400)

        placement = placements.filter(
            pk=placement_id
        ).first()

        if placement is None:
            return api_error("Placement not found.", 404)

        return JsonResponse(
            {
                "success": True,
                "result": {
                    "placement": serialize_placement(placement),
                    "progress": serialize_progress(
                        calculate_placement_progress(placement)
                    ),
                },
            }
        )

    results = [
        {
            "placement": serialize_placement(placement),
            "progress": serialize_progress(
                calculate_placement_progress(placement)
            ),
        }
        for placement in placements
    ]

    return JsonResponse(
        {
            "success": True,
            "count": len(results),
            "results": results,
        }
    )

# ============================================================
# PHASE 5 — WEEKLY REPORT SERIALIZATION
# ============================================================

def serialize_weekly_report(report):
    """
    Convert a WeeklyReport record into safe API output.

    Never expose the physical storage path or a public file URL.
    """

    return {
        "id": report.pk,
        "placement_id": report.placement_id,
        "student": report.placement.student.username,
        "organization": report.placement.organization.name,

        "week_start": report.week_start.isoformat(),
        "week_end": report.week_end.isoformat(),

        "status": report.status,
        "file_size_bytes": report.file_size_bytes,

        "uploaded_at": (
            report.uploaded_at.isoformat()
            if report.uploaded_at else None
        ),

        "reviewed_by": (
            report.reviewed_by.username
            if report.reviewed_by else None
        ),

        "reviewed_at": (
            report.reviewed_at.isoformat()
            if report.reviewed_at else None
        ),

        "reviewer_remarks": report.reviewer_remarks,

        "download_endpoint": (
            f"/api/auth/weekly-reports/{report.pk}/download/"
        ),
    }

# ============================================================
# PHASE 5 — WEEKLY REPORT PERMISSIONS
# ============================================================

WEEKLY_REPORT_READ_PERMISSIONS = {
    ROLE_STUDENT: "weekly_report.view_own",
    ROLE_FACULTY_ADVISER: "weekly_report.view_advised",
}


# ============================================================
# PHASE 5 — WEEKLY REPORT SUBMISSION AND LISTING
# ============================================================

@role_required(
    ROLE_STUDENT,
    ROLE_FACULTY_ADVISER,
)
@require_http_methods(["GET", "POST"])
def weekly_report_list(request):
    """
    GET /api/auth/weekly-reports/

    Students:
        View their own weekly reports.

    Faculty Advisers:
        View reports belonging to their assigned placements.

    POST /api/auth/weekly-reports/

    Students:
        Submit or resubmit a weekly PDF report.

    Required multipart/form-data fields:
        placement_id
        week_start
        week_end
        pdf_file
    """

    # --------------------------------------------------------
    # POST — STUDENT SUBMISSION
    # --------------------------------------------------------

    if request.method == "POST":

        error = authorize_resource_access(
            request,
            {
                ROLE_STUDENT: "weekly_report.submit",
            },
        )

        if error:
            return error

        data = request.POST

        placement_id = parse_positive_integer(
            data.get("placement_id")
        )

        week_start = parse_date(
            str(data.get("week_start") or "")
        )

        week_end = parse_date(
            str(data.get("week_end") or "")
        )

        pdf_file = request.FILES.get("pdf_file")

        if placement_id is None:
            return api_error(
                "A valid placement_id is required.",
                400,
            )

        if week_start is None or week_end is None:
            return api_error(
                "Valid week_start and week_end dates are required. "
                "Use YYYY-MM-DD format.",
                400,
            )

        if pdf_file is None:
            return api_error(
                "A PDF report file is required.",
                400,
            )

        try:
            report = submit_weekly_report(
                student=request.user,
                placement_id=placement_id,
                week_start=week_start,
                week_end=week_end,
                pdf_file=pdf_file,
            )

        except ValidationError as exc:
            return api_error(
                " ".join(exc.messages),
                400,
            )

        except UnauthorizedWeeklyReportAction as exc:
            return api_error(str(exc), 403)

        except WeeklyReportPlacementNotFoundError as exc:
            return api_error(str(exc), 404)

        except InvalidReportingPeriodError as exc:
            return api_error(str(exc), 400)

        except DuplicateWeeklyReportError as exc:
            return api_error(str(exc), 409)

        return JsonResponse(
            {
                "success": True,
                "message": "Weekly report submitted successfully.",
                "result": serialize_weekly_report(report),
            },
            status=201,
        )

    # --------------------------------------------------------
    # GET — ACCESSIBLE REPORT LIST
    # --------------------------------------------------------

    error = authorize_resource_access(
        request,
        WEEKLY_REPORT_READ_PERMISSIONS,
    )

    if error:
        return error

    reports = filter_queryset_for_user(
        WeeklyReport.objects.select_related(
            "placement",
            "placement__student",
            "placement__organization",
            "reviewed_by",
        ).order_by("-week_start"),
        request.user,
    )

    # Optional status filtering:
    # ?status=pending
    requested_status = request.GET.get("status")

    if requested_status:
        valid_statuses = {
            choice[0]
            for choice in WeeklyReport.STATUS_CHOICES
        }

        if requested_status not in valid_statuses:
            return api_error(
                "Invalid report status filter.",
                400,
            )

        reports = reports.filter(
            status=requested_status
        )

    results = [
        serialize_weekly_report(report)
        for report in reports
    ]

    return JsonResponse({
        "success": True,
        "count": len(results),
        "results": results,
    })


# ============================================================
# PHASE 5 — WEEKLY REPORT DETAILS
# ============================================================

@role_required(
    ROLE_STUDENT,
    ROLE_FACULTY_ADVISER,
)
@require_GET
def weekly_report_detail(request, record_id):
    """
    GET /api/auth/weekly-reports/<record_id>/

    Returns a report only if it belongs to the
    Student's placement or assigned Adviser's placement.
    """

    error = authorize_resource_access(
        request,
        WEEKLY_REPORT_READ_PERMISSIONS,
    )

    if error:
        return error

    report = filter_queryset_for_user(
        WeeklyReport.objects.select_related(
            "placement",
            "placement__student",
            "placement__organization",
            "reviewed_by",
        ),
        request.user,
    ).filter(pk=record_id).first()

    if report is None:
        return api_error(
            "Weekly report not found.",
            404,
        )

    return JsonResponse({
        "success": True,
        "result": serialize_weekly_report(report),
    })

# ============================================================
# PHASE 5 — FACULTY ADVISER REPORT REVIEW
# ============================================================

@role_required(ROLE_FACULTY_ADVISER)
@require_POST
def weekly_report_review_view(request, record_id):
    """
    POST /api/auth/weekly-reports/<record_id>/review/

    Assigned Faculty Adviser reviews a weekly report.

    Accepted decisions:
        approved
        revision_requested
        rejected

    Required JSON/form fields:
        decision
        remarks (required for revision or rejection)
    """

    error = authorize_resource_access(
        request,
        {
            ROLE_FACULTY_ADVISER: "weekly_report.review",
        },
    )

    if error:
        return error

    data = read_request_data(request)

    if data is None:
        return api_error(
            "Invalid request data.",
            400,
        )

    try:
        report = review_weekly_report(
            adviser=request.user,
            report_id=record_id,
            decision=data.get("decision"),
            remarks=data.get("remarks", ""),
        )

    except UnauthorizedWeeklyReportAction as exc:
        return api_error(str(exc), 403)

    except WeeklyReportNotFoundError as exc:
        return api_error(str(exc), 404)

    except WeeklyReportAlreadyReviewedError as exc:
        return api_error(str(exc), 409)

    except (
        InvalidWeeklyReportDecisionError,
        WeeklyReportRemarksRequiredError,
    ) as exc:
        return api_error(str(exc), 400)

    return JsonResponse({
        "success": True,
        "message": "Weekly report review recorded successfully.",
        "result": serialize_weekly_report(report),
    })

# ============================================================
# PHASE 5 — PROTECTED WEEKLY REPORT DOWNLOAD
# ============================================================

@role_required(
    ROLE_STUDENT,
    ROLE_FACULTY_ADVISER,
)
@require_GET
def weekly_report_download(request, record_id):
    """
    GET /api/auth/weekly-reports/<record_id>/download/

    Authorized users:
        - Student who owns the placement.
        - Faculty Adviser assigned to the placement.

    The report is streamed directly from private storage.
    """

    error = authorize_resource_access(
        request,
        WEEKLY_REPORT_READ_PERMISSIONS,
    )

    if error:
        return error

    report = filter_queryset_for_user(
        WeeklyReport.objects.select_related(
            "placement",
        ),
        request.user,
    ).filter(pk=record_id).first()

    if report is None:
        return api_error(
            "Weekly report not found.",
            404,
        )

    try:
        if not report.pdf_file:
            return api_error(
                "The report file is unavailable.",
                404,
            )

        file_handle = report.pdf_file.open("rb")

    except (FileNotFoundError, OSError, ValueError):
        return api_error(
            "The report file is unavailable.",
            404,
        )

    response = FileResponse(
        file_handle,
        as_attachment=True,
        filename=f"weekly-report-{report.pk}.pdf",
        content_type="application/pdf",
    )

    response["Cache-Control"] = "private, no-store"
    response["X-Content-Type-Options"] = "nosniff"

    return response


# ============================================================
# PHASE 6.1 — MILESTONE MANAGEMENT
# ============================================================

# ------------------------------------------------------------
# 1. MILESTONE PERMISSION MAPS
# ------------------------------------------------------------

MILESTONE_READ_PERMISSIONS = {
    ROLE_STUDENT: "milestone.view_own",
    ROLE_FACULTY_ADVISER: "milestone.view_advised",
}

MILESTONE_MANAGE_PERMISSIONS = {
    ROLE_FACULTY_ADVISER: "milestone.manage",
}


# ------------------------------------------------------------
# 2. MILESTONE SERIALIZATION
# ------------------------------------------------------------

def serialize_milestone(milestone):
    """
    Convert a Milestone model into safe JSON-compatible data.

    Does not expose unrelated placement information or
    internal filesystem paths.
    """

    return {
        "id": milestone.pk,
        "placement_id": milestone.placement_id,

        "student": milestone.placement.student.username,
        "organization": milestone.placement.organization.name,

        "created_by": milestone.created_by.username,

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
    }


# ------------------------------------------------------------
# 3. DUE DATE PARSING
# ------------------------------------------------------------

def _parse_milestone_due_date(data):
    """
    Parse the optional milestone due_date.

    Returns:
        (present, date_value)

    This distinguishes an omitted field from an explicitly
    empty field when processing PATCH requests.
    """

    if "due_date" not in data:
        return False, None

    raw_value = data.get("due_date")

    if raw_value in (None, ""):
        return True, None

    due_date = parse_date(str(raw_value))

    if due_date is None:
        raise InvalidMilestoneDataError(
            "due_date must be a valid date in YYYY-MM-DD format."
        )

    return True, due_date


# ============================================================
# 4. MILESTONE LIST AND CREATION
# ============================================================

@role_required(
    ROLE_STUDENT,
    ROLE_FACULTY_ADVISER,
)
@require_http_methods(["GET", "POST"])
def milestone_list(request):
    """
    GET /api/auth/milestones/

    Student:
        View milestones belonging to their own placements.

    Faculty Adviser:
        View milestones belonging to advised placements.

    POST /api/auth/milestones/

    Faculty Adviser:
        Create a milestone for an assigned placement.

    Required POST fields:
        placement_id
        title

    Optional POST fields:
        description
        due_date
    """

    # --------------------------------------------------------
    # POST — FACULTY ADVISER CREATES MILESTONE
    # --------------------------------------------------------

    if request.method == "POST":

        error = authorize_resource_access(
            request,
            MILESTONE_MANAGE_PERMISSIONS,
        )

        if error:
            return error

        data = read_request_data(request)

        if data is None:
            return api_error(
                "Invalid request data.",
                400,
            )

        allowed_fields = {
            "placement_id",
            "title",
            "description",
            "due_date",
        }

        unexpected_fields = (
            set(data.keys()) - allowed_fields
        )

        if unexpected_fields:
            return api_error(
                "Unsupported milestone field(s): "
                + ", ".join(sorted(unexpected_fields)),
                400,
            )

        placement_id = parse_positive_integer(
            data.get("placement_id")
        )

        if placement_id is None:
            return api_error(
                "A valid placement_id is required.",
                400,
            )

        try:

            _, due_date = _parse_milestone_due_date(data)

            milestone = create_milestone(
                adviser=request.user,
                placement_id=placement_id,
                title=data.get("title"),
                description=data.get("description", ""),
                due_date=due_date,
            )

        except UnauthorizedMilestoneAction as exc:
            return api_error(str(exc), 403)

        except MilestonePlacementNotFoundError as exc:
            return api_error(str(exc), 404)

        except InvalidMilestoneDataError as exc:
            return api_error(str(exc), 400)

        return JsonResponse(
            {
                "success": True,
                "message": "Milestone created successfully.",
                "result": serialize_milestone(milestone),
            },
            status=201,
        )

    # --------------------------------------------------------
    # GET — LIST ACCESSIBLE MILESTONES
    # --------------------------------------------------------

    error = authorize_resource_access(
        request,
        MILESTONE_READ_PERMISSIONS,
    )

    if error:
        return error

    milestones = filter_queryset_for_user(
        Milestone.objects.select_related(
            "placement",
            "placement__student",
            "placement__organization",
            "created_by",
        ).order_by("due_date", "created_at"),
        request.user,
    )

    # Optional placement filter.
    requested_placement_id = request.GET.get(
        "placement_id"
    )

    if requested_placement_id:

        placement_id = parse_positive_integer(
            requested_placement_id
        )

        if placement_id is None:
            return api_error(
                "Invalid placement_id.",
                400,
            )

        milestones = milestones.filter(
            placement_id=placement_id
        )

    # Optional status filter.
    requested_status = request.GET.get("status")

    if requested_status:

        valid_statuses = {
            choice[0]
            for choice in Milestone.STATUS_CHOICES
        }

        if requested_status not in valid_statuses:
            return api_error(
                "Invalid milestone status filter.",
                400,
            )

        milestones = milestones.filter(
            status=requested_status
        )

    results = [
        serialize_milestone(milestone)
        for milestone in milestones
    ]

    return JsonResponse(
        {
            "success": True,
            "count": len(results),
            "results": results,
        }
    )


# ============================================================
# 5. MILESTONE DETAIL AND UPDATE
# ============================================================

@role_required(
    ROLE_STUDENT,
    ROLE_FACULTY_ADVISER,
)
@require_http_methods(["GET", "PATCH"])
def milestone_detail(request, record_id):
    """
    GET /api/auth/milestones/<record_id>/

    Student:
        View a milestone belonging to their own placement.

    Faculty Adviser:
        View a milestone belonging to an advised placement.

    PATCH /api/auth/milestones/<record_id>/

    Faculty Adviser:
        Update an open milestone without student submissions.

    Editable fields:
        title
        description
        due_date
    """

    # --------------------------------------------------------
    # PATCH — FACULTY ADVISER UPDATE
    # --------------------------------------------------------

    if request.method == "PATCH":

        error = authorize_resource_access(
            request,
            MILESTONE_MANAGE_PERMISSIONS,
        )

        if error:
            return error

        data = read_request_data(request)

        if data is None:
            return api_error(
                "Invalid request data.",
                400,
            )

        allowed_fields = {
            "title",
            "description",
            "due_date",
        }

        unexpected_fields = (
            set(data.keys()) - allowed_fields
        )

        if unexpected_fields:
            return api_error(
                "Unsupported milestone field(s): "
                + ", ".join(sorted(unexpected_fields)),
                400,
            )

        updates = {}

        if "title" in data:
            updates["title"] = data.get("title")

        if "description" in data:
            updates["description"] = data.get(
                "description"
            )

        try:

            due_date_present, due_date = (
                _parse_milestone_due_date(data)
            )

            if due_date_present:
                updates["due_date"] = due_date

            milestone = update_milestone(
                adviser=request.user,
                milestone_id=record_id,
                updates=updates,
            )

        except UnauthorizedMilestoneAction as exc:
            return api_error(str(exc), 403)

        except MilestoneNotFoundError as exc:
            return api_error(str(exc), 404)

        except InvalidMilestoneDataError as exc:
            return api_error(str(exc), 400)

        except MilestoneStateConflictError as exc:
            return api_error(str(exc), 409)

        return JsonResponse(
            {
                "success": True,
                "message": "Milestone updated successfully.",
                "result": serialize_milestone(milestone),
            }
        )

    # --------------------------------------------------------
    # GET — RETRIEVE MILESTONE
    # --------------------------------------------------------

    error = authorize_resource_access(
        request,
        MILESTONE_READ_PERMISSIONS,
    )

    if error:
        return error

    milestone = filter_queryset_for_user(
        Milestone.objects.select_related(
            "placement",
            "placement__student",
            "placement__organization",
            "created_by",
        ),
        request.user,
    ).filter(
        pk=record_id
    ).first()

    if milestone is None:
        return api_error(
            "Milestone not found.",
            404,
        )

    return JsonResponse(
        {
            "success": True,
            "result": serialize_milestone(milestone),
        }
    )


# ============================================================
# 6. MILESTONE CANCELLATION
# ============================================================

@role_required(ROLE_FACULTY_ADVISER)
@require_POST
def milestone_cancel_view(request, record_id):
    """
    POST /api/auth/milestones/<record_id>/cancel/

    Only the Faculty Adviser assigned to the placement may
    cancel an open milestone.

    Cancellation preserves the database record.
    """

    error = authorize_resource_access(
        request,
        MILESTONE_MANAGE_PERMISSIONS,
    )

    if error:
        return error

    try:

        milestone = cancel_milestone(
            adviser=request.user,
            milestone_id=record_id,
        )

    except UnauthorizedMilestoneAction as exc:
        return api_error(str(exc), 403)

    except MilestoneNotFoundError as exc:
        return api_error(str(exc), 404)

    except MilestoneStateConflictError as exc:
        return api_error(str(exc), 409)

    return JsonResponse(
        {
            "success": True,
            "message": "Milestone cancelled successfully.",
            "result": serialize_milestone(milestone),
        }
    )


# ============================================================
# PHASE 6.2 — STUDENT MILESTONE SUBMISSIONS
# ============================================================

# ------------------------------------------------------------
# 1. SUBMISSION READ PERMISSIONS
# ------------------------------------------------------------

MILESTONE_SUBMISSION_READ_PERMISSIONS = {
    ROLE_STUDENT: "milestone.view_own",
    ROLE_FACULTY_ADVISER: "milestone.view_advised",
}

MILESTONE_SUBMISSION_CREATE_PERMISSIONS = {
    ROLE_STUDENT: "milestone.submit",
}


# ------------------------------------------------------------
# 2. SUBMISSION SERIALIZATION
# ------------------------------------------------------------


def serialize_milestone_submission(submission):
    """
    Convert a milestone submission into safe API output.

    Includes:
        - Student submission information
        - Submission history
        - Faculty review status
        - Numerical grading results
        - Reviewer information

    The physical storage path is never exposed.

    Document downloading must go through the protected
    milestone submission download endpoint.
    """

    return {
        "id": submission.pk,

        "milestone_id": submission.milestone_id,

        "milestone_title": submission.milestone.title,

        "placement_id": submission.milestone.placement_id,

        "student": submission.submitted_by.username,

        # ----------------------------------------------------
        # SUBMISSION HISTORY
        # ----------------------------------------------------

        "attempt_number": submission.attempt_number,

        "previous_submission_id": (
            submission.previous_submission_id
        ),

        # ----------------------------------------------------
        # DOCUMENT INFORMATION
        # ----------------------------------------------------

        "original_filename": submission.original_filename,

        "file_size_bytes": submission.file_size_bytes,

        "has_document": bool(submission.document),

        "download_endpoint": (
            f"/api/auth/milestone-submissions/"
            f"{submission.pk}/download/"
            if submission.document else None
        ),

        # ----------------------------------------------------
        # STUDENT SUBMISSION INFORMATION
        # ----------------------------------------------------

        "submission_notes": submission.submission_notes,

        "submitted_at": (
            submission.submitted_at.isoformat()
            if submission.submitted_at else None
        ),

        # ----------------------------------------------------
        # FACULTY REVIEW AND GRADING
        # ----------------------------------------------------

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
            submission.reviewed_by.username
            if submission.reviewed_by else None
        ),

        "reviewed_at": (
            submission.reviewed_at.isoformat()
            if submission.reviewed_at else None
        ),
    }



# ============================================================
# 3. STUDENT SUBMISSION CREATION
# ============================================================

@role_required(ROLE_STUDENT)
@require_POST
def milestone_submission_create_view(request, record_id):
    """
    POST /api/auth/milestones/<record_id>/submissions/

    Student submits a milestone document, notes, or both.

    Parameters:
        record_id:
            Milestone ID.

    multipart/form-data fields:
        document (optional)
        submission_notes (optional)

    The Student must provide at least one form of evidence.

    The backend determines:
        submitted_by
        attempt_number
        previous_submission
        status
        submitted_at
    """

    error = authorize_resource_access(
        request,
        MILESTONE_SUBMISSION_CREATE_PERMISSIONS,
    )

    if error:
        return error

    data = read_request_data(request)

    if data is None:
        return api_error(
            "Invalid submission data.",
            400,
        )

    allowed_fields = {
        "submission_notes",
    }

    unexpected_fields = (
        set(data.keys()) - allowed_fields
    )

    if unexpected_fields:
        return api_error(
            "Unsupported submission field(s): "
            + ", ".join(sorted(unexpected_fields)),
            400,
        )

    document = request.FILES.get("document")

    try:

        submission = submit_milestone_submission(
            student=request.user,
            milestone_id=record_id,
            document=document,
            submission_notes=data.get(
                "submission_notes",
                "",
            ),
        )

    except UnauthorizedMilestoneSubmissionAction as exc:
        return api_error(str(exc), 403)

    except MilestoneForSubmissionNotFoundError as exc:
        return api_error(str(exc), 404)

    except InvalidMilestoneSubmissionError as exc:
        return api_error(str(exc), 400)

    except MilestoneSubmissionConflictError as exc:
        return api_error(str(exc), 409)

    return JsonResponse(
        {
            "success": True,
            "message": "Milestone submission received successfully.",
            "result": serialize_milestone_submission(submission),
        },
        status=201,
    )


# ============================================================
# 4. SUBMISSION LIST
# ============================================================

@role_required(
    ROLE_STUDENT,
    ROLE_FACULTY_ADVISER,
)
@require_GET
def milestone_submission_list(request):
    """
    GET /api/auth/milestone-submissions/

    Student:
        Views submission history for their own placement.

    Faculty Adviser:
        Views submissions for advised placements.

    Optional query parameters:
        ?milestone_id=1
        ?status=pending
    """

    error = authorize_resource_access(
        request,
        MILESTONE_SUBMISSION_READ_PERMISSIONS,
    )

    if error:
        return error

    submissions = filter_queryset_for_user(
        MilestoneSubmission.objects.select_related(
            "milestone",
            "milestone__placement",
            "milestone__placement__student",
            "milestone__placement__organization",
            "submitted_by",
            "reviewed_by",
            "previous_submission",
        ).order_by("-submitted_at"),
        request.user,
    )

    # Optional milestone filter.
    requested_milestone_id = request.GET.get(
        "milestone_id"
    )

    if requested_milestone_id:

        milestone_id = parse_positive_integer(
            requested_milestone_id
        )

        if milestone_id is None:
            return api_error(
                "Invalid milestone_id.",
                400,
            )

        submissions = submissions.filter(
            milestone_id=milestone_id
        )

    # Optional status filter.
    requested_status = request.GET.get("status")

    if requested_status:

        valid_statuses = {
            choice[0]
            for choice in MilestoneSubmission.STATUS_CHOICES
        }

        if requested_status not in valid_statuses:
            return api_error(
                "Invalid submission status filter.",
                400,
            )

        submissions = submissions.filter(
            status=requested_status
        )

    results = [
        serialize_milestone_submission(submission)
        for submission in submissions
    ]

    return JsonResponse(
        {
            "success": True,
            "count": len(results),
            "results": results,
        }
    )


# ============================================================
# 5. SUBMISSION DETAILS
# ============================================================

@role_required(
    ROLE_STUDENT,
    ROLE_FACULTY_ADVISER,
)
@require_GET
def milestone_submission_detail(request, record_id):
    """
    GET /api/auth/milestone-submissions/<record_id>/

    Returns one submission if it belongs to:
        - The authenticated Student; or
        - A placement assigned to the authenticated Adviser.
    """

    error = authorize_resource_access(
        request,
        MILESTONE_SUBMISSION_READ_PERMISSIONS,
    )

    if error:
        return error

    submission = filter_queryset_for_user(
        MilestoneSubmission.objects.select_related(
            "milestone",
            "milestone__placement",
            "milestone__placement__student",
            "milestone__placement__organization",
            "submitted_by",
            "reviewed_by",
            "previous_submission",
        ),
        request.user,
    ).filter(
        pk=record_id
    ).first()

    if submission is None:
        return api_error(
            "Milestone submission not found.",
            404,
        )

    return JsonResponse(
        {
            "success": True,
            "result": serialize_milestone_submission(
                submission
            ),
        }
    )


# ============================================================
# 6. PROTECTED DOCUMENT DOWNLOAD
# ============================================================

@role_required(
    ROLE_STUDENT,
    ROLE_FACULTY_ADVISER,
)
@require_GET
def milestone_submission_download(request, record_id):
    """
    GET /api/auth/milestone-submissions/<record_id>/download/

    Authorized users:
        Student who submitted the document.
        Faculty Adviser assigned to the placement.

    Documents are streamed through this view.

    No public media URL is exposed.
    """

    error = authorize_resource_access(
        request,
        MILESTONE_SUBMISSION_READ_PERMISSIONS,
    )

    if error:
        return error

    submission = filter_queryset_for_user(
        MilestoneSubmission.objects.select_related(
            "milestone",
            "milestone__placement",
            "submitted_by",
        ),
        request.user,
    ).filter(
        pk=record_id
    ).first()

    if submission is None:
        return api_error(
            "Milestone submission not found.",
            404,
        )

    if not submission.document:
        return api_error(
            "This submission has no attached document.",
            404,
        )

    try:

        file_handle = submission.document.open("rb")

    except (FileNotFoundError, OSError, ValueError):
        return api_error(
            "The milestone document is unavailable.",
            404,
        )

    response = FileResponse(
        file_handle,
        as_attachment=True,
        filename=(
            submission.original_filename
            or f"milestone-submission-{submission.pk}"
        ),
        content_type="application/octet-stream",
    )

    response["Cache-Control"] = "private, no-store"

    response["X-Content-Type-Options"] = "nosniff"

    return response
