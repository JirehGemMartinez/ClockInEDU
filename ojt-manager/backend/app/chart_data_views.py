
"""
OJT MANAGER — PHASE 7.6
ROLE-AWARE DASHBOARD CHART DATA API

PURPOSE
    Deliver server-calculated chart datasets to the frontend.

ENDPOINT
    GET /api/auth/dashboard/charts/

ROLE BEHAVIOR
    Student:
        Receives charts based on own placements and submissions.
    Industry Mentor:
        Receives charts based on assigned placements.
    Faculty Adviser:
        Receives charts based on advised placements.
    System Administrator:
        Receives platform-level aggregate charts only.

SECURITY
    Authentication and role authorization are mandatory.
    Responses are private and non-cacheable.
    This endpoint is read-only.
"""

from django.http import JsonResponse
from django.views.decorators.http import require_GET

from .permissions import role_required

from .roles import (
    ROLE_FACULTY_ADVISER,
    ROLE_INDUSTRY_MENTOR,
    ROLE_STUDENT,
    ROLE_SYSTEM_ADMIN,
)

from .services.chart_data_service import (
    ChartDataAccessError,
    build_dashboard_chart_data,
)


@role_required(
    ROLE_STUDENT,
    ROLE_INDUSTRY_MENTOR,
    ROLE_FACULTY_ADVISER,
    ROLE_SYSTEM_ADMIN,
)
@require_GET
def dashboard_chart_data_view(request):
    """
    PURPOSE:
        Return Chart.js-compatible data for the authenticated OJT role.

    METHOD:
        GET

    ENDPOINT:
        /api/auth/dashboard/charts/

    PARAMETERS:
        request:
            Django HTTP request with authenticated request.user.

    RETURNS:
        200:
            Role-scoped chart datasets.

        401:
            Authentication required, handled by RBAC middleware.

        403:
            Unsupported role or missing dashboard permissions.

        405:
            HTTP method other than GET.

    SECURITY:
        No user ID, placement ID, or role is accepted from the client.
        Scope is derived from request.user and the ownership helper.
    """

    try:
        result = build_dashboard_chart_data(
            request.user
        )

    except ChartDataAccessError as exc:
        response = JsonResponse(
            {
                "success": False,
                "detail": str(exc),
            },
            status=403,
        )

        response["Cache-Control"] = "private, no-store"

        return response

    response = JsonResponse({
        "success": True,
        "result": result,
    })

    response["Cache-Control"] = "private, no-store"

    return response
