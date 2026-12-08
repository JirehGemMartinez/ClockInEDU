
"""
OJT MANAGER — PHASE 6.3 AUTOMATED TESTS

FACULTY MILESTONE GRADING

Coverage:
1. Assigned Faculty Adviser approval.
2. Milestone completion after approval.
3. Revision request and Phase 6.2 resubmission compatibility.
4. Rejection and required feedback.
5. Optional numerical scoring.
6. Score-pair and numeric range validation.
7. Latest-attempt-only grading.
8. Pending-state enforcement.
9. Milestone-state enforcement.
10. Placement assignment and stakeholder authorization.
11. Audit logging.
12. API input validation.
"""

import json

from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TransactionTestCase
from django.urls import reverse
from django.utils import timezone

from .models import (
    AuditLog,
    InternshipPlacement,
    Milestone,
    MilestoneSubmission,
    Organization,
    UserProfile,
)

from .services.milestone_submission_service import (
    submit_milestone_submission,
)


User = get_user_model()


class MilestoneGradingAPITests(TransactionTestCase):
    """Exercise the grading API and the existing submission workflow."""

    password = "OJT_Grading_TestPassword_2026!"

    # ========================================================
    # TEST FIXTURES
    # ========================================================

    def setUp(self):
        super().setUp()

        # ----------------------------------------------------
        # USERS
        # ----------------------------------------------------

        self.student = self.create_user(
            "grading_student",
            "student",
        )

        self.other_student = self.create_user(
            "grading_other_student",
            "student",
        )

        self.adviser = self.create_user(
            "grading_adviser",
            "faculty_adviser",
        )

        self.other_adviser = self.create_user(
            "grading_other_adviser",
            "faculty_adviser",
        )

        self.mentor = self.create_user(
            "grading_mentor",
            "industry_mentor",
        )

        self.admin = self.create_user(
            "grading_admin",
            "system_admin",
        )

        # ----------------------------------------------------
        # ORGANIZATIONS
        # ----------------------------------------------------

        self.organization = Organization.objects.create(
            name="Grading Test Company",
        )

        self.other_organization = Organization.objects.create(
            name="Other Grading Test Company",
        )

        # ----------------------------------------------------
        # PLACEMENTS
        # ----------------------------------------------------

        self.placement = self.create_placement(
            student=self.student,
            adviser=self.adviser,
            organization=self.organization,
        )

        self.other_placement = self.create_placement(
            student=self.other_student,
            adviser=self.other_adviser,
            organization=self.other_organization,
        )

        # ----------------------------------------------------
        # MILESTONES
        # ----------------------------------------------------

        self.milestone = self.create_milestone(
            self.placement,
            "Complete OJT Orientation",
        )

        self.other_milestone = self.create_milestone(
            self.other_placement,
            "Complete Technical Documentation",
        )

    # ========================================================
    # FIXTURE HELPERS
    # ========================================================

    def create_user(self, username, role):

        user = User.objects.create_user(
            username=username,
            password=self.password,
        )

        UserProfile.objects.create(
            user=user,
            role=role,
        )

        return user

    def create_placement(
        self,
        *,
        student,
        adviser,
        organization,
    ):

        today = timezone.localdate()

        return InternshipPlacement.objects.create(
            student=student,
            organization=organization,
            industry_mentor=self.mentor,
            faculty_adviser=adviser,
            required_hours=Decimal("500.00"),
            start_date=today - timedelta(days=30),
            end_date=today + timedelta(days=180),
            status="active",
        )

    def create_milestone(self, placement, title):

        return Milestone.objects.create(
            placement=placement,
            created_by=placement.faculty_adviser,
            title=title,
            description="Complete the assigned OJT requirement.",
            due_date=timezone.localdate() + timedelta(days=7),
            status="open",
        )

    def create_submission(
        self,
        *,
        milestone=None,
        student=None,
        attempt=1,
        status="pending",
        previous=None,
    ):

        milestone = milestone or self.milestone

        student = student or milestone.placement.student

        return MilestoneSubmission.objects.create(
            milestone=milestone,
            submitted_by=student,
            previous_submission=previous,
            attempt_number=attempt,
            status=status,
            submission_notes="Completed the required milestone.",
        )

    def grade_url(self, submission):

        return reverse(
            "api_milestone_submission_grade",
            kwargs={
                "record_id": submission.pk,
            },
        )

    def post_grade(
        self,
        submission,
        payload,
        *,
        user=None,
    ):

        self.client.force_login(user or self.adviser)

        return self.client.post(
            self.grade_url(submission),
            data=json.dumps(payload),
            content_type="application/json",
        )

    # ========================================================
    # 1. APPROVAL AND MILESTONE COMPLETION
    # ========================================================

    def test_assigned_adviser_can_approve_submission(self):

        submission = self.create_submission()

        response = self.post_grade(
            submission,
            {
                "decision": "approved",
                "feedback": "The submitted evidence meets the requirement.",
                "score": "18.50",
                "maximum_score": "20.00",
            },
        )

        self.assertEqual(response.status_code, 200)

        result = response.json()["result"]

        self.assertEqual(result["status"], "approved")
        self.assertEqual(result["score"], "18.50")
        self.assertEqual(result["maximum_score"], "20.00")

        self.assertEqual(
            result["reviewed_by"],
            self.adviser.username,
        )

        submission.refresh_from_db()
        self.milestone.refresh_from_db()

        self.assertEqual(
            submission.reviewed_by,
            self.adviser,
        )

        self.assertIsNotNone(
            submission.reviewed_at,
        )

        self.assertEqual(
            self.milestone.status,
            "completed",
        )

    def test_approval_without_numeric_score_is_allowed(self):

        submission = self.create_submission()

        response = self.post_grade(
            submission,
            {
                "decision": "approved",
                "feedback": "Accepted.",
            },
        )

        self.assertEqual(response.status_code, 200)

        self.assertIsNone(
            response.json()["result"]["score"],
        )

        self.assertIsNone(
            response.json()["result"]["maximum_score"],
        )

    def test_approval_creates_audit_record(self):

        submission = self.create_submission()

        response = self.post_grade(
            submission,
            {
                "decision": "approved",
            },
        )

        self.assertEqual(response.status_code, 200)

        audit = AuditLog.objects.get(
            entity="MilestoneSubmission",
            object_id=str(submission.pk),
        )

        self.assertEqual(
            audit.actor,
            self.adviser,
        )

        self.assertEqual(
            audit.action,
            "milestone_submission.graded",
        )

        self.assertEqual(
            audit.details["decision"],
            "approved",
        )

    # ========================================================
    # 2. REVISION REQUEST WORKFLOW
    # ========================================================

    def test_revision_request_keeps_milestone_open(self):

        submission = self.create_submission()

        response = self.post_grade(
            submission,
            {
                "decision": "revision_requested",
                "feedback": "Please attach the signed orientation sheet.",
            },
        )

        self.assertEqual(response.status_code, 200)

        submission.refresh_from_db()
        self.milestone.refresh_from_db()

        self.assertEqual(
            submission.status,
            "revision_requested",
        )

        self.assertEqual(
            self.milestone.status,
            "open",
        )

        self.assertEqual(
            submission.reviewed_by,
            self.adviser,
        )

    def test_revision_request_allows_phase_6_2_resubmission(self):

        submission = self.create_submission()

        response = self.post_grade(
            submission,
            {
                "decision": "revision_requested",
                "feedback": "Please correct the submitted report.",
            },
        )

        self.assertEqual(response.status_code, 200)

        new_submission = submit_milestone_submission(
            student=self.student,
            milestone_id=self.milestone.pk,
            submission_notes="Corrected report details.",
        )

        self.assertEqual(
            new_submission.attempt_number,
            2,
        )

        self.assertEqual(
            new_submission.previous_submission,
            submission,
        )

        self.assertEqual(
            new_submission.status,
            "pending",
        )

    def test_revision_request_requires_feedback(self):

        submission = self.create_submission()

        response = self.post_grade(
            submission,
            {
                "decision": "revision_requested",
            },
        )

        self.assertEqual(response.status_code, 400)

        submission.refresh_from_db()

        self.assertEqual(
            submission.status,
            "pending",
        )

    # ========================================================
    # 3. REJECTION WORKFLOW
    # ========================================================

    def test_rejection_requires_feedback(self):

        submission = self.create_submission()

        response = self.post_grade(
            submission,
            {
                "decision": "rejected",
            },
        )

        self.assertEqual(response.status_code, 400)

        submission.refresh_from_db()

        self.assertEqual(
            submission.status,
            "pending",
        )

    def test_adviser_can_reject_with_feedback(self):

        submission = self.create_submission()

        response = self.post_grade(
            submission,
            {
                "decision": "rejected",
                "feedback": "The evidence does not demonstrate completion.",
            },
        )

        self.assertEqual(response.status_code, 200)

        submission.refresh_from_db()
        self.milestone.refresh_from_db()

        self.assertEqual(
            submission.status,
            "rejected",
        )

        self.assertEqual(
            self.milestone.status,
            "open",
        )

        self.assertEqual(
            submission.feedback,
            "The evidence does not demonstrate completion.",
        )

    # ========================================================
    # 4. SCORE VALIDATION
    # ========================================================

    def test_score_and_maximum_score_must_be_supplied_together(self):

        submission = self.create_submission()

        response = self.post_grade(
            submission,
            {
                "decision": "approved",
                "score": "10",
            },
        )

        self.assertEqual(response.status_code, 400)

    def test_score_cannot_exceed_maximum_score(self):

        submission = self.create_submission()

        response = self.post_grade(
            submission,
            {
                "decision": "approved",
                "score": "21",
                "maximum_score": "20",
            },
        )

        self.assertEqual(response.status_code, 400)

    def test_score_cannot_be_negative(self):

        submission = self.create_submission()

        response = self.post_grade(
            submission,
            {
                "decision": "approved",
                "score": "-1",
                "maximum_score": "20",
            },
        )

        self.assertEqual(response.status_code, 400)

    def test_maximum_score_must_be_positive(self):

        submission = self.create_submission()

        response = self.post_grade(
            submission,
            {
                "decision": "approved",
                "score": "0",
                "maximum_score": "0",
            },
        )

        self.assertEqual(response.status_code, 400)

    def test_score_rejects_more_than_two_decimal_places(self):

        submission = self.create_submission()

        response = self.post_grade(
            submission,
            {
                "decision": "approved",
                "score": "10.555",
                "maximum_score": "20",
            },
        )

        self.assertEqual(response.status_code, 400)

    # ========================================================
    # 5. SUBMISSION AND MILESTONE STATE VALIDATION
    # ========================================================

    def test_only_latest_submission_attempt_can_be_graded(self):

        first = self.create_submission(
            attempt=1,
            status="revision_requested",
        )

        second = self.create_submission(
            attempt=2,
            status="pending",
            previous=first,
        )

        response = self.post_grade(
            first,
            {
                "decision": "approved",
                "feedback": "Old attempt should not be graded.",
            },
        )

        self.assertEqual(response.status_code, 409)

        second.refresh_from_db()

        self.assertEqual(
            second.status,
            "pending",
        )

    def test_already_reviewed_submission_cannot_be_graded_again(self):

        submission = self.create_submission(
            status="approved",
        )

        response = self.post_grade(
            submission,
            {
                "decision": "approved",
            },
        )

        self.assertEqual(response.status_code, 409)

    def test_cancelled_milestone_submission_cannot_be_graded(self):

        self.milestone.status = "cancelled"

        self.milestone.save(
            update_fields=["status"],
        )

        submission = self.create_submission()

        response = self.post_grade(
            submission,
            {
                "decision": "approved",
            },
        )

        self.assertEqual(response.status_code, 409)

    def test_completed_milestone_submission_cannot_be_graded_again(self):

        self.milestone.status = "completed"

        self.milestone.save(
            update_fields=["status"],
        )

        submission = self.create_submission()

        response = self.post_grade(
            submission,
            {
                "decision": "approved",
            },
        )

        self.assertEqual(response.status_code, 409)

    # ========================================================
    # 6. ROLE AND OWNERSHIP RESTRICTIONS
    # ========================================================

    def test_unassigned_adviser_cannot_grade_submission(self):

        submission = self.create_submission()

        response = self.post_grade(
            submission,
            {
                "decision": "approved",
            },
            user=self.other_adviser,
        )

        self.assertEqual(response.status_code, 404)

    def test_student_cannot_grade_submission(self):

        submission = self.create_submission()

        response = self.post_grade(
            submission,
            {
                "decision": "approved",
            },
            user=self.student,
        )

        self.assertEqual(response.status_code, 403)

    def test_industry_mentor_cannot_grade_submission(self):

        submission = self.create_submission()

        response = self.post_grade(
            submission,
            {
                "decision": "approved",
            },
            user=self.mentor,
        )

        self.assertEqual(response.status_code, 403)

    def test_system_admin_cannot_grade_submission(self):

        submission = self.create_submission()

        response = self.post_grade(
            submission,
            {
                "decision": "approved",
            },
            user=self.admin,
        )

        self.assertEqual(response.status_code, 403)

    # ========================================================
    # 7. API INPUT VALIDATION
    # ========================================================

    def test_unknown_grading_field_is_rejected(self):

        submission = self.create_submission()

        response = self.post_grade(
            submission,
            {
                "decision": "approved",
                "reviewed_by": self.student.pk,
            },
        )

        self.assertEqual(response.status_code, 400)

    def test_invalid_decision_is_rejected(self):

        submission = self.create_submission()

        response = self.post_grade(
            submission,
            {
                "decision": "maybe",
            },
        )

        self.assertEqual(response.status_code, 400)

    def test_invalid_json_is_rejected(self):

        self.client.force_login(self.adviser)

        submission = self.create_submission()

        response = self.client.post(
            self.grade_url(submission),
            data="{bad json",
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 400)
