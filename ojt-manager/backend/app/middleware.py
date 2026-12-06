from django.http import JsonResponse

from .permissions import ROLE_PERMISSIONS
from .roles import VALID_ROLES, get_user_role


class RBACMiddleware:
    """
    Role-Based Access Control middleware.

    Enforces role and permission requirements declared
    on Django views using permissions.py decorators.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_view(self, request, view_func, view_args, view_kwargs):
        required_roles = getattr(view_func, "required_roles", None)
        required_permission = getattr(
            view_func,
            "required_permission",
            None,
        )

        # Allow views without RBAC decorators to continue.
        if required_roles is None and required_permission is None:
            return None

        # Require authentication.
        if not request.user.is_authenticated:
            return JsonResponse(
                {
                    "success": False,
                    "detail": "Authentication required.",
                },
                status=401,
            )

        # Retrieve the authenticated user's OJT role.
        user_role = get_user_role(request.user)

        # Reject accounts without a valid OJT role.
        if user_role not in VALID_ROLES:
            return JsonResponse(
                {
                    "success": False,
                    "detail": "Your account does not have a valid OJT role.",
                },
                status=403,
            )

        # Check required roles.
        if (
            required_roles is not None
            and user_role not in required_roles
        ):
            return JsonResponse(
                {
                    "success": False,
                    "detail": "Your role is not authorized to access this endpoint.",
                },
                status=403,
            )

        # Check required permissions.
        if required_permission is not None:
            allowed_permissions = ROLE_PERMISSIONS.get(
                user_role,
                set(),
            )

            if required_permission not in allowed_permissions:
                return JsonResponse(
                    {
                        "success": False,
                        "detail": "You do not have permission to perform this action.",
                    },
                    status=403,
                )

        return None