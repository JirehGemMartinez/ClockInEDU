
from django.conf import settings
from django.core.validators import FileExtensionValidator
from django.db import models

from .services.hours_service import calculate_rendered_hours

from .storage import (
    private_report_storage,
    weekly_report_upload_to,
    milestone_submission_upload_to,
)

from .validators import validate_milestone_document


# ============================================================
# USER, ORGANIZATION, AND PLACEMENT MODELS
# ============================================================

class UserProfile(models.Model):
    ROLE_CHOICES = [
        ("student", "Student Trainee"),
        ("industry_mentor", "Industry Mentor"),
        ("faculty_adviser", "Faculty Adviser"),
        ("system_admin", "System Administrator"),
    ]

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="profile",
    )
    role = models.CharField(
        max_length=30,
        choices=ROLE_CHOICES,
    )
    contact_number = models.CharField(
        max_length=25,
        blank=True,
    )

    def __str__(self):
        return f"{self.user.username} - {self.get_role_display()}"


class Organization(models.Model):
    name = models.CharField(
        max_length=200,
        unique=True,
    )
    address = models.TextField(blank=True)
    contact_person = models.CharField(
        max_length=150,
        blank=True,
    )
    contact_email = models.EmailField(blank=True)
    contact_number = models.CharField(
        max_length=25,
        blank=True,
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


class InternshipPlacement(models.Model):
    STATUS_CHOICES = [
        ("pending", "Pending"),
        ("active", "Active"),
        ("completed", "Completed"),
        ("terminated", "Terminated"),
    ]

    student = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="student_placements",
    )
    organization = models.ForeignKey(
        Organization,
        on_delete=models.PROTECT,
        related_name="placements",
    )
    industry_mentor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="mentor_placements",
    )
    faculty_adviser = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="advised_placements",
    )

    required_hours = models.DecimalField(
        max_digits=7,
        decimal_places=2,
    )
    start_date = models.DateField()
    end_date = models.DateField(
        null=True,
        blank=True,
    )
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="pending",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.student.username} - {self.organization.name}"


# ============================================================
# PHASE 4 — ATTENDANCE AND DAILY LOG MODELS
# ============================================================

class Attendance(models.Model):
    STATUS_CHOICES = [
        ("pending", "Pending"),
        ("approved", "Approved"),
        ("rejected", "Rejected"),
    ]

    placement = models.ForeignKey(
        InternshipPlacement,
        on_delete=models.CASCADE,
        related_name="attendance_records",
    )
    work_date = models.DateField()
    clock_in = models.DateTimeField(
        null=True,
        blank=True,
    )
    clock_out = models.DateTimeField(
        null=True,
        blank=True,
    )
    break_deduction_minutes = models.PositiveIntegerField(
        default=0,
    )
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="pending",
    )
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_attendance",
    )
    reviewed_at = models.DateTimeField(
        null=True,
        blank=True,
    )
    remarks = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["placement", "work_date"],
                name="unique_attendance_per_placement_date",
            ),
        ]

    @property
    def rendered_hours(self):
        return calculate_rendered_hours(
            clock_in=self.clock_in,
            clock_out=self.clock_out,
            break_deduction_minutes=self.break_deduction_minutes,
        )

    def __str__(self):
        return f"{self.placement.student.username} - {self.work_date}"


class AttendanceCorrection(models.Model):
    STATUS_CHOICES = [
        ("pending", "Pending"),
        ("approved", "Approved"),
        ("rejected", "Rejected"),
    ]

    attendance = models.ForeignKey(
        Attendance,
        on_delete=models.CASCADE,
        related_name="correction_requests",
    )
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="attendance_corrections",
    )

    proposed_clock_in = models.DateTimeField(
        null=True,
        blank=True,
    )
    proposed_clock_out = models.DateTimeField(
        null=True,
        blank=True,
    )

    reason = models.TextField()
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="pending",
    )
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_corrections",
    )
    review_comment = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    reviewed_at = models.DateTimeField(
        null=True,
        blank=True,
    )


class DailyLog(models.Model):
    STATUS_CHOICES = [
        ("pending", "Pending"),
        ("approved", "Approved"),
        ("rejected", "Rejected"),
    ]

    attendance = models.OneToOneField(
        Attendance,
        on_delete=models.CASCADE,
        related_name="daily_log",
    )
    placement = models.ForeignKey(
        InternshipPlacement,
        on_delete=models.CASCADE,
        related_name="daily_logs",
    )
    work_date = models.DateField()
    task_description = models.TextField()
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="pending",
    )
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_daily_logs",
    )
    reviewer_remarks = models.TextField(blank=True)
    reviewed_at = models.DateTimeField(
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["placement", "work_date"],
                name="unique_daily_log_per_placement_date",
            ),
        ]

    def __str__(self):
        return f"Daily Log - {self.work_date}"


# ============================================================
# PHASE 5 — WEEKLY REPORT MODEL
# ============================================================

class WeeklyReport(models.Model):
    STATUS_CHOICES = [
        ("pending", "Pending"),
        ("approved", "Approved"),
        ("revision_requested", "Revision Requested"),
        ("rejected", "Rejected"),
    ]

    placement = models.ForeignKey(
        InternshipPlacement,
        on_delete=models.CASCADE,
        related_name="weekly_reports",
    )
    week_start = models.DateField()
    week_end = models.DateField()

    pdf_file = models.FileField(
        storage=private_report_storage,
        upload_to=weekly_report_upload_to,
        validators=[FileExtensionValidator(["pdf"])],
    )
    file_size_bytes = models.PositiveBigIntegerField(
        default=0,
    )

    status = models.CharField(
        max_length=25,
        choices=STATUS_CHOICES,
        default="pending",
    )
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_weekly_reports",
    )
    reviewer_remarks = models.TextField(blank=True)
    uploaded_at = models.DateTimeField(auto_now_add=True)
    reviewed_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["placement", "week_start"],
                name="unique_weekly_report_per_placement",
            ),
        ]


# ============================================================
# PHASE 6 — MILESTONE AND SUBMISSION MODELS
# ============================================================

class Milestone(models.Model):
    STATUS_CHOICES = [
        ("open", "Open"),
        ("completed", "Completed"),
        ("cancelled", "Cancelled"),
    ]

    placement = models.ForeignKey(
        InternshipPlacement,
        on_delete=models.CASCADE,
        related_name="milestones",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_milestones",
    )

    title = models.CharField(max_length=150)
    description = models.TextField(blank=True)
    due_date = models.DateField(
        null=True,
        blank=True,
    )
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="open",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.title


class MilestoneSubmission(models.Model):
    """
    Records one attempt by a Student to complete an academic milestone.

    Each correction or resubmission creates a NEW record.
    Previous submissions remain available for audit and review.

    GRADING RESPONSIBILITY
    ---------------------
    Faculty Adviser:
        Reviews and grades the submitted academic requirement.

    Student Trainee:
        Submits evidence and views grading feedback.

    Industry Mentor:
        Does not grade academic milestone submissions.

    System Administrator:
        Does not perform academic grading.
    """

    STATUS_CHOICES = [
        ("pending", "Pending"),
        ("approved", "Approved"),
        ("revision_requested", "Revision Requested"),
        ("rejected", "Rejected"),
    ]

    # --------------------------------------------------------
    # RELATIONSHIPS
    # --------------------------------------------------------

    milestone = models.ForeignKey(
        Milestone,
        on_delete=models.CASCADE,
        related_name="submissions",
    )
    submitted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="milestone_submissions",
    )
    previous_submission = models.ForeignKey(
        "self",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="revisions",
    )
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_milestone_submissions",
    )

    # --------------------------------------------------------
    # SUBMISSION DOCUMENT
    # --------------------------------------------------------

    document = models.FileField(
        storage=private_report_storage,
        upload_to=milestone_submission_upload_to,
        validators=[validate_milestone_document],
        blank=True,
    )
    original_filename = models.CharField(
        max_length=255,
        blank=True,
    )
    file_size_bytes = models.PositiveBigIntegerField(
        default=0,
    )

    # --------------------------------------------------------
    # SUBMISSION INFORMATION
    # --------------------------------------------------------

    submission_notes = models.TextField(blank=True)
    attempt_number = models.PositiveIntegerField(default=1)

    status = models.CharField(
        max_length=25,
        choices=STATUS_CHOICES,
        default="pending",
    )

    # --------------------------------------------------------
    # FACULTY REVIEW AND GRADING INFORMATION
    # --------------------------------------------------------

    feedback = models.TextField(
        blank=True,
    )

    # Optional numerical result for this milestone attempt.
    # The system does not assume a universal grading scale.
    score = models.DecimalField(
        max_digits=7,
        decimal_places=2,
        null=True,
        blank=True,
    )
    maximum_score = models.DecimalField(
        max_digits=7,
        decimal_places=2,
        null=True,
        blank=True,
    )

    submitted_at = models.DateTimeField(auto_now_add=True)
    reviewed_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    # --------------------------------------------------------
    # DATABASE INTEGRITY
    # --------------------------------------------------------

    class Meta:
        ordering = [
            "milestone_id",
            "attempt_number",
        ]

        constraints = [
            models.UniqueConstraint(
                fields=[
                    "milestone",
                    "submitted_by",
                    "attempt_number",
                ],
                name="unique_milestone_submission_attempt",
            ),
            models.CheckConstraint(
                condition=models.Q(attempt_number__gte=1),
                name="milestone_submission_attempt_positive",
            ),

            # Both grading values must be absent or supplied together.
            # When supplied, the score must be valid and within its maximum.
            models.CheckConstraint(
                condition=(
                    models.Q(
                        score__isnull=True,
                        maximum_score__isnull=True,
                    )
                    | (
                        models.Q(
                            score__isnull=False,
                            maximum_score__isnull=False,
                        )
                        & models.Q(score__gte=0)
                        & models.Q(maximum_score__gt=0)
                        & models.Q(
                            score__lte=models.F("maximum_score")
                        )
                    )
                ),
                name="msub_score_pair_ck",
            ),
        ]

        indexes = [
            models.Index(
                fields=["milestone", "submitted_at"],
                name="msub_history_idx",
            ),
        ]

    def __str__(self):
        return (
            f"{self.milestone.title} - "
            f"Attempt {self.attempt_number} - "
            f"{self.submitted_by.username}"
        )


# ============================================================
# PHASE 6 — EVALUATION MODELS
# ============================================================

class EvaluationCriterion(models.Model):
    """
    Stores configurable evaluation criteria.

    EVALUATOR TYPES
    ---------------
    Industry Mentor:
        Uses criteria for workplace performance evaluation.

    Faculty Adviser:
        Uses criteria for academic evaluation.
    """

    EVALUATOR_CHOICES = [
        ("industry_mentor", "Industry Mentor"),
        ("faculty_adviser", "Faculty Adviser"),
    ]

    evaluator_role = models.CharField(
        max_length=30,
        choices=EVALUATOR_CHOICES,
    )
    name = models.CharField(max_length=150)
    description = models.TextField(blank=True)

    weight = models.DecimalField(
        max_digits=5,
        decimal_places=2,
    )
    maximum_score = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=100,
    )

    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["evaluator_role", "name"],
                name="unique_evaluation_criterion_per_role",
            ),
        ]

    def __str__(self):
        return self.name


class Evaluation(models.Model):
    """
    Stores workplace or academic evaluation records.

    IMPORTANT ROLE SEPARATION
    -------------------------
    Workplace Evaluation:
        Created by the assigned Industry Mentor.

    Academic Evaluation:
        Created by the assigned Faculty Adviser.

    The final academic grade remains separate from the
    Industry Mentor's workplace evaluation.
    """

    TYPE_CHOICES = [
        ("workplace", "Workplace Evaluation"),
        ("academic", "Academic Evaluation"),
    ]

    STATUS_CHOICES = [
        ("draft", "Draft"),
        ("submitted", "Submitted"),
        ("finalized", "Finalized"),
    ]

    placement = models.ForeignKey(
        InternshipPlacement,
        on_delete=models.CASCADE,
        related_name="evaluations",
    )
    evaluator = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="evaluations",
    )
    evaluation_type = models.CharField(
        max_length=20,
        choices=TYPE_CHOICES,
    )

    period_start = models.DateField(
        null=True,
        blank=True,
    )
    period_end = models.DateField(
        null=True,
        blank=True,
    )

    final_grade = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        null=True,
        blank=True,
    )

    comments = models.TextField(blank=True)

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="draft",
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)


class EvaluationScore(models.Model):
    """
    Stores an individual score against an evaluation criterion.

    Each evaluation can have only one score per criterion.
    """

    evaluation = models.ForeignKey(
        Evaluation,
        on_delete=models.CASCADE,
        related_name="scores",
    )
    criterion = models.ForeignKey(
        EvaluationCriterion,
        on_delete=models.PROTECT,
        related_name="scores",
    )

    score = models.DecimalField(
        max_digits=5,
        decimal_places=2,
    )
    remarks = models.TextField(blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["evaluation", "criterion"],
                name="unique_score_per_evaluation_criterion",
            ),
        ]


# ============================================================
# SYSTEM CONFIGURATION AND AUDIT MODELS
# ============================================================

class SystemSetting(models.Model):
    """
    Stores configurable system-level settings.

    Values are stored as JSON to support different setting types.
    """

    key = models.CharField(
        max_length=100,
        unique=True,
    )
    value = models.JSONField()
    description = models.TextField(blank=True)

    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )

    updated_at = models.DateTimeField(auto_now=True)


class AuditLog(models.Model):
    """
    Stores important system activities for accountability.

    Used for tracking sensitive actions such as:
        - Grading decisions
        - Evaluation submissions
        - Administrative changes
        - Other auditable operations
    """

    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )

    action = models.CharField(max_length=100)
    entity = models.CharField(max_length=100)
    object_id = models.CharField(
        max_length=100,
        blank=True,
    )
    details = models.JSONField(
        default=dict,
        blank=True,
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
