
"""
OJT MANAGER — ROLE-BASED ACCESS CONTROL MIDDLEWARE

PURPOSE
    Enforce role and permission requirements declared by protected views.

REQUEST FLOW
    HTTP request
        -> Django AuthenticationMiddleware
        -> RBACMiddleware.process_view()
        -> View function (only when access is authorized)

GLOSSARY
    RBAC (Role-Based Access Control):
        An authorization model that grants or denies access based on the
        authenticated user's assigned OJT role.

    Role:
        One of the application's supported account categories:
        Student, Industry Mentor, Faculty Adviser, or System Administrator.

    Permission:
        A specific action or resource access capability registered in
        app.permissions. A role may hold several permissions.

    process_view:
        A Django middleware hook called after URL resolution and before
        Django executes the resolved view function.

    Cache-Control: private, no-store:
        An HTTP policy that prevents a protected API response from being
        stored by shared caches or retained in a browser cache.

SECURITY
    - Protected endpoints require authentication.
    - Accounts must have a valid OJT role.
    - Declared role and permission requirements are enforced.
    - Access-denied JSON responses are marked private and non-cacheable.
    - Views without RBAC declarations continue through the normal flow.
"""

from django.http import JsonResponse

from .permissions import ROLE_PERMISSIONS
from .roles import VALID_ROLES, get_user_role


class RBACMiddleware:
    """Enforce role and permission requirements on protected Django views."""

    def __init__(self, get_response):
        """
        Store Django's next middleware/view callable.

        PARAMETERS
            get_response:
                The next callable in Django's request/response chain.
        """

        self.get_response = get_response

    def __call__(self, request):
        """
        Pass the request to the next middleware or resolved view.

        PARAMETERS
            request:
                The current Django HttpRequest.

        RETURNS
            The HttpResponse returned by the downstream request handler.

        NOTE
            Authorization checks are performed in process_view(), after
            Django has resolved the URL and selected its view function.
        """

        return self.get_response(request)

    @staticmethod
    def _access_denied_response(detail, status_code):
        """
        Build a consistent, private JSON response for blocked API access.

        PARAMETERS
            detail:
                Safe, user-facing explanation of the access denial.
            status_code:
                HTTP status code, normally 401 or 403.

        RETURNS
            JsonResponse with a success=False envelope and
            Cache-Control: private, no-store.

        SECURITY
            The response contains no protected record data and must not be
            retained by a browser or shared cache.
        """

        response = JsonResponse(
            {
                "success": False,
                "detail": detail,
            },
            status=status_code,
        )

        response["Cache-Control"] = "private, no-store"

        return response

    def process_view(self, request, view_func, view_args, view_kwargs):
        """
        Enforce the RBAC metadata attached to the resolved view function.

        PARAMETERS
            request:
                Current request. AuthenticationMiddleware has already
                attached request.user.
            view_func:
                Resolved Django view function. Protected views may declare
                required_roles or required_permission attributes.
            view_args:
                Positional URL arguments passed to the view.
            view_kwargs:
                Keyword URL arguments passed to the view.

        RETURNS
            None:
                The request may continue to the view.
            JsonResponse:
                A private JSON 401/403 response when access is denied.

        PROCESS
            1. Read the view's required role and permission declarations.
            2. Allow views without RBAC declarations to continue.
            3. Require an authenticated Django account.
            4. Resolve and validate the account's OJT role.
            5. Check the required role, when one is declared.
            6. Check the required permission, when one is declared.
            7. Allow the view to execute only after every check passes.
        """

        required_roles = getattr(view_func, "required_roles", None)
        required_permission = getattr(
            view_func,
            "required_permission",
            None,
        )

        # Views without an RBAC declaration are not restricted here.
        if required_roles is None and required_permission is None:
            return None

        # Authentication must happen before resolving the OJT role.
        if not request.user.is_authenticated:
            return self._access_denied_response(
                "Authentication required.",
                401,
            )

        # Reject authenticated Django accounts without a valid OJT role.
        user_role = get_user_role(request.user)

        if user_role not in VALID_ROLES:
            return self._access_denied_response(
                "Your account does not have a valid OJT role.",
                403,
            )

        # Enforce the declared role requirement, when present.
        if (
            required_roles is not None
            and user_role not in required_roles
        ):
            return self._access_denied_response(
                "Your role is not authorized to access this endpoint.",
                403,
            )

        # Enforce the declared permission requirement, when present.
        if required_permission is not None:
            allowed_permissions = ROLE_PERMISSIONS.get(
                user_role,
                set(),
            )

            if required_permission not in allowed_permissions:
                return self._access_denied_response(
                    "You do not have permission to perform this action.",
                    403,
                )

        # All declared authorization checks passed.
        return None
