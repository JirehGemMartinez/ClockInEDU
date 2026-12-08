
"""
OJT MANAGER — PHASE 7.3
STUDENT DASHBOARD API VIEWS

PURPOSE
    Expose the Student dashboard aggregation service
    through a protected HTTP GET endpoint.

ENDPOINT
    GET /api/auth/dashboard/student/

SECURITY
    - Student role required.
    - Student permissions validated by the service.
    - Student identity comes from request.user.
    - No student_id query parameter is accepted.
    - Response is marked private and non-cacheable.
"""

from django.http import JsonResponse
from django.views.decorators.http import require_GET

from .permissions import role_required
from .roles import ROLE_STUDENT

from .services.dashboard_service import (
    build_student_dashboard,
    StudentDashboardAccessError,
)


@role_required(ROLE_STUDENT)
@require_GET
def student_dashboard_view(request):
    """
    PURPOSE:
        Return dashboard information for the authenticated Student.

    METHOD:
        GET

    ENDPOINT:
        /api/auth/dashboard/student/

    PARAMETERS:
        request:
            Django HTTP request containing the authenticated user.

    RETURNS:
        200:
            Complete Student dashboard JSON response.

        401:
            Authentication required.

        403:
            Account lacks Student role or required permissions.

        405:
            Request method is not GET.

    SECURITY:
        Does not accept a Student ID from the client.
        Uses only the authenticated request.user.
    """

    if not request.user.is_authenticated:
        return JsonResponse(
            {
                "success": False,
                "detail": "Authentication required.",
            },
            status=401,
        )

    try:
        dashboard = build_student_dashboard(
            student=request.user,
        )

    except StudentDashboardAccessError as exc:
        return JsonResponse(
            {
                "success": False,
                "detail": str(exc),
            },
            status=403,
        )

    response = JsonResponse({
        "success": True,
        "result": dashboard,
    })

    # Dashboard information is private to the authenticated account.
    response["Cache-Control"] = "private, no-store"

    return response
