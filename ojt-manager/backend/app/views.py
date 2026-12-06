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

from .models import UserProfile
from .roles import get_user_role, get_role_display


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