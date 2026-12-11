
"""
OJT MANAGER — PHASE 7.5
FACULTY ADVISER AND SYSTEM ADMINISTRATOR DASHBOARD API VIEWS

PURPOSE
    Expose read-only Faculty Adviser and System Administrator
    dashboard data through protected JSON endpoints.

ENDPOINTS
    GET /api/auth/dashboard/adviser/
    GET /api/auth/dashboard/admin/

SECURITY
    - Faculty Adviser role required for Adviser dashboard.
    - System Administrator role required for Admin dashboard.
    - Service-layer permission checks enforce all dashboard permissions.
    - Both responses are private and non-cacheable.
    - Neither endpoint performs operational write actions.
"""

from django.http import JsonResponse
from django.views.decorators.http import require_GET

from .permissions import role_required

from .roles import (
    ROLE_FACULTY_ADVISER,
    ROLE_SYSTEM_ADMIN,
)

from .services.staff_dashboard_service import (
    StaffDashboardAccessError,
    build_faculty_adviser_dashboard,
    build_system_admin_dashboard,
)


def _private_dashboard_response(payload):
    """
    PURPOSE:
        Wrap dashboard data in a private, non-cacheable JSON response.

    PARAMETERS:
        payload:
            JSON-compatible response dictionary.

    RETURNS:
        JsonResponse with Cache-Control set to private, no-store.

    SECURITY:
        Prevents shared/public caches from retaining role-specific
        dashboard information.
    """

    response = JsonResponse(payload)

    response["Cache-Control"] = "private, no-store"

    return response


@role_required(ROLE_FACULTY_ADVISER)
@require_GET
def faculty_adviser_dashboard_view(request):
    """
    PURPOSE:
        Return dashboard information for the authenticated Faculty Adviser.

    METHOD:
        GET

    ENDPOINT:
        /api/auth/dashboard/adviser/

    PARAMETERS:
        request:
            Django HTTP request containing the authenticated Adviser.

    RETURNS:
        200:
            Faculty Adviser dashboard JSON.

        401:
            Authentication required, handled by RBAC middleware.

        403:
            Adviser role or required permissions missing.

        405:
            HTTP method other than GET.

    BUSINESS BOUNDARIES:
        Includes advised placements, weekly report review queue,
        milestone submissions, submitted Mentor evaluations,
        academic draft information, and Phase 6.5 evidence readiness.

        Does not execute report approvals, grading, or grade release.
    """

    try:
        dashboard = build_faculty_adviser_dashboard(
            request.user
        )

    except StaffDashboardAccessError as exc:
        return JsonResponse(
            {
                "success": False,
                "detail": str(exc),
            },
            status=403,
            headers={
                "Cache-Control": "private, no-store",
            },
        )

    return _private_dashboard_response({
        "success": True,
        "result": dashboard,
    })


@role_required(ROLE_SYSTEM_ADMIN)
@require_GET
def system_admin_dashboard_view(request):
    """
    PURPOSE:
        Return platform oversight information for the authenticated
        System Administrator.

    METHOD:
        GET

    ENDPOINT:
        /api/auth/dashboard/admin/

    PARAMETERS:
        request:
            Django HTTP request containing the authenticated Administrator.

    RETURNS:
        200:
            System Administrator dashboard JSON.

        401:
            Authentication required, handled by RBAC middleware.

        403:
            Administrator role or required permissions missing.

        405:
            HTTP method other than GET.

    BUSINESS BOUNDARIES:
        Provides account, organization, placement,
        configuration-metadata, and audit summaries.

        Does not expose raw SystemSetting values or AuditLog details.
        Does not provide Mentor or Adviser evaluation controls.
    """

    try:
        dashboard = build_system_admin_dashboard(
            request.user
        )

    except StaffDashboardAccessError as exc:
        return JsonResponse(
            {
                "success": False,
                "detail": str(exc),
            },
            status=403,
            headers={
                "Cache-Control": "private, no-store",
            },
        )

    return _private_dashboard_response({
        "success": True,
        "result": dashboard,
    })
