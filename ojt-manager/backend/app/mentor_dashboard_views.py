
"""
OJT MANAGER — PHASE 7.4
INDUSTRY MENTOR DASHBOARD API VIEW

PURPOSE
    Expose Mentor dashboard data through a protected JSON endpoint.

ENDPOINT
    GET /api/auth/dashboard/mentor/

SECURITY
    - Industry Mentor role required.
    - Mentor permissions validated by the dashboard service.
    - Only assigned placements are returned.
    - Response is private and non-cacheable.

This view is read-only.
Attendance and daily-log decisions continue through their
existing Phase 4 review endpoints.
"""

from django.http import JsonResponse
from django.views.decorators.http import require_GET

from .permissions import role_required

from .roles import ROLE_INDUSTRY_MENTOR

from .services.mentor_dashboard_service import (
    build_mentor_dashboard,
    MentorDashboardAccessError,
)


@role_required(ROLE_INDUSTRY_MENTOR)
@require_GET
def mentor_dashboard_view(request):
    """
    PURPOSE:
        Return the authenticated Industry Mentor's dashboard.

    METHOD:
        GET

    ENDPOINT:
        /api/auth/dashboard/mentor/

    PARAMETERS:
        request:
            Django HTTP request containing the authenticated Mentor.

    RETURNS:
        200:
            Mentor dashboard JSON data.

        401:
            Authentication required.

        403:
            Account lacks Mentor role or required permissions.

        405:
            HTTP method other than GET.

    SECURITY:
        No client-supplied Mentor or Student ID is accepted.
        Identity comes exclusively from request.user.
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
        dashboard = build_mentor_dashboard(
            mentor=request.user,
        )

    except MentorDashboardAccessError as exc:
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

    response["Cache-Control"] = "private, no-store"

    return response
