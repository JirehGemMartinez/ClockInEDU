"""Phase 6.5 tests for Faculty Adviser academic evaluation and grade release."""

import json

from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import (
    Attendance,
    AuditLog,
    DailyLog,
    Evaluation,
    EvaluationCriterion,
    EvaluationScore,
    InternshipPlacement,
    Milestone,
    MilestoneSubmission,
    Organization,
    UserProfile,
    WeeklyReport,
)

from .services.academic_evaluation_service import (
    AcademicEvaluationConflictError,
    AcademicEvaluationNotFoundError,
    InvalidAcademicEvaluationError,
    UnauthorizedAcademicEvaluationAction,
    create_academic_evaluation,
    release_academic_grade,
    update_academic_evaluation,
)


User = get_user_model()


class AcademicEvaluationAPITests(TestCase):

    # ========================================================
    # SHARED TEST DATA
    # ========================================================

    @classmethod
    def setUpTestData(cls):

        cls.student = cls.create_user(
            "academic_student",
            "student",
        )

        cls.other_student = cls.create_user(
            "academic_other_student",
            "student",
        )

        cls.mentor = cls.create_user(
            "academic_mentor",
            "industry_mentor",
        )

        cls.adviser = cls.create_user(
            "academic_adviser",
            "faculty_adviser",
        )

        cls.other_adviser = cls.create_user(
            "academic_other_adviser",
            "faculty_adviser",
        )

        cls.admin = cls.create_user(
            "academic_admin",
            "system_admin",
        )

        cls.organization = Organization.objects.create(
            name="Academic Evaluation Company",
        )

        today = timezone.localdate()

        cls.placement = InternshipPlacement.objects.create(
            student=cls.student,
            organization=cls.organization,
            industry_mentor=cls.mentor,
            faculty_adviser=cls.adviser,
            required_hours=Decimal("8.00"),
            start_date=today - timedelta(days=20),
            end_date=today,
            status="completed",
        )

        cls.other_placement = InternshipPlacement.objects.create(
            student=cls.other_student,
            organization=cls.organization,
            industry_mentor=cls.mentor,
            faculty_adviser=cls.other_adviser,
            required_hours=Decimal("8.00"),
            start_date=today - timedelta(days=20),
            end_date=today,
            status="completed",
        )

        # Academic rubric fixtures.
        # These weights and maximum scores are for tests only.
        # Production values must come from the institution's rubric.

        cls.criterion_a = EvaluationCriterion.objects.create(
            evaluator_role="faculty_adviser",
            name="Academic Criterion A",
            description="Test academic criterion A.",
            weight=Decimal("60.00"),
            maximum_score=Decimal("5.00"),
            is_active=True,
        )

        cls.criterion_b = EvaluationCriterion.objects.create(
            evaluator_role="faculty_adviser",
            name="Academic Criterion B",
            description="Test academic criterion B.",
            weight=Decimal("40.00"),
            maximum_score=Decimal("10.00"),
            is_active=True,
        )

        cls.mentor_criterion = EvaluationCriterion.objects.create(
            evaluator_role="industry_mentor",
            name="Workplace Criterion",
            description="Not an academic criterion.",
            weight=Decimal("100.00"),
            maximum_score=Decimal("5.00"),
            is_active=True,
        )

    @classmethod
    def create_user(cls, username, role):

        user = User.objects.create_user(
            username=username,
            password="test-password",
        )

        UserProfile.objects.create(
            user=user,
            role=role,
        )

        return user

    # ========================================================
    # EVIDENCE FIXTURE
    # ========================================================

    def complete_evidence(self, placement=None):
        """
        Create a complete set of OJT evidence for release tests.

        Includes:
        - Approved attendance and daily log.
        - Approved weekly report.
        - Completed milestone with approved submission.
        - Submitted Mentor workplace evaluation.
        """

        placement = placement or self.placement

        now = timezone.now()
        work_date = timezone.localdate()

        attendance = Attendance.objects.create(
            placement=placement,
            work_date=work_date,
            clock_in=now - timedelta(hours=8),
            clock_out=now,
            break_deduction_minutes=0,
            status="approved",
            reviewed_by=self.mentor,
        )

        DailyLog.objects.create(
            attendance=attendance,
            placement=placement,
            work_date=work_date,
            task_description=(
                "Completed assigned OJT work and documented activities."
            ),
            status="approved",
            reviewed_by=self.mentor,
        )

        WeeklyReport.objects.create(
            placement=placement,
            week_start=work_date - timedelta(days=6),
            week_end=work_date,
            pdf_file="weekly_reports/test-weekly-report.pdf",
            status="approved",
            reviewer_remarks="Reviewed and approved.",
            reviewed_by=self.adviser,
        )

        milestone = Milestone.objects.create(
            placement=placement,
            created_by=self.adviser,
            title="Required Academic Milestone",
            description="Evidence used for final academic evaluation.",
            status="completed",
        )

        MilestoneSubmission.objects.create(
            milestone=milestone,
            submitted_by=placement.student,
            reviewed_by=self.adviser,
            document="",
            original_filename="",
            submission_notes="Submitted and approved milestone evidence.",
            attempt_number=1,
            status="approved",
            feedback="Approved.",
            score=Decimal("90.00"),
            maximum_score=Decimal("100.00"),
            reviewed_at=now,
        )

        Evaluation.objects.create(
            placement=placement,
            evaluator=placement.industry_mentor,
            evaluation_type="workplace",
            status="submitted",
            final_grade=Decimal("90.00"),
            comments="Mentor workplace evaluation completed.",
        )

        return attendance

    # ========================================================
    # SERVICE HELPERS
    # ========================================================

    def create_draft(self, user=None, placement=None):

        return create_academic_evaluation(
            adviser=user or self.adviser,
            placement_id=(placement or self.placement).pk,
        )

    def score_draft(self, evaluation, user=None):

        return update_academic_evaluation(
            adviser=user or self.adviser,
            evaluation_id=evaluation.pk,
            comments=(
                "The Student completed the academic OJT requirements."
            ),
            scores=[
                {
                    "criterion_id": self.criterion_a.pk,
                    "score": "4.00",
                    "remarks": "Strong performance.",
                },
                {
                    "criterion_id": self.criterion_b.pk,
                    "score": "8.00",
                    "remarks": "Requirements met.",
                },
            ],
        )

    # ========================================================
    # API HELPERS
    # ========================================================

    def create_draft_api(self):

        self.client.force_login(self.adviser)

        return self.client.post(
            reverse(
                "api_academic_evaluation_create",
                kwargs={
                    "record_id": self.placement.pk,
                },
            ),
            data="{}",
            content_type="application/json",
        )

    # ========================================================
    # 1. CREATION AND OWNERSHIP
    # ========================================================

    def test_assigned_adviser_can_create_academic_draft(self):

        response = self.create_draft_api()

        self.assertEqual(
            response.status_code,
            201,
            response.content,
        )

        self.assertEqual(
            response.json()["result"]["evaluation_type"],
            "academic",
        )

        self.assertEqual(
            response.json()["result"]["status"],
            "draft",
        )

    def test_unassigned_adviser_cannot_create_for_placement(self):

        with self.assertRaises(
            AcademicEvaluationNotFoundError
        ):
            self.create_draft(
                user=self.other_adviser,
            )

    def test_mentor_student_and_system_admin_cannot_create(self):

        for user in (
            self.mentor,
            self.student,
            self.admin,
        ):
            with self.subTest(role=user.profile.role):
                with self.assertRaises(
                    UnauthorizedAcademicEvaluationAction
                ):
                    self.create_draft(user=user)

    def test_duplicate_academic_evaluation_is_rejected(self):

        self.create_draft()

        with self.assertRaises(
            AcademicEvaluationConflictError
        ):
            self.create_draft()

    # ========================================================
    # 2. RUBRIC AND SCORE VALIDATION
    # ========================================================

    def test_adviser_can_update_draft_comments_and_scores(self):

        evaluation = self.create_draft()

        self.score_draft(evaluation)

        self.assertEqual(
            evaluation.scores.count(),
            2,
        )

        evaluation.refresh_from_db()

        self.assertIn(
            "completed",
            evaluation.comments,
        )

    def test_workplace_criterion_cannot_be_used_in_academic_rubric(self):

        evaluation = self.create_draft()

        with self.assertRaises(
            InvalidAcademicEvaluationError
        ):
            update_academic_evaluation(
                adviser=self.adviser,
                evaluation_id=evaluation.pk,
                scores=[
                    {
                        "criterion_id": self.mentor_criterion.pk,
                        "score": "4",
                    },
                ],
            )

    def test_score_above_criterion_maximum_is_rejected(self):

        evaluation = self.create_draft()

        with self.assertRaises(
            InvalidAcademicEvaluationError
        ):
            update_academic_evaluation(
                adviser=self.adviser,
                evaluation_id=evaluation.pk,
                scores=[
                    {
                        "criterion_id": self.criterion_a.pk,
                        "score": "5.01",
                    },
                ],
            )

    def test_duplicate_criterion_in_payload_is_rejected(self):

        evaluation = self.create_draft()

        with self.assertRaises(
            InvalidAcademicEvaluationError
        ):
            update_academic_evaluation(
                adviser=self.adviser,
                evaluation_id=evaluation.pk,
                scores=[
                    {
                        "criterion_id": self.criterion_a.pk,
                        "score": "4",
                    },
                    {
                        "criterion_id": self.criterion_a.pk,
                        "score": "3",
                    },
                ],
            )

    # ========================================================
    # 3. GRADE RELEASE EVIDENCE VALIDATION
    # ========================================================

    def test_release_requires_completed_placement(self):

        self.complete_evidence()

        self.placement.status = "active"

        self.placement.save(
            update_fields=["status"]
        )

        evaluation = self.create_draft()

        self.score_draft(evaluation)

        with self.assertRaises(
            AcademicEvaluationConflictError
        ):
            release_academic_grade(
                adviser=self.adviser,
                evaluation_id=evaluation.pk,
            )

    def test_release_requires_all_approved_hours(self):

        self.complete_evidence()

        attendance = Attendance.objects.get(
            placement=self.placement,
        )

        attendance.status = "pending"

        attendance.save(
            update_fields=["status"]
        )

        evaluation = self.create_draft()

        self.score_draft(evaluation)

        with self.assertRaises(
            AcademicEvaluationConflictError
        ):
            release_academic_grade(
                adviser=self.adviser,
                evaluation_id=evaluation.pk,
            )

    def test_release_requires_submitted_mentor_evaluation(self):

        self.complete_evidence()

        Evaluation.objects.filter(
            placement=self.placement,
            evaluation_type="workplace",
        ).update(
            status="draft"
        )

        evaluation = self.create_draft()

        self.score_draft(evaluation)

        with self.assertRaises(
            AcademicEvaluationConflictError
        ):
            release_academic_grade(
                adviser=self.adviser,
                evaluation_id=evaluation.pk,
            )

    def test_release_requires_approved_weekly_reports(self):

        self.complete_evidence()

        WeeklyReport.objects.filter(
            placement=self.placement,
        ).update(
            status="pending"
        )

        evaluation = self.create_draft()

        self.score_draft(evaluation)

        with self.assertRaises(
            AcademicEvaluationConflictError
        ):
            release_academic_grade(
                adviser=self.adviser,
                evaluation_id=evaluation.pk,
            )

    def test_release_requires_completed_milestone_and_approved_latest_submission(self):

        self.complete_evidence()

        Milestone.objects.filter(
            placement=self.placement,
        ).update(
            status="open"
        )

        evaluation = self.create_draft()

        self.score_draft(evaluation)

        with self.assertRaises(
            AcademicEvaluationConflictError
        ):
            release_academic_grade(
                adviser=self.adviser,
                evaluation_id=evaluation.pk,
            )

    def test_release_requires_all_academic_rubric_scores(self):

        self.complete_evidence()

        evaluation = self.create_draft()

        EvaluationScore.objects.create(
            evaluation=evaluation,
            criterion=self.criterion_a,
            score=Decimal("4.00"),
        )

        evaluation.comments = "Ready for review."

        evaluation.save(
            update_fields=["comments"]
        )

        with self.assertRaises(
            AcademicEvaluationConflictError
        ):
            release_academic_grade(
                adviser=self.adviser,
                evaluation_id=evaluation.pk,
            )

    def test_release_requires_overall_feedback(self):

        self.complete_evidence()

        evaluation = self.create_draft()

        update_academic_evaluation(
            adviser=self.adviser,
            evaluation_id=evaluation.pk,
            scores=[
                {
                    "criterion_id": self.criterion_a.pk,
                    "score": "4",
                },
                {
                    "criterion_id": self.criterion_b.pk,
                    "score": "8",
                },
            ],
        )

        with self.assertRaises(
            InvalidAcademicEvaluationError
        ):
            release_academic_grade(
                adviser=self.adviser,
                evaluation_id=evaluation.pk,
            )

    # ========================================================
    # 4. FINAL GRADE CALCULATION AND AUDIT
    # ========================================================

    def test_release_calculates_weighted_academic_grade(self):

        self.complete_evidence()

        evaluation = self.create_draft()

        self.score_draft(evaluation)

        released = release_academic_grade(
            adviser=self.adviser,
            evaluation_id=evaluation.pk,
        )

        self.assertEqual(
            released.status,
            "finalized",
        )

        # Test fixture rubric:
        # (4 / 5 * 60) + (8 / 10 * 40) = 80%.
        self.assertEqual(
            released.final_grade,
            Decimal("80.00"),
        )

    def test_release_records_evidence_and_rubric_snapshot_in_audit_log(self):

        self.complete_evidence()

        evaluation = self.create_draft()

        self.score_draft(evaluation)

        release_academic_grade(
            adviser=self.adviser,
            evaluation_id=evaluation.pk,
        )

        audit = AuditLog.objects.get(
            action="academic_evaluation.grade_released",
            object_id=str(evaluation.pk),
        )

        self.assertEqual(
            audit.actor,
            self.adviser,
        )

        self.assertEqual(
            audit.details["final_grade_percent"],
            "80.00",
        )

        self.assertTrue(
            audit.details["evidence_snapshot"]["ready_for_release"]
        )

        self.assertEqual(
            len(audit.details["rubric_snapshot"]),
            2,
        )

    def test_finalized_evaluation_cannot_be_modified(self):

        self.complete_evidence()

        evaluation = self.create_draft()

        self.score_draft(evaluation)

        release_academic_grade(
            adviser=self.adviser,
            evaluation_id=evaluation.pk,
        )

        with self.assertRaises(
            AcademicEvaluationConflictError
        ):
            update_academic_evaluation(
                adviser=self.adviser,
                evaluation_id=evaluation.pk,
                comments="Trying to alter a released grade.",
            )

    # ========================================================
    # 5. STUDENT GRADE RELEASE AND PRIVACY
    # ========================================================

    def test_student_can_view_only_released_own_grade(self):

        self.complete_evidence()

        evaluation = self.create_draft()

        self.score_draft(evaluation)

        self.client.force_login(self.student)

        hidden = self.client.get(
            reverse(
                "api_academic_evaluation_detail",
                kwargs={
                    "record_id": evaluation.pk,
                },
            )
        )

        self.assertEqual(
            hidden.status_code,
            404,
        )

        release_academic_grade(
            adviser=self.adviser,
            evaluation_id=evaluation.pk,
        )

        visible = self.client.get(
            reverse(
                "api_academic_evaluation_detail",
                kwargs={
                    "record_id": evaluation.pk,
                },
            )
        )

        self.assertEqual(
            visible.status_code,
            200,
            visible.content,
        )

        self.assertEqual(
            visible.json()["result"]["status"],
            "finalized",
        )

        self.assertEqual(
            visible.json()["result"]["final_grade_percent"],
            "80.00",
        )

        # Student does not receive internal Mentor evaluation diagnostics.
        self.assertNotIn(
            "evidence",
            visible.json()["result"],
        )

    def test_student_cannot_view_another_students_grade(self):

        self.complete_evidence()

        evaluation = self.create_draft()

        self.score_draft(evaluation)

        release_academic_grade(
            adviser=self.adviser,
            evaluation_id=evaluation.pk,
        )

        self.client.force_login(self.other_student)

        response = self.client.get(
            reverse(
                "api_academic_evaluation_detail",
                kwargs={
                    "record_id": evaluation.pk,
                },
            )
        )

        self.assertEqual(
            response.status_code,
            404,
        )

    def test_adviser_cannot_view_another_advisers_academic_evaluation(self):

        evaluation = self.create_draft()

        self.client.force_login(self.other_adviser)

        response = self.client.get(
            reverse(
                "api_academic_evaluation_detail",
                kwargs={
                    "record_id": evaluation.pk,
                },
            )
        )

        self.assertEqual(
            response.status_code,
            404,
        )

    def test_student_cannot_update_academic_evaluation(self):

        evaluation = self.create_draft()

        self.client.force_login(self.student)

        response = self.client.patch(
            reverse(
                "api_academic_evaluation_detail",
                kwargs={
                    "record_id": evaluation.pk,
                },
            ),
            data=json.dumps({
                "comments": "Unauthorized update.",
            }),
            content_type="application/json",
        )

        self.assertEqual(
            response.status_code,
            403,
        )

    def test_adviser_list_contains_only_own_academic_evaluations(self):

        evaluation = self.create_draft()

        self.client.force_login(self.adviser)

        response = self.client.get(
            reverse("api_academic_evaluation_list")
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        self.assertEqual(
            [
                row["id"]
                for row in response.json()["results"]
            ],
            [evaluation.pk],
        )

    # ========================================================
    # 6. API INPUT VALIDATION
    # ========================================================

    def test_create_rejects_unsupported_client_fields(self):

        self.client.force_login(self.adviser)

        response = self.client.post(
            reverse(
                "api_academic_evaluation_create",
                kwargs={
                    "record_id": self.placement.pk,
                },
            ),
            data=json.dumps({
                "final_grade": "99",
            }),
            content_type="application/json",
        )

        self.assertEqual(
            response.status_code,
            400,
        )

    def test_release_endpoint_rejects_client_supplied_grade(self):

        self.complete_evidence()

        evaluation = self.create_draft()

        self.score_draft(evaluation)

        self.client.force_login(self.adviser)

        response = self.client.post(
            reverse(
                "api_academic_evaluation_release",
                kwargs={
                    "record_id": evaluation.pk,
                },
            ),
            data=json.dumps({
                "final_grade": "100",
            }),
            content_type="application/json",
        )

        self.assertEqual(
            response.status_code,
            400,
        )