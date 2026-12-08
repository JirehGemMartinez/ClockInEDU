"""
OJT MANAGER — PHASE 6.2 TESTS

STUDENT MILESTONE SUBMISSIONS

Coverage:
1. Initial submission.
2. Notes-only submission.
3. Document-only submission.
4. Document validation.
5. Upload-size restrictions.
6. Student placement ownership.
7. Stakeholder permission restrictions.
8. Milestone state validation.
9. Duplicate submission prevention.
10. Revision attempt numbering.
11. Previous submission preservation.
12. Student and Adviser submission access.
13. Protected document downloads.
"""

import json
import tempfile

from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TransactionTestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .models import (
    InternshipPlacement,
    Milestone,
    MilestoneSubmission,
    Organization,
    UserProfile,
)

from .storage import private_report_storage


User = get_user_model()

VALID_PDF = (
    b"%PDF-1.4\n"
    b"1 0 obj\n"
    b"<< /Type /Catalog >>\n"
    b"endobj\n"
    b"%%EOF\n"
)


class MilestoneSubmissionAPITests(TransactionTestCase):

    password = "OJT_Submission_TestPassword_2026!"

    def setUp(self):

        super().setUp()

        # ----------------------------------------------------
        # Use temporary private storage during testing.
        # ----------------------------------------------------

        self.original_storage_location = (
            private_report_storage._location
        )

        self.original_storage_base_url = (
            private_report_storage._base_url
        )

        self.temporary_storage = tempfile.TemporaryDirectory(
            prefix="ojt-milestone-tests-"
        )

        private_report_storage._location = (
            self.temporary_storage.name
        )

        private_report_storage._base_url = None

        private_report_storage.__dict__.pop(
            "base_location", None
        )

        private_report_storage.__dict__.pop(
            "location", None
        )

        private_report_storage.__dict__.pop(
            "base_url", None
        )

        # Register storage cleanup first.
        # Individual response cleanup callbacks are registered later.
        # Django/unittest executes cleanup callbacks in reverse order.
        # Therefore, responses close before the temporary directory
        # is removed.
        self.addCleanup(self.restore_private_storage)

        # ----------------------------------------------------
        # USERS
        # ----------------------------------------------------

        self.student = self.create_user(
            "submission_student",
            "student",
        )

        self.other_student = self.create_user(
            "submission_other_student",
            "student",
        )

        self.adviser = self.create_user(
            "submission_adviser",
            "faculty_adviser",
        )

        self.other_adviser = self.create_user(
            "submission_other_adviser",
            "faculty_adviser",
        )

        self.mentor = self.create_user(
            "submission_mentor",
            "industry_mentor",
        )

        self.admin = self.create_user(
            "submission_admin",
            "system_admin",
        )

        # ----------------------------------------------------
        # ORGANIZATIONS
        # ----------------------------------------------------

        self.organization = Organization.objects.create(
            name="Submission Test Company",
        )

        self.other_organization = Organization.objects.create(
            name="Other Submission Test Company",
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

    def restore_private_storage(self):

        private_report_storage._location = (
            self.original_storage_location
        )

        private_report_storage._base_url = (
            self.original_storage_base_url
        )

        private_report_storage.__dict__.pop(
            "base_location", None
        )

        private_report_storage.__dict__.pop(
            "location", None
        )

        private_report_storage.__dict__.pop(
            "base_url", None
        )

        self.temporary_storage.cleanup()

    def get_response(self, url):
        """
        Perform a GET request and register its response for closure.

        The cleanup callback runs before restore_private_storage()
        removes the temporary directory.
        """

        response = self.client.get(url)

        self.addCleanup(response.close)

        return response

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

    def make_pdf(
        self,
        name="milestone-evidence.pdf",
        content=VALID_PDF,
    ):

        return SimpleUploadedFile(
            name=name,
            content=content,
            content_type="application/pdf",
        )

    def post_submission(
        self,
        *,
        milestone=None,
        document=None,
        notes="Completed the required milestone.",
    ):

        milestone = milestone or self.milestone

        data = {
            "submission_notes": notes,
        }

        if document is not None:
            data["document"] = document

        return self.client.post(
            reverse(
                "api_milestone_submission_create",
                kwargs={"record_id": milestone.pk},
            ),
            data,
        )

    def create_submission(
        self,
        *,
        milestone=None,
        student=None,
        attempt=1,
        status="pending",
        document=None,
        previous=None,
    ):

        milestone = milestone or self.milestone
        student = student or milestone.placement.student

        submission = MilestoneSubmission(
            milestone=milestone,
            submitted_by=student,
            previous_submission=previous,
            attempt_number=attempt,
            status=status,
            submission_notes="Test submission.",
        )

        if document is not None:
            submission.document = document
            submission.original_filename = document.name
            submission.file_size_bytes = document.size

        submission.save()

        return submission

    # ========================================================
    # 1. INITIAL SUBMISSION
    # ========================================================

    def test_student_can_submit_pdf(self):

        self.client.force_login(self.student)

        response = self.post_submission(
            document=self.make_pdf(),
        )

        self.assertEqual(response.status_code, 201)

        result = response.json()["result"]

        self.assertEqual(result["status"], "pending")
        self.assertEqual(result["attempt_number"], 1)

        submission = MilestoneSubmission.objects.get(
            pk=result["id"]
        )

        self.assertEqual(
            submission.submitted_by,
            self.student,
        )

        self.assertTrue(
            submission.document.name.startswith(
                "milestone_submissions/"
            )
        )

        self.assertEqual(
            submission.original_filename,
            "milestone-evidence.pdf",
        )

        self.assertTrue(
            submission.document.storage.exists(
                submission.document.name
            )
        )

    def test_student_can_submit_notes_without_document(self):

        self.client.force_login(self.student)

        response = self.post_submission(
            notes="Completed the OJT orientation and submitted the notes.",
        )

        self.assertEqual(response.status_code, 201)

        result = response.json()["result"]

        self.assertFalse(result["has_document"])

        self.assertEqual(
            result["attempt_number"],
            1,
        )

    def test_student_can_submit_document_without_notes(self):

        self.client.force_login(self.student)

        response = self.post_submission(
            document=self.make_pdf(),
            notes="",
        )

        self.assertEqual(response.status_code, 201)

    # ========================================================
    # 2. INPUT AND FILE VALIDATION
    # ========================================================

    def test_submission_without_document_or_notes_is_rejected(self):

        self.client.force_login(self.student)

        response = self.post_submission(
            document=None,
            notes="",
        )

        self.assertEqual(response.status_code, 400)

        self.assertEqual(
            MilestoneSubmission.objects.count(),
            0,
        )

    def test_unsupported_file_extension_is_rejected(self):

        self.client.force_login(self.student)

        unsafe_file = SimpleUploadedFile(
            "malicious.exe",
            b"not-an-allowed-document",
            content_type="application/octet-stream",
        )

        response = self.post_submission(
            document=unsafe_file,
        )

        self.assertEqual(response.status_code, 400)

        self.assertEqual(
            MilestoneSubmission.objects.count(),
            0,
        )

    def test_invalid_pdf_signature_is_rejected(self):

        self.client.force_login(self.student)

        invalid_pdf = self.make_pdf(
            content=b"This is not a valid PDF document."
        )

        response = self.post_submission(
            document=invalid_pdf,
        )

        self.assertEqual(response.status_code, 400)

        self.assertEqual(
            MilestoneSubmission.objects.count(),
            0,
        )

    @override_settings(
        MILESTONE_SUBMISSION_MAX_BYTES=10
    )
    def test_oversized_document_is_rejected(self):

        self.client.force_login(self.student)

        response = self.post_submission(
            document=self.make_pdf(),
        )

        self.assertEqual(response.status_code, 400)

        self.assertEqual(
            MilestoneSubmission.objects.count(),
            0,
        )

    # ========================================================
    # 3. STAKEHOLDER PERMISSIONS
    # ========================================================

    def test_other_student_cannot_submit_milestone(self):

        self.client.force_login(self.other_student)

        response = self.post_submission()

        self.assertEqual(response.status_code, 404)

        self.assertEqual(
            MilestoneSubmission.objects.count(),
            0,
        )

    def test_industry_mentor_cannot_submit_milestone(self):

        self.client.force_login(self.mentor)

        response = self.post_submission()

        self.assertEqual(response.status_code, 403)

    def test_faculty_adviser_cannot_submit_as_student(self):

        self.client.force_login(self.adviser)

        response = self.post_submission()

        self.assertEqual(response.status_code, 403)

    def test_system_admin_cannot_submit_milestone(self):

        self.client.force_login(self.admin)

        response = self.post_submission()

        self.assertEqual(response.status_code, 403)

    # ========================================================
    # 4. MILESTONE STATE VALIDATION
    # ========================================================

    def test_cancelled_milestone_rejects_submission(self):

        self.milestone.status = "cancelled"
        self.milestone.save(update_fields=["status"])

        self.client.force_login(self.student)

        response = self.post_submission(
            document=self.make_pdf(),
        )

        self.assertEqual(response.status_code, 409)

    def test_completed_milestone_rejects_submission(self):

        self.milestone.status = "completed"
        self.milestone.save(update_fields=["status"])

        self.client.force_login(self.student)

        response = self.post_submission(
            document=self.make_pdf(),
        )

        self.assertEqual(response.status_code, 409)

    # ========================================================
    # 5. DUPLICATE AND REVISION RULES
    # ========================================================

    def test_duplicate_pending_submission_is_rejected(self):

        self.create_submission(
            status="pending",
        )

        self.client.force_login(self.student)

        response = self.post_submission(
            document=self.make_pdf(),
        )

        self.assertEqual(response.status_code, 409)

        self.assertEqual(
            MilestoneSubmission.objects.count(),
            1,
        )

    def test_approved_submission_cannot_be_resubmitted(self):

        self.create_submission(
            status="approved",
        )

        self.client.force_login(self.student)

        response = self.post_submission(
            document=self.make_pdf(),
        )

        self.assertEqual(response.status_code, 409)

    def test_rejected_submission_cannot_be_resubmitted(self):

        self.create_submission(
            status="rejected",
        )

        self.client.force_login(self.student)

        response = self.post_submission(
            document=self.make_pdf(),
        )

        self.assertEqual(response.status_code, 409)

    def test_revision_requested_allows_next_attempt(self):

        previous = self.create_submission(
            status="revision_requested",
            attempt=1,
        )

        self.client.force_login(self.student)

        response = self.post_submission(
            document=self.make_pdf("corrected-evidence.pdf"),
        )

        self.assertEqual(response.status_code, 201)

        result = response.json()["result"]

        self.assertEqual(
            result["attempt_number"],
            2,
        )

        self.assertEqual(
            result["previous_submission_id"],
            previous.pk,
        )

    def test_revision_preserves_previous_submission_record(self):

        previous = self.create_submission(
            status="revision_requested",
            attempt=1,
        )

        self.client.force_login(self.student)

        self.post_submission(
            document=self.make_pdf("corrected-evidence.pdf"),
        )

        previous.refresh_from_db()

        self.assertEqual(
            previous.status,
            "revision_requested",
        )

        self.assertEqual(
            MilestoneSubmission.objects.count(),
            2,
        )

    def test_revision_preserves_previous_document(self):

        old_file = self.make_pdf("original-evidence.pdf")

        previous = self.create_submission(
            status="revision_requested",
            attempt=1,
            document=old_file,
        )

        old_storage_name = previous.document.name

        self.client.force_login(self.student)

        response = self.post_submission(
            document=self.make_pdf("corrected-evidence.pdf"),
        )

        self.assertEqual(response.status_code, 201)

        self.assertTrue(
            private_report_storage.exists(
                old_storage_name
            )
        )

    # ========================================================
    # 6. SUBMISSION HISTORY ACCESS
    # ========================================================

    def test_student_only_sees_own_submission_history(self):

        own = self.create_submission()

        other = self.create_submission(
            milestone=self.other_milestone,
            student=self.other_student,
        )

        self.client.force_login(self.student)

        response = self.get_response(
            reverse("api_milestone_submission_list")
        )

        self.assertEqual(response.status_code, 200)

        ids = {
            item["id"]
            for item in response.json()["results"]
        }

        self.assertIn(own.pk, ids)
        self.assertNotIn(other.pk, ids)

    def test_assigned_adviser_can_view_submission_history(self):

        submission = self.create_submission()

        self.client.force_login(self.adviser)

        response = self.get_response(
            reverse("api_milestone_submission_list")
        )

        self.assertEqual(response.status_code, 200)

        ids = {
            item["id"]
            for item in response.json()["results"]
        }

        self.assertIn(submission.pk, ids)

    def test_unassigned_adviser_cannot_view_submission(self):

        submission = self.create_submission()

        self.client.force_login(self.other_adviser)

        response = self.get_response(
            reverse(
                "api_milestone_submission_detail",
                kwargs={"record_id": submission.pk},
            )
        )

        self.assertEqual(response.status_code, 404)

    # ========================================================
    # 7. PROTECTED DOCUMENT ACCESS
    # ========================================================

    def test_student_can_download_own_document(self):

        submission = self.create_submission(
            document=self.make_pdf(),
        )

        self.client.force_login(self.student)

        response = self.get_response(
            reverse(
                "api_milestone_submission_download",
                kwargs={"record_id": submission.pk},
            )
        )

        self.assertEqual(response.status_code, 200)

        self.assertEqual(
            response["Content-Type"],
            "application/octet-stream",
        )

        self.assertEqual(
            response["Cache-Control"],
            "private, no-store",
        )

        self.assertEqual(
            response["X-Content-Type-Options"],
            "nosniff",
        )

        content = b"".join(response.streaming_content)

        self.assertEqual(content, VALID_PDF)

    def test_assigned_adviser_can_download_student_document(self):

        submission = self.create_submission(
            document=self.make_pdf(),
        )

        self.client.force_login(self.adviser)

        response = self.get_response(
            reverse(
                "api_milestone_submission_download",
                kwargs={"record_id": submission.pk},
            )
        )

        self.assertEqual(response.status_code, 200)

    def test_unassigned_adviser_cannot_download_document(self):

        submission = self.create_submission(
            document=self.make_pdf(),
        )

        self.client.force_login(self.other_adviser)

        response = self.get_response(
            reverse(
                "api_milestone_submission_download",
                kwargs={"record_id": submission.pk},
            )
        )

        self.assertEqual(response.status_code, 404)

    def test_industry_mentor_cannot_download_document(self):

        submission = self.create_submission(
            document=self.make_pdf(),
        )

        self.client.force_login(self.mentor)

        response = self.get_response(
            reverse(
                "api_milestone_submission_download",
                kwargs={"record_id": submission.pk},
            )
        )

        self.assertEqual(response.status_code, 403)

    def test_missing_private_document_returns_404(self):

        submission = self.create_submission(
            document=self.make_pdf(),
        )

        private_report_storage.delete(
            submission.document.name
        )

        self.client.force_login(self.student)

        response = self.get_response(
            reverse(
                "api_milestone_submission_download",
                kwargs={"record_id": submission.pk},
            )
        )

        self.assertEqual(response.status_code, 404)

    def test_submission_has_no_public_document_url(self):

        submission = self.create_submission(
            document=self.make_pdf(),
        )

        with self.assertRaises(ValueError):
            _ = submission.document.url