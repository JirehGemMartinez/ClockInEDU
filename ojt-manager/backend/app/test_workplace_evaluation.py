
"""
OJT MANAGER — PHASE 6.4 AUTOMATED TESTS

INDUSTRY MENTOR WORKPLACE EVALUATION

Coverage:
1. Assigned Mentor evaluation creation and placement ownership.
2. Evaluation period validation and duplicate prevention.
3. Criterion score and remarks validation.
4. Required scoring of every active Mentor criterion.
5. Weighted workplace score calculation using configured weights.
6. Draft-only editing and one-way submission.
7. Faculty Adviser access after Mentor submission.
8. Student, Administrator, unassigned Mentor, and unassigned Adviser restrictions.
9. Audit logging for creation, updates, and submission.
10. Separation from Faculty academic grading.
"""

import json

from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import (
    AuditLog,
    Evaluation,
    EvaluationCriterion,
    EvaluationScore,
    InternshipPlacement,
    Organization,
    UserProfile,
)


User = get_user_model()


class WorkplaceEvaluationAPITests(TestCase):
    """Verify the Industry Mentor workplace evaluation workflow."""

    # ========================================================
    # SHARED TEST DATA
    # ========================================================

    @classmethod
    def setUpTestData(cls):

        # ----------------------------------------------------
        # USERS
        # ----------------------------------------------------

        cls.student = cls.create_user(
            "workplace_student",
            "student",
        )

        cls.other_student = cls.create_user(
            "workplace_other_student",
            "student",
        )

        cls.mentor = cls.create_user(
            "workplace_mentor",
            "industry_mentor",
        )

        cls.other_mentor = cls.create_user(
            "workplace_other_mentor",
            "industry_mentor",
        )

        cls.adviser = cls.create_user(
            "workplace_adviser",
            "faculty_adviser",
        )

        cls.other_adviser = cls.create_user(
            "workplace_other_adviser",
            "faculty_adviser",
        )

        cls.admin = cls.create_user(
            "workplace_admin",
            "system_admin",
        )

        # ----------------------------------------------------
        # ORGANIZATIONS
        # ----------------------------------------------------

        cls.organization = Organization.objects.create(
            name="Workplace Evaluation Company",
        )

        cls.other_organization = Organization.objects.create(
            name="Other Workplace Evaluation Company",
        )

        # ----------------------------------------------------
        # PLACEMENTS
        # ----------------------------------------------------

        today = timezone.localdate()

        cls.placement = InternshipPlacement.objects.create(
            student=cls.student,
            organization=cls.organization,
            industry_mentor=cls.mentor,
            faculty_adviser=cls.adviser,
            required_hours=Decimal("500.00"),
            start_date=today - timedelta(days=30),
            end_date=today + timedelta(days=60),
            status="active",
        )

        cls.other_placement = InternshipPlacement.objects.create(
            student=cls.other_student,
            organization=cls.other_organization,
            industry_mentor=cls.other_mentor,
            faculty_adviser=cls.other_adviser,
            required_hours=Decimal("500.00"),
            start_date=today - timedelta(days=30),
            end_date=today + timedelta(days=60),
            status="active",
        )

        # ----------------------------------------------------
        # CONFIGURED INDUSTRY MENTOR EVALUATION CRITERIA
        # ----------------------------------------------------
        # These are test fixtures only.
        # Production criteria and weights must come from the actual
        # institution/company workplace evaluation rubric.

        cls.criterion_a = EvaluationCriterion.objects.create(
            evaluator_role="industry_mentor",
            name="Test Criterion A",
            description="Test fixture criterion A.",
            weight=Decimal("60.00"),
            maximum_score=Decimal("5.00"),
            is_active=True,
        )

        cls.criterion_b = EvaluationCriterion.objects.create(
            evaluator_role="industry_mentor",
            name="Test Criterion B",
            description="Test fixture criterion B.",
            weight=Decimal("40.00"),
            maximum_score=Decimal("10.00"),
            is_active=True,
        )

        cls.academic_criterion = EvaluationCriterion.objects.create(
            evaluator_role="faculty_adviser",
            name="Test Academic Criterion",
            description="Must not be used in a workplace evaluation.",
            weight=Decimal("100.00"),
            maximum_score=Decimal("100.00"),
            is_active=True,
        )

    @classmethod
    def create_user(cls, username, role):
        """
        Create a test account and OJT role profile.

        Password authentication is not needed in these tests.
        force_login() establishes the authenticated test session.
        """

        user = User.objects.create(
            username=username,
        )

        UserProfile.objects.create(
            user=user,
            role=role,
        )

        return user

    # ========================================================
    # REQUEST HELPERS
    # ========================================================

    def create_evaluation(
        self,
        *,
        period_start=None,
        period_end=None,
        user=None,
    ):

        self.client.force_login(
            user or self.mentor
        )

        payload = {}

        if period_start is not None:
            payload["period_start"] = period_start.isoformat()

        if period_end is not None:
            payload["period_end"] = period_end.isoformat()

        response = self.client.post(
            reverse(
                "api_workplace_evaluation_create",
                kwargs={
                    "record_id": self.placement.pk,
                },
            ),
            data=json.dumps(payload),
            content_type="application/json",
        )

        return response

    def create_draft(self):

        response = self.create_evaluation()

        self.assertEqual(
            response.status_code,
            201,
            response.content,
        )

        return Evaluation.objects.get(
            pk=response.json()["result"]["id"]
        )

    def update_evaluation(
        self,
        evaluation,
        payload,
        *,
        user=None,
    ):

        self.client.force_login(
            user or self.mentor
        )

        return self.client.patch(
            reverse(
                "api_workplace_evaluation_detail",
                kwargs={
                    "record_id": evaluation.pk,
                },
            ),
            data=json.dumps(payload),
            content_type="application/json",
        )

    def submit_evaluation(
        self,
        evaluation,
        *,
        user=None,
    ):

        self.client.force_login(
            user or self.mentor
        )

        return self.client.post(
            reverse(
                "api_workplace_evaluation_submit",
                kwargs={
                    "record_id": evaluation.pk,
                },
            ),
            data="{}",
            content_type="application/json",
        )

    def add_all_scores(self, evaluation):

        return self.update_evaluation(
            evaluation,
            {
                "comments": (
                    "The Student demonstrated the expected workplace performance."
                ),

                "scores": [
                    {
                        "criterion_id": self.criterion_a.pk,
                        "score": "4.00",
                        "remarks": "Good performance in this area.",
                    },
                    {
                        "criterion_id": self.criterion_b.pk,
                        "score": "8.00",
                        "remarks": "Consistent performance.",
                    },
                ],
            },
        )

    # ========================================================
    # 1. CREATE AND PLACEMENT OWNERSHIP
    # ========================================================

    def test_assigned_mentor_can_create_workplace_evaluation(self):

        response = self.create_evaluation()

        self.assertEqual(response.status_code, 201)

        result = response.json()["result"]

        self.assertEqual(
            result["evaluation_type"],
            "workplace",
        )

        self.assertEqual(
            result["status"],
            "draft",
        )

        self.assertEqual(
            result["placement_id"],
            self.placement.pk,
        )

        self.assertEqual(
            result["student"]["id"],
            self.student.pk,
        )

        self.assertEqual(
            len(result["criteria"]),
            2,
        )

        evaluation = Evaluation.objects.get(
            pk=result["id"]
        )

        self.assertEqual(
            evaluation.evaluator,
            self.mentor,
        )

        self.assertEqual(
            evaluation.placement,
            self.placement,
        )

        self.assertEqual(
            evaluation.evaluation_type,
            "workplace",
        )

    def test_unassigned_mentor_cannot_create_evaluation_for_placement(self):

        response = self.create_evaluation(
            user=self.other_mentor,
        )

        self.assertEqual(response.status_code, 404)

    def test_faculty_adviser_cannot_create_workplace_evaluation(self):

        response = self.create_evaluation(
            user=self.adviser,
        )

        self.assertEqual(response.status_code, 403)

    def test_student_cannot_create_workplace_evaluation(self):

        response = self.create_evaluation(
            user=self.student,
        )

        self.assertEqual(response.status_code, 403)

    def test_system_admin_cannot_create_workplace_evaluation(self):

        response = self.create_evaluation(
            user=self.admin,
        )

        self.assertEqual(response.status_code, 403)

    def test_duplicate_placement_period_evaluation_is_rejected(self):

        self.create_draft()

        response = self.create_evaluation()

        self.assertEqual(response.status_code, 409)

        self.assertEqual(
            Evaluation.objects.filter(
                placement=self.placement,
                evaluation_type="workplace",
            ).count(),
            1,
        )

    def test_evaluation_period_requires_both_dates(self):

        response = self.create_evaluation(
            period_start=date(2026, 12, 1),
        )

        self.assertEqual(response.status_code, 400)

    def test_evaluation_period_start_cannot_follow_end(self):

        response = self.create_evaluation(
            period_start=date(2026, 12, 10),
            period_end=date(2026, 12, 1),
        )

        self.assertEqual(response.status_code, 400)

    # ========================================================
    # 2. SAVE COMMENTS AND CRITERION SCORES
    # ========================================================

    def test_mentor_can_save_comments_and_scores(self):

        evaluation = self.create_draft()

        response = self.add_all_scores(evaluation)

        self.assertEqual(
            response.status_code,
            200,
            response.content,
        )

        evaluation.refresh_from_db()

        self.assertIn(
            "expected workplace performance",
            evaluation.comments,
        )

        self.assertEqual(
            evaluation.status,
            "draft",
        )

        self.assertEqual(
            evaluation.scores.count(),
            2,
        )

        saved = EvaluationScore.objects.get(
            evaluation=evaluation,
            criterion=self.criterion_a,
        )

        self.assertEqual(
            saved.score,
            Decimal("4.00"),
        )

        self.assertEqual(
            saved.remarks,
            "Good performance in this area.",
        )

    def test_academic_adviser_criterion_cannot_be_used_by_mentor(self):

        evaluation = self.create_draft()

        response = self.update_evaluation(
            evaluation,
            {
                "scores": [
                    {
                        "criterion_id": self.academic_criterion.pk,
                        "score": "90.00",
                    },
                ],
            },
        )

        self.assertEqual(response.status_code, 400)

        self.assertEqual(
            evaluation.scores.count(),
            0,
        )

    def test_unknown_criterion_is_rejected(self):

        evaluation = self.create_draft()

        response = self.update_evaluation(
            evaluation,
            {
                "scores": [
                    {
                        "criterion_id": 999999,
                        "score": "4.00",
                    },
                ],
            },
        )

        self.assertEqual(response.status_code, 400)

    def test_score_cannot_exceed_criterion_maximum(self):

        evaluation = self.create_draft()

        response = self.update_evaluation(
            evaluation,
            {
                "scores": [
                    {
                        "criterion_id": self.criterion_a.pk,
                        "score": "5.01",
                    },
                ],
            },
        )

        self.assertEqual(response.status_code, 400)

    def test_negative_score_is_rejected(self):

        evaluation = self.create_draft()

        response = self.update_evaluation(
            evaluation,
            {
                "scores": [
                    {
                        "criterion_id": self.criterion_a.pk,
                        "score": "-1.00",
                    },
                ],
            },
        )

        self.assertEqual(response.status_code, 400)

    def test_duplicate_criterion_in_same_payload_is_rejected(self):

        evaluation = self.create_draft()

        response = self.update_evaluation(
            evaluation,
            {
                "scores": [
                    {
                        "criterion_id": self.criterion_a.pk,
                        "score": "3.00",
                    },
                    {
                        "criterion_id": self.criterion_a.pk,
                        "score": "4.00",
                    },
                ],
            },
        )

        self.assertEqual(response.status_code, 400)

    def test_unsupported_evaluation_update_field_is_rejected(self):

        evaluation = self.create_draft()

        response = self.update_evaluation(
            evaluation,
            {
                "evaluator": self.student.pk,
            },
        )

        self.assertEqual(response.status_code, 400)

    # ========================================================
    # 3. SUBMISSION AND WEIGHTED WORKPLACE RESULT
    # ========================================================

    def test_submission_requires_every_active_mentor_criterion(self):

        evaluation = self.create_draft()

        response = self.update_evaluation(
            evaluation,
            {
                "comments": "Workplace observations recorded.",

                "scores": [
                    {
                        "criterion_id": self.criterion_a.pk,
                        "score": "4.00",
                    },
                ],
            },
        )

        self.assertEqual(response.status_code, 200)

        response = self.submit_evaluation(evaluation)

        self.assertEqual(response.status_code, 409)

        evaluation.refresh_from_db()

        self.assertEqual(
            evaluation.status,
            "draft",
        )

    def test_submission_requires_overall_comments(self):

        evaluation = self.create_draft()

        response = self.update_evaluation(
            evaluation,
            {
                "scores": [
                    {
                        "criterion_id": self.criterion_a.pk,
                        "score": "4.00",
                    },
                    {
                        "criterion_id": self.criterion_b.pk,
                        "score": "8.00",
                    },
                ],
            },
        )

        self.assertEqual(response.status_code, 200)

        response = self.submit_evaluation(evaluation)

        self.assertEqual(response.status_code, 400)

    def test_submit_calculates_weighted_workplace_score(self):

        evaluation = self.create_draft()

        response = self.add_all_scores(evaluation)

        self.assertEqual(response.status_code, 200)

        response = self.submit_evaluation(evaluation)

        self.assertEqual(
            response.status_code,
            200,
            response.content,
        )

        evaluation.refresh_from_db()

        # Criterion A: (4 / 5) * 60 = 48
        # Criterion B: (8 / 10) * 40 = 32
        # Weighted percentage: (48 + 32) / (60 + 40) * 100 = 80.00

        self.assertEqual(
            evaluation.status,
            "submitted",
        )

        self.assertEqual(
            evaluation.final_grade,
            Decimal("80.00"),
        )

        self.assertEqual(
            evaluation.evaluation_type,
            "workplace",
        )

    def test_submitted_evaluation_cannot_be_modified(self):

        evaluation = self.create_draft()

        self.add_all_scores(evaluation)

        response = self.submit_evaluation(evaluation)

        self.assertEqual(response.status_code, 200)

        response = self.update_evaluation(
            evaluation,
            {
                "comments": "Attempted modification after submission.",
            },
        )

        self.assertEqual(response.status_code, 409)

    def test_submitted_evaluation_cannot_be_submitted_again(self):

        evaluation = self.create_draft()

        self.add_all_scores(evaluation)

        self.assertEqual(
            self.submit_evaluation(evaluation).status_code,
            200,
        )

        response = self.submit_evaluation(evaluation)

        self.assertEqual(response.status_code, 409)

    # ========================================================
    # 4. FACULTY ADVISER VISIBILITY
    # ========================================================

    def test_assigned_adviser_can_view_submitted_workplace_evaluation(self):

        evaluation = self.create_draft()

        self.add_all_scores(evaluation)

        self.assertEqual(
            self.submit_evaluation(evaluation).status_code,
            200,
        )

        self.client.force_login(self.adviser)

        response = self.client.get(
            reverse(
                "api_workplace_evaluation_detail",
                kwargs={
                    "record_id": evaluation.pk,
                },
            )
        )

        self.assertEqual(response.status_code, 200)

        self.assertEqual(
            response.json()["result"]["status"],
            "submitted",
        )

        self.assertEqual(
            response.json()["result"]["overall_score_percent"],
            "80.00",
        )

    def test_assigned_adviser_cannot_view_mentor_draft(self):

        evaluation = self.create_draft()

        self.client.force_login(self.adviser)

        response = self.client.get(
            reverse(
                "api_workplace_evaluation_detail",
                kwargs={
                    "record_id": evaluation.pk,
                },
            )
        )

        self.assertEqual(response.status_code, 404)

    def test_unassigned_adviser_cannot_view_workplace_evaluation(self):

        evaluation = self.create_draft()

        self.add_all_scores(evaluation)

        self.assertEqual(
            self.submit_evaluation(evaluation).status_code,
            200,
        )

        self.client.force_login(self.other_adviser)

        response = self.client.get(
            reverse(
                "api_workplace_evaluation_detail",
                kwargs={
                    "record_id": evaluation.pk,
                },
            )
        )

        self.assertEqual(response.status_code, 404)

    def test_student_cannot_view_workplace_evaluation(self):

        evaluation = self.create_draft()

        self.client.force_login(self.student)

        response = self.client.get(
            reverse(
                "api_workplace_evaluation_detail",
                kwargs={
                    "record_id": evaluation.pk,
                },
            )
        )

        self.assertEqual(response.status_code, 403)

    def test_other_mentor_cannot_view_another_mentors_evaluation(self):

        evaluation = self.create_draft()

        self.client.force_login(self.other_mentor)

        response = self.client.get(
            reverse(
                "api_workplace_evaluation_detail",
                kwargs={
                    "record_id": evaluation.pk,
                },
            )
        )

        self.assertEqual(response.status_code, 404)

    def test_adviser_list_excludes_drafts(self):

        self.create_draft()

        self.client.force_login(self.adviser)

        response = self.client.get(
            reverse("api_workplace_evaluation_list")
        )

        self.assertEqual(response.status_code, 200)

        self.assertEqual(
            response.json()["count"],
            0,
        )

    # ========================================================
    # 5. AUDIT AND ROLE BOUNDARIES
    # ========================================================

    def test_creation_update_and_submission_are_audited(self):

        evaluation = self.create_draft()

        self.add_all_scores(evaluation)

        self.assertEqual(
            self.submit_evaluation(evaluation).status_code,
            200,
        )

        actions = set(
            AuditLog.objects.filter(
                entity="Evaluation",
                object_id=str(evaluation.pk),
            ).values_list(
                "action",
                flat=True,
            )
        )

        self.assertIn(
            "workplace_evaluation.created",
            actions,
        )

        self.assertIn(
            "workplace_evaluation.draft_updated",
            actions,
        )

        self.assertIn(
            "workplace_evaluation.submitted",
            actions,
        )

    def test_faculty_adviser_cannot_edit_mentor_workplace_evaluation(self):

        evaluation = self.create_draft()

        response = self.update_evaluation(
            evaluation,
            {
                "comments": "Adviser cannot change Mentor's assessment.",
            },
            user=self.adviser,
        )

        self.assertEqual(response.status_code, 403)

    def test_faculty_adviser_cannot_submit_mentor_workplace_evaluation(self):

        evaluation = self.create_draft()

        response = self.submit_evaluation(
            evaluation,
            user=self.adviser,
        )

        self.assertEqual(response.status_code, 403)

    def test_final_workplace_result_is_not_an_academic_evaluation(self):

        evaluation = self.create_draft()

        self.add_all_scores(evaluation)

        self.assertEqual(
            self.submit_evaluation(evaluation).status_code,
            200,
        )

        evaluation.refresh_from_db()

        self.assertEqual(
            evaluation.evaluation_type,
            "workplace",
        )

        self.assertNotEqual(
            evaluation.evaluation_type,
            "academic",
        )
