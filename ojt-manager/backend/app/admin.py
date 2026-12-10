"""
Django Admin configuration for the OJT Manager application.

The admin site is intended for administrative setup and oversight. Operational
workflows (attendance approval, milestone grading, and evaluations) must still
be performed through their application services and API endpoints.
"""

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.models import Group, User

from .models import (
    Attendance,
    AttendanceCorrection,
    AuditLog,
    DailyLog,
    Evaluation,
    EvaluationCriterion,
    EvaluationScore,
    InternshipPlacement,
    Milestone,
    MilestoneSubmission,
    Organization,
    SystemSetting,
    UserProfile,
    WeeklyReport,
)


# ============================================================
# SHARED ADMIN CONFIGURATION
# ============================================================

class ReadOnlyAdminMixin:
    """Allow eligible staff to inspect records without changing them."""

    actions = None

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        # The admin detail page remains available through view permission,
        # but a user cannot save changes through Django Admin.
        return False

    def has_delete_permission(self, request, obj=None):
        return False


# ============================================================
# USER AND ROLE ADMINISTRATION
# ============================================================

class UserProfileInline(admin.StackedInline):
    model = UserProfile
    can_delete = False
    max_num = 1
    fields = ("role", "contact_number")

    def get_extra(self, request, obj=None, **kwargs):
        # Show a blank profile form only while creating a user.
        return 1 if obj is None else 0


class OJTUserAdmin(UserAdmin):
    """Manage accounts and OJT roles without exposing Django superuser grants."""

    inlines = (UserProfileInline,)

    list_display = (
        "username",
        "email",
        "first_name",
        "last_name",
        "ojt_role",
        "is_active",
        "is_staff",
    )
    list_filter = (
        "is_active",
        "is_staff",
        "profile__role",
    )
    search_fields = (
        "username",
        "email",
        "first_name",
        "last_name",
        "profile__contact_number",
    )
    ordering = ("username",)

    # Do not expose is_staff, is_superuser, groups, or user_permissions
    # to routine OJT account administration.
    fieldsets = (
        (None, {"fields": ("username", "password")}),
        ("Personal information", {
            "fields": ("first_name", "last_name", "email"),
        }),
        ("Account status", {"fields": ("is_active",)}),
        ("Account activity", {
            "fields": ("last_login", "date_joined"),
        }),
    )
    add_fieldsets = (
        (None, {
            "classes": ("wide",),
            "fields": ("username", "password1", "password2"),
        }),
    )
    readonly_fields = ("last_login", "date_joined")
    filter_horizontal = ()

    def get_queryset(self, request):
        return super().get_queryset(request).select_related("profile")

    @admin.display(description="OJT role", ordering="profile__role")
    def ojt_role(self, obj):
        profile = getattr(obj, "profile", None)

        if profile is None:
            return "No role assigned"

        return profile.get_role_display()

    def has_delete_permission(self, request, obj=None):
        # Deactivate accounts instead of deleting users and their history.
        return False


# Extend Django's built-in User administration.
admin.site.unregister(User)
admin.site.register(User, OJTUserAdmin)

# This project uses UserProfile.role and the custom RBAC registry rather than
# Django Groups. Hide Group management to avoid maintaining two role systems.
try:
    admin.site.unregister(Group)
except admin.sites.NotRegistered:
    pass


# ============================================================
# ORGANIZATION ADMINISTRATION
# ============================================================

@admin.register(Organization)
class OrganizationAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "is_active",
        "contact_person",
        "contact_email",
        "contact_number",
    )
    list_filter = ("is_active",)
    search_fields = (
        "name",
        "contact_person",
        "contact_email",
        "contact_number",
    )
    ordering = ("name",)
    readonly_fields = ("created_at",)

    fields = (
        "name",
        "address",
        "contact_person",
        "contact_email",
        "contact_number",
        "is_active",
        "created_at",
    )

    def has_delete_permission(self, request, obj=None):
        # Deactivate organizations instead of deleting historical references.
        return False


# ============================================================
# INTERNSHIP PLACEMENT ADMINISTRATION
# ============================================================

@admin.register(InternshipPlacement)
class InternshipPlacementAdmin(admin.ModelAdmin):
    list_display = (
        "student",
        "organization",
        "industry_mentor",
        "faculty_adviser",
        "status",
        "start_date",
        "end_date",
    )
    list_filter = (
        "status",
        "organization",
    )
    search_fields = (
        "student__username",
        "student__first_name",
        "student__last_name",
        "industry_mentor__username",
        "faculty_adviser__username",
        "organization__name",
    )
    autocomplete_fields = (
        "student",
        "organization",
        "industry_mentor",
        "faculty_adviser",
    )
    readonly_fields = ("created_at",)
    date_hierarchy = "start_date"
    list_select_related = (
        "student",
        "organization",
        "industry_mentor",
        "faculty_adviser",
    )

    fields = (
        "student",
        "organization",
        "industry_mentor",
        "faculty_adviser",
        "required_hours",
        "start_date",
        "end_date",
        "status",
        "created_at",
    )

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        # Keep placement assignments consistent with the OJT role registry.
        if db_field.name == "student":
            kwargs["queryset"] = User.objects.filter(
                profile__role="student",
            ).order_by("username")

        elif db_field.name == "industry_mentor":
            kwargs["queryset"] = User.objects.filter(
                profile__role="industry_mentor",
            ).order_by("username")

        elif db_field.name == "faculty_adviser":
            kwargs["queryset"] = User.objects.filter(
                profile__role="faculty_adviser",
            ).order_by("username")

        return super().formfield_for_foreignkey(
            db_field,
            request,
            **kwargs,
        )

    def has_delete_permission(self, request, obj=None):
        # Terminate or complete placements; do not cascade-delete OJT history.
        return False


# ============================================================
# SYSTEM SETTING ADMINISTRATION
# ============================================================

@admin.register(SystemSetting)
class SystemSettingAdmin(admin.ModelAdmin):
    list_display = (
        "key",
        "updated_by",
        "updated_at",
    )
    search_fields = (
        "key",
        "description",
        "updated_by__username",
    )
    readonly_fields = (
        "updated_by",
        "updated_at",
    )
    ordering = ("key",)

    fields = (
        "key",
        "value",
        "description",
        "updated_by",
        "updated_at",
    )

    def save_model(self, request, obj, form, change):
        # Record which administrator last changed this setting.
        obj.updated_by = request.user
        super().save_model(request, obj, form, change)


# ============================================================
# EVALUATION CRITERIA CONFIGURATION
# ============================================================

@admin.register(EvaluationCriterion)
class EvaluationCriterionAdmin(admin.ModelAdmin):
    """Maintain criteria from the institution's officially approved rubrics."""

    list_display = (
        "name",
        "evaluator_role",
        "weight",
        "maximum_score",
        "is_active",
    )
    list_filter = (
        "evaluator_role",
        "is_active",
    )
    search_fields = (
        "name",
        "description",
    )
    ordering = (
        "evaluator_role",
        "name",
    )

    fields = (
        "evaluator_role",
        "name",
        "description",
        "weight",
        "maximum_score",
        "is_active",
    )

    def has_delete_permission(self, request, obj=None):
        # Deactivate obsolete criteria to preserve evaluation history.
        return False


# ============================================================
# READ-ONLY OPERATIONAL RECORDS
# ============================================================

@admin.register(Attendance)
class AttendanceAdmin(ReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = (
        "placement",
        "work_date",
        "clock_in",
        "clock_out",
        "rendered_hours_display",
        "status",
        "reviewed_by",
    )
    list_filter = (
        "status",
        "work_date",
    )
    search_fields = (
        "placement__student__username",
        "placement__organization__name",
        "reviewed_by__username",
    )
    date_hierarchy = "work_date"
    list_select_related = (
        "placement",
        "reviewed_by",
    )

    fields = (
        "placement",
        "work_date",
        "clock_in",
        "clock_out",
        "break_deduction_minutes",
        "rendered_hours_display",
        "status",
        "reviewed_by",
        "reviewed_at",
        "remarks",
        "created_at",
    )
    readonly_fields = fields

    @admin.display(description="Rendered hours")
    def rendered_hours_display(self, obj):
        return obj.rendered_hours


@admin.register(AttendanceCorrection)
class AttendanceCorrectionAdmin(ReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = (
        "attendance",
        "requested_by",
        "status",
        "created_at",
        "reviewed_by",
    )
    list_filter = (
        "status",
        "created_at",
    )
    search_fields = (
        "requested_by__username",
        "attendance__placement__student__username",
        "reason",
    )
    date_hierarchy = "created_at"
    list_select_related = (
        "attendance",
        "requested_by",
        "reviewed_by",
    )

    fields = (
        "attendance",
        "requested_by",
        "proposed_clock_in",
        "proposed_clock_out",
        "reason",
        "status",
        "reviewed_by",
        "review_comment",
        "created_at",
        "reviewed_at",
    )
    readonly_fields = fields


@admin.register(DailyLog)
class DailyLogAdmin(ReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = (
        "placement",
        "work_date",
        "status",
        "reviewed_by",
        "created_at",
    )
    list_filter = (
        "status",
        "work_date",
    )
    search_fields = (
        "placement__student__username",
        "placement__organization__name",
        "task_description",
        "reviewed_by__username",
    )
    date_hierarchy = "work_date"
    list_select_related = (
        "placement",
        "attendance",
        "reviewed_by",
    )

    fields = (
        "attendance",
        "placement",
        "work_date",
        "task_description",
        "status",
        "reviewed_by",
        "reviewer_remarks",
        "reviewed_at",
        "created_at",
    )
    readonly_fields = fields


@admin.register(WeeklyReport)
class WeeklyReportAdmin(ReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = (
        "placement",
        "week_start",
        "week_end",
        "status",
        "pdf_attached",
        "file_size_bytes",
        "uploaded_at",
        "reviewed_by",
    )
    list_filter = (
        "status",
        "uploaded_at",
    )
    search_fields = (
        "placement__student__username",
        "placement__organization__name",
        "reviewed_by__username",
    )
    date_hierarchy = "uploaded_at"
    list_select_related = (
        "placement",
        "reviewed_by",
    )

    # Do not expose the private storage path or a direct file URL.
    fields = (
        "placement",
        "week_start",
        "week_end",
        "pdf_attached",
        "file_size_bytes",
        "status",
        "reviewed_by",
        "reviewer_remarks",
        "uploaded_at",
        "reviewed_at",
    )
    readonly_fields = fields

    @admin.display(boolean=True, description="PDF attached")
    def pdf_attached(self, obj):
        return bool(obj.pdf_file and obj.pdf_file.name)


@admin.register(Milestone)
class MilestoneAdmin(ReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = (
        "title",
        "placement",
        "created_by",
        "due_date",
        "status",
        "created_at",
    )
    list_filter = (
        "status",
        "due_date",
    )
    search_fields = (
        "title",
        "description",
        "placement__student__username",
        "created_by__username",
    )
    date_hierarchy = "created_at"
    list_select_related = (
        "placement",
        "created_by",
    )

    fields = (
        "placement",
        "created_by",
        "title",
        "description",
        "due_date",
        "status",
        "created_at",
    )
    readonly_fields = fields


@admin.register(MilestoneSubmission)
class MilestoneSubmissionAdmin(ReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = (
        "milestone",
        "submitted_by",
        "attempt_number",
        "status",
        "document_attached",
        "score",
        "maximum_score",
        "submitted_at",
        "reviewed_by",
    )
    list_filter = (
        "status",
        "submitted_at",
        "reviewed_at",
    )
    search_fields = (
        "milestone__title",
        "submitted_by__username",
        "original_filename",
        "reviewed_by__username",
    )
    date_hierarchy = "submitted_at"
    list_select_related = (
        "milestone",
        "submitted_by",
        "reviewed_by",
        "previous_submission",
    )

    # Do not expose the private document storage path or a direct file URL.
    fields = (
        "milestone",
        "submitted_by",
        "previous_submission",
        "reviewed_by",
        "document_attached",
        "original_filename",
        "file_size_bytes",
        "submission_notes",
        "attempt_number",
        "status",
        "feedback",
        "score",
        "maximum_score",
        "submitted_at",
        "reviewed_at",
    )
    readonly_fields = fields

    @admin.display(boolean=True, description="Document attached")
    def document_attached(self, obj):
        return bool(obj.document and obj.document.name)


# ============================================================
# READ-ONLY EVALUATION RECORD INSPECTION
# ============================================================

class EvaluationScoreInline(ReadOnlyAdminMixin, admin.TabularInline):
    model = EvaluationScore
    extra = 0
    fields = (
        "criterion",
        "score",
        "remarks",
    )
    readonly_fields = fields
    show_change_link = False


@admin.register(Evaluation)
class EvaluationAdmin(ReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = (
        "id",
        "placement",
        "evaluator",
        "evaluation_type",
        "status",
        "final_grade",
        "updated_at",
    )
    list_filter = (
        "evaluation_type",
        "status",
        "updated_at",
    )
    search_fields = (
        "placement__student__username",
        "placement__organization__name",
        "evaluator__username",
    )
    date_hierarchy = "updated_at"
    list_select_related = (
        "placement",
        "evaluator",
    )
    inlines = (EvaluationScoreInline,)

    fields = (
        "placement",
        "evaluator",
        "evaluation_type",
        "period_start",
        "period_end",
        "final_grade",
        "comments",
        "status",
        "created_at",
        "updated_at",
    )
    readonly_fields = fields


# ============================================================
# READ-ONLY AUDIT HISTORY
# ============================================================

@admin.register(AuditLog)
class AuditLogAdmin(ReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = (
        "created_at",
        "actor",
        "action",
        "entity",
        "object_id",
    )
    list_filter = (
        "action",
        "entity",
        "created_at",
    )
    search_fields = (
        "actor__username",
        "action",
        "entity",
        "object_id",
    )
    date_hierarchy = "created_at"
    list_select_related = ("actor",)

    fields = (
        "actor",
        "action",
        "entity",
        "object_id",
        "details",
        "created_at",
    )
    readonly_fields = fields


# ============================================================
# ADMIN SITE BRANDING
# ============================================================

admin.site.site_header = "OJT Manager Administration"
admin.site.site_title = "OJT Manager Admin"
admin.site.index_title = "System Administration"