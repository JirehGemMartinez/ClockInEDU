
from django.urls import path

from . import views
from . import dashboard_views
from . import mentor_dashboard_views
from . import staff_dashboard_views
from . import chart_data_views

from . import milestone_grading_views
from . import workplace_evaluation_views
from . import academic_evaluation_views


urlpatterns = [

    # ========================================================
    # AUTHENTICATION AND ACCOUNT SECURITY
    # ========================================================

    path(
        "csrf/",
        views.csrf_token,
        name="api_csrf",
    ),

    path(
        "login/",
        views.login_view,
        name="api_login",
    ),

    path(
        "logout/",
        views.logout_view,
        name="api_logout",
    ),

    path(
        "me/",
        views.current_user,
        name="api_current_user",
    ),

    path(
        "password/change/",
        views.change_password_view,
        name="api_password_change",
    ),

    # ========================================================
    # PROTECTED PLACEMENTS
    # ========================================================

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

    # ========================================================
    # ATTENDANCE AND DAILY LOG READ ENDPOINTS
    # ========================================================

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

    # ========================================================
    # PHASE 4 — ATTENDANCE ACTIONS
    # ========================================================

    path(
        "attendance/clock-in/",
        views.attendance_clock_in,
        name="api_attendance_clock_in",
    ),

    path(
        "attendance/<int:record_id>/clock-out/",
        views.attendance_clock_out,
        name="api_attendance_clock_out",
    ),

    path(
        "attendance/<int:record_id>/review/",
        views.attendance_review_view,
        name="api_attendance_review",
    ),

    # ========================================================
    # PHASE 4 — DAILY LOG REVIEW AND PROGRESS
    # ========================================================

    path(
        "daily-logs/<int:record_id>/review/",
        views.daily_log_review_view,
        name="api_daily_log_review",
    ),

    path(
        "progress/",
        views.placement_progress_view,
        name="api_placement_progress",
    ),

    # ========================================================
    # PHASE 5 — WEEKLY REPORT MANAGEMENT
    # ========================================================

    path(
        "weekly-reports/",
        views.weekly_report_list,
        name="api_weekly_report_list",
    ),

    path(
        "weekly-reports/<int:record_id>/",
        views.weekly_report_detail,
        name="api_weekly_report_detail",
    ),

    path(
        "weekly-reports/<int:record_id>/review/",
        views.weekly_report_review_view,
        name="api_weekly_report_review",
    ),

    path(
        "weekly-reports/<int:record_id>/download/",
        views.weekly_report_download,
        name="api_weekly_report_download",
    ),

    # ========================================================
    # PHASE 6.1 — MILESTONE MANAGEMENT
    # ========================================================

    path(
        "milestones/",
        views.milestone_list,
        name="api_milestone_list",
    ),

    path(
        "milestones/<int:record_id>/",
        views.milestone_detail,
        name="api_milestone_detail",
    ),

    path(
        "milestones/<int:record_id>/cancel/",
        views.milestone_cancel_view,
        name="api_milestone_cancel",
    ),

    # ========================================================
    # PHASE 6.2 — STUDENT MILESTONE SUBMISSIONS
    # ========================================================

    path(
        "milestones/<int:record_id>/submissions/",
        views.milestone_submission_create_view,
        name="api_milestone_submission_create",
    ),

    path(
        "milestone-submissions/",
        views.milestone_submission_list,
        name="api_milestone_submission_list",
    ),

    path(
        "milestone-submissions/<int:record_id>/",
        views.milestone_submission_detail,
        name="api_milestone_submission_detail",
    ),

    path(
        "milestone-submissions/<int:record_id>/download/",
        views.milestone_submission_download,
        name="api_milestone_submission_download",
    ),

    # ========================================================
    # PHASE 6.3 — FACULTY MILESTONE GRADING
    # ========================================================

    path(
        "milestone-submissions/<int:record_id>/grade/",
        milestone_grading_views.milestone_submission_grade_view,
        name="api_milestone_submission_grade",
    ),

    # ========================================================
    # PHASE 6.4 — INDUSTRY MENTOR WORKPLACE EVALUATION
    # ========================================================

    path(
        "workplace-evaluations/",
        workplace_evaluation_views.workplace_evaluation_list_view,
        name="api_workplace_evaluation_list",
    ),

    path(
        "placements/<int:record_id>/workplace-evaluations/",
        workplace_evaluation_views.workplace_evaluation_create_view,
        name="api_workplace_evaluation_create",
    ),

    path(
        "workplace-evaluations/<int:record_id>/",
        workplace_evaluation_views.workplace_evaluation_detail_view,
        name="api_workplace_evaluation_detail",
    ),

    path(
        "workplace-evaluations/<int:record_id>/submit/",
        workplace_evaluation_views.workplace_evaluation_submit_view,
        name="api_workplace_evaluation_submit",
    ),

    # ========================================================
    # PHASE 6.5 — FACULTY ADVISER FINAL ACADEMIC EVALUATION
    # ========================================================

    path(
        "academic-evaluations/",
        academic_evaluation_views.academic_evaluation_list_view,
        name="api_academic_evaluation_list",
    ),

    path(
        "placements/<int:record_id>/academic-evaluations/",
        academic_evaluation_views.academic_evaluation_create_view,
        name="api_academic_evaluation_create",
    ),

    path(
        "academic-evaluations/<int:record_id>/",
        academic_evaluation_views.academic_evaluation_detail_view,
        name="api_academic_evaluation_detail",
    ),

    path(
        "academic-evaluations/<int:record_id>/release/",
        academic_evaluation_views.academic_evaluation_release_view,
        name="api_academic_evaluation_release",
    ),

    # ========================================================
    # PHASE 7.3 — STUDENT DASHBOARD API
    # ========================================================

    path(
        "dashboard/student/",
        dashboard_views.student_dashboard_view,
        name="api_student_dashboard",
    ),

    # ========================================================
    # PHASE 7.4 — INDUSTRY MENTOR DASHBOARD API
    # ========================================================

    path(
        "dashboard/mentor/",
        mentor_dashboard_views.mentor_dashboard_view,
        name="api_mentor_dashboard",
    ),

    # ========================================================
    # PHASE 7.5 — FACULTY ADVISER DASHBOARD API
    # ========================================================

    path(
        "dashboard/adviser/",
        staff_dashboard_views.faculty_adviser_dashboard_view,
        name="api_faculty_adviser_dashboard",
    ),

    # ========================================================
    # PHASE 7.5 — SYSTEM ADMINISTRATOR DASHBOARD API
    # ========================================================

    path(
        "dashboard/admin/",
        staff_dashboard_views.system_admin_dashboard_view,
        name="api_system_admin_dashboard",
    ),

    # ========================================================
    # PHASE 7.6 — ROLE-AWARE CHART DATA API
    # ========================================================

    path(
        "dashboard/charts/",
        chart_data_views.dashboard_chart_data_view,
        name="api_dashboard_chart_data",
    ),

]
