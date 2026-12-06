from django.urls import path
from . import views


urlpatterns = [
    # CSRF
    path(
        "csrf/",
        views.csrf_token,
        name="api_csrf"
    ),

    # Authentication
    path(
        "login/",
        views.login_view,
        name="api_login"
    ),

    path(
        "logout/",
        views.logout_view,
        name="api_logout"
    ),

    path(
        "me/",
        views.current_user,
        name="api_current_user"
    ),

    # Account Security
    path(
        "password/change/",
        views.change_password_view,
        name="api_password_change"
    ),

    # Protected Placements
    path(
        "placements/",
        views.placement_list,
        name="api_placement_list",
    ),
    path(
        "placements/<int:record_id>/",
        views.placement_detail,
        name="api_placement_detail",
    ),

    # Protected Attendance
    path(
        "attendance/",
        views.attendance_list,
        name="api_attendance_list",
    ),
    path(
        "attendance/<int:record_id>/",
        views.attendance_detail,
        name="api_attendance_detail",
    ),

    # Protected Daily Logs
    path(
        "daily-logs/",
        views.daily_log_list,
        name="api_daily_log_list",
    ),
    path(
        "daily-logs/<int:record_id>/",
        views.daily_log_detail,
        name="api_daily_log_detail",
    ),
]