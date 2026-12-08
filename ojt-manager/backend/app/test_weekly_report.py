import json
import tempfile
from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.exceptions import ImproperlyConfigured, ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError
from django.test import TestCase, override_settings
from django.urls import reverse

from app.models import (
    InternshipPlacement,
    Organization,
    UserProfile,
    WeeklyReport,
)
from app.services.weekly_report_service import (
    DuplicateWeeklyReportError,
    InvalidReportingPeriodError,
    InvalidWeeklyReportDecisionError,
    UnauthorizedWeeklyReportAction,
    WeeklyReportAlreadyReviewedError,
    WeeklyReportNotFoundError,
    WeeklyReportPlacementNotFoundError,
    WeeklyReportRemarksRequiredError,
    review_weekly_report,
    submit_weekly_report,
)
from app.storage import PrivateReportStorage, private_report_storage
from app.validators import validate_weekly_report_pdf


User = get_user_model()


# Minimal PDF-shaped content for validation tests. This tests the application's
# current header/EOF checks; it is not intended to be a production PDF fixture.
VALID_PDF_BYTES = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF\n"


def make_pdf(
    name="weekly-report.pdf",
    content=VALID_PDF_BYTES,
    content_type="application/pdf",
):
    return SimpleUploadedFile(
        name=name,
        content=content,
        content_type=content_type,
    )


class WeeklyReportTestBase(TestCase):
    """Common user, placement, and private-storage fixtures."""

    def setUp(self):
        super().setUp()

        self._original_storage_location = private_report_storage._location
        self._original_storage_base_url = private_report_storage._base_url
        self._temporary_storage = tempfile.TemporaryDirectory(
            prefix="ojt-weekly-report-tests-"
        )
        private_report_storage._location = self._temporary_storage.name
        private_report_storage._base_url = None
        private_report_storage.__dict__.pop("base_location", None)
        private_report_storage.__dict__.pop("location", None)
        private_report_storage.__dict__.pop("base_url", None)

        self.student = self.create_user("weekly_student", "student")
        self.other_student = self.create_user("weekly_other_student", "student")
        self.adviser = self.create_user("weekly_adviser", "faculty_adviser")
        self.other_adviser = self.create_user(
            "weekly_other_adviser", "faculty_adviser"
        )
        self.mentor = self.create_user("weekly_mentor", "industry_mentor")

        self.organization = Organization.objects.create(
            name="Weekly Report Test Organization"
        )

        self.placement = self.create_placement(
            student=self.student,
            adviser=self.adviser,
            name_suffix="A",
        )
        self.other_placement = self.create_placement(
            student=self.other_student,
            adviser=self.other_adviser,
            name_suffix="B",
        )

        self.week_start = date(2026, 12, 1)
        self.week_end = date(2026, 12, 7)

    def tearDown(self):
        try:
            private_report_storage._location = self._original_storage_location
            private_report_storage._base_url = self._original_storage_base_url
            private_report_storage.__dict__.pop("base_location", None)
            private_report_storage.__dict__.pop("location", None)
            private_report_storage.__dict__.pop("base_url", None)
            self._temporary_storage.cleanup()
        finally:
            super().tearDown()

    def create_user(self, username, role):
        user = User.objects.create_user(
            username=username,
            password="WeeklyReport_TestPassword_2026!",
        )
        UserProfile.objects.create(user=user, role=role)
        return user

    def create_placement(self, *, student, adviser, name_suffix):
        return InternshipPlacement.objects.create(
            student=student,
            organization=self.organization,
            industry_mentor=self.mentor,
            faculty_adviser=adviser,
            required_hours=Decimal("500.00"),
            start_date=date(2026, 1, 1),
            end_date=date(2027, 1, 1),
            status="active",
        )

    def submit(self, *, pdf_file=None, placement=None, week_start=None, week_end=None):
        return submit_weekly_report(
            student=self.student,
            placement_id=(placement or self.placement).pk,
            week_start=week_start or self.week_start,
            week_end=week_end or self.week_end,
            pdf_file=pdf_file or make_pdf(),
        )

    def create_report(self, *, placement=None, status="pending", remarks=""):
        report = WeeklyReport(
            placement=placement or self.placement,
            week_start=self.week_start,
            week_end=self.week_end,
            file_size_bytes=len(VALID_PDF_BYTES),
            status=status,
            reviewer_remarks=remarks,
        )
        report.pdf_file = make_pdf()
        report.save()
        return report

    def stored_files(self, placement=None):
        placement = placement or self.placement
        directory = f"weekly_reports/{placement.pk}"
        _, files = private_report_storage.listdir(directory)
        return {f"{directory}/{file_name}" for file_name in files}


@override_settings(WEEKLY_REPORT_MAX_BYTES=10 * 1024 * 1024)
class WeeklyReportSubmissionTests(WeeklyReportTestBase):

    def test_student_can_submit_valid_pdf(self):
        report = self.submit()

        self.assertEqual(report.status, "pending")
        self.assertEqual(report.placement, self.placement)
        self.assertEqual(report.file_size_bytes, len(VALID_PDF_BYTES))
        self.assertTrue(report.pdf_file.name.startswith(
            f"weekly_reports/{self.placement.pk}/"
        ))
        self.assertTrue(private_report_storage.exists(report.pdf_file.name))

    def test_uploaded_report_has_no_public_url(self):
        report = self.submit()

        with self.assertRaises(ValueError):
            _ = report.pdf_file.url

    def test_non_student_cannot_submit(self):
        with self.assertRaises(UnauthorizedWeeklyReportAction):
            submit_weekly_report(
                student=self.adviser,
                placement_id=self.placement.pk,
                week_start=self.week_start,
                week_end=self.week_end,
                pdf_file=make_pdf(),
            )

    def test_unauthenticated_user_cannot_submit(self):
        from django.contrib.auth.models import AnonymousUser

        with self.assertRaises(UnauthorizedWeeklyReportAction):
            submit_weekly_report(
                student=AnonymousUser(),
                placement_id=self.placement.pk,
                week_start=self.week_start,
                week_end=self.week_end,
                pdf_file=make_pdf(),
            )

    def test_student_cannot_submit_for_another_students_placement(self):
        with self.assertRaises(WeeklyReportPlacementNotFoundError):
            self.submit(placement=self.other_placement)

    def test_reversed_reporting_period_is_rejected(self):
        with self.assertRaises(InvalidReportingPeriodError):
            self.submit(
                week_start=self.week_end,
                week_end=self.week_start,
            )

    def test_reporting_period_before_placement_is_rejected(self):
        with self.assertRaises(InvalidReportingPeriodError):
            self.submit(
                week_start=date(2025, 12, 1),
                week_end=date(2025, 12, 7),
            )

    def test_reporting_period_after_placement_is_rejected(self):
        with self.assertRaises(InvalidReportingPeriodError):
            self.submit(
                week_start=date(2027, 1, 2),
                week_end=date(2027, 1, 8),
            )

    def test_string_reporting_dates_are_rejected_cleanly(self):
        with self.assertRaises(InvalidReportingPeriodError):
            self.submit(week_start="2026-12-01")

    def test_duplicate_reporting_period_is_rejected(self):
        self.submit()

        with self.assertRaises(DuplicateWeeklyReportError):
            self.submit()

    def test_approved_report_cannot_be_resubmitted(self):
        self.create_report(status="approved")

        with self.assertRaises(DuplicateWeeklyReportError):
            self.submit()

    def test_rejected_report_cannot_be_resubmitted(self):
        self.create_report(status="rejected")

        with self.assertRaises(DuplicateWeeklyReportError):
            self.submit()

    def test_revision_requested_report_can_be_resubmitted(self):
        original = self.create_report(
            status="revision_requested",
            remarks="Please correct the accomplishment details.",
        )
        original_name = original.pdf_file.name
        original.reviewed_by = self.adviser
        original.reviewed_at = timezone_now()
        original.save(update_fields=["reviewed_by", "reviewed_at"])

        with self.captureOnCommitCallbacks(execute=True):
            replacement = self.submit(pdf_file=make_pdf("corrected-report.pdf"))

        replacement.refresh_from_db()
        self.assertEqual(replacement.status, "pending")
        self.assertIsNone(replacement.reviewed_by)
        self.assertIsNone(replacement.reviewed_at)
        self.assertEqual(replacement.reviewer_remarks, "")
        self.assertNotEqual(replacement.pdf_file.name, original_name)
        self.assertTrue(private_report_storage.exists(replacement.pdf_file.name))
        self.assertFalse(private_report_storage.exists(original_name))

    def test_failed_initial_database_save_removes_new_file(self):
        original_save = WeeklyReport.save
        captured = {}

        def save_then_fail(instance, *args, **kwargs):
            original_save(instance, *args, **kwargs)
            captured["name"] = instance.pdf_file.name
            raise IntegrityError("simulated database failure")

        with patch.object(WeeklyReport, "save", new=save_then_fail):
            with self.assertRaises(IntegrityError):
                self.submit()

        self.assertIn("name", captured)
        self.assertFalse(private_report_storage.exists(captured["name"]))
        self.assertFalse(
            WeeklyReport.objects.filter(placement=self.placement).exists()
        )

    def test_failed_resubmission_removes_new_file_and_preserves_old_file(self):
        original = self.create_report(status="revision_requested")
        original_name = original.pdf_file.name
        original.reviewed_by = self.adviser
        original.save(update_fields=["reviewed_by"])
        original_save = WeeklyReport.save
        captured = {}

        def save_then_fail(instance, *args, **kwargs):
            original_save(instance, *args, **kwargs)
            captured["name"] = instance.pdf_file.name
            raise IntegrityError("simulated resubmission failure")

        with patch.object(WeeklyReport, "save", new=save_then_fail):
            with self.assertRaises(IntegrityError):
                self.submit(pdf_file=make_pdf("replacement.pdf"))

        original.refresh_from_db()
        self.assertEqual(original.status, "revision_requested")
        self.assertEqual(original.pdf_file.name, original_name)
        self.assertTrue(private_report_storage.exists(original_name))
        self.assertIn("name", captured)
        self.assertNotEqual(captured["name"], original_name)
        self.assertFalse(private_report_storage.exists(captured["name"]))


class WeeklyReportReviewTests(WeeklyReportTestBase):

    def test_assigned_adviser_can_approve_report(self):
        report = self.create_report()

        reviewed = review_weekly_report(
            adviser=self.adviser,
            report_id=report.pk,
            decision="approved",
            remarks="Reviewed and accepted.",
        )

        self.assertEqual(reviewed.status, "approved")
        self.assertEqual(reviewed.reviewed_by, self.adviser)
        self.assertIsNotNone(reviewed.reviewed_at)
        self.assertEqual(reviewed.reviewer_remarks, "Reviewed and accepted.")

    def test_assigned_adviser_can_request_corrections(self):
        report = self.create_report()

        reviewed = review_weekly_report(
            adviser=self.adviser,
            report_id=report.pk,
            decision="revision_requested",
            remarks="Please include the missing weekly activities.",
        )

        self.assertEqual(reviewed.status, "revision_requested")
        self.assertEqual(reviewed.reviewed_by, self.adviser)
        self.assertIsNotNone(reviewed.reviewed_at)
        self.assertTrue(reviewed.reviewer_remarks)

    def test_assigned_adviser_can_reject_report_with_remarks(self):
        report = self.create_report()

        reviewed = review_weekly_report(
            adviser=self.adviser,
            report_id=report.pk,
            decision="rejected",
            remarks="The uploaded report is incomplete.",
        )

        self.assertEqual(reviewed.status, "rejected")
        self.assertEqual(reviewed.reviewed_by, self.adviser)
        self.assertIsNotNone(reviewed.reviewed_at)

    def test_revision_request_requires_remarks(self):
        report = self.create_report()

        with self.assertRaises(WeeklyReportRemarksRequiredError):
            review_weekly_report(
                adviser=self.adviser,
                report_id=report.pk,
                decision="revision_requested",
                remarks="   ",
            )

    def test_rejection_requires_remarks(self):
        report = self.create_report()

        with self.assertRaises(WeeklyReportRemarksRequiredError):
            review_weekly_report(
                adviser=self.adviser,
                report_id=report.pk,
                decision="rejected",
            )

    def test_invalid_decision_is_rejected(self):
        report = self.create_report()

        with self.assertRaises(InvalidWeeklyReportDecisionError):
            review_weekly_report(
                adviser=self.adviser,
                report_id=report.pk,
                decision="needs_changes",
            )

    def test_student_cannot_review_report(self):
        report = self.create_report()

        with self.assertRaises(UnauthorizedWeeklyReportAction):
            review_weekly_report(
                adviser=self.student,
                report_id=report.pk,
                decision="approved",
            )

    def test_unassigned_adviser_cannot_review_report(self):
        report = self.create_report()

        with self.assertRaises(WeeklyReportNotFoundError):
            review_weekly_report(
                adviser=self.other_adviser,
                report_id=report.pk,
                decision="approved",
            )

    def test_report_cannot_be_reviewed_twice(self):
        report = self.create_report()

        review_weekly_report(
            adviser=self.adviser,
            report_id=report.pk,
            decision="approved",
        )

        with self.assertRaises(WeeklyReportAlreadyReviewedError):
            review_weekly_report(
                adviser=self.adviser,
                report_id=report.pk,
                decision="rejected",
                remarks="Attempt to change decision.",
            )


class WeeklyReportPrivateStorageTests(WeeklyReportTestBase):

    def test_private_storage_rejects_directory_inside_public_media(self):
        from pathlib import Path

        with tempfile.TemporaryDirectory(
            prefix="ojt-public-media-test-"
        ) as temporary_directory:
            public_media = Path(temporary_directory) / "media"
            private_inside_public = public_media / "private_reports"

            with override_settings(
                MEDIA_ROOT=public_media,
                PRIVATE_MEDIA_ROOT=private_inside_public,
            ):
                with self.assertRaises(ImproperlyConfigured):
                    PrivateReportStorage()

    def test_private_storage_accepts_separate_directory(self):
        from pathlib import Path

        with tempfile.TemporaryDirectory(
            prefix="ojt-storage-root-test-"
        ) as temporary_directory:
            root = Path(temporary_directory)
            public_media = root / "media"
            private_media = root / "private_media"

            with override_settings(
                MEDIA_ROOT=public_media,
                PRIVATE_MEDIA_ROOT=private_media,
            ):
                storage = PrivateReportStorage()

            self.assertEqual(Path(storage.location), private_media.resolve())
            self.assertNotEqual(Path(storage.location), public_media.resolve())



class WeeklyReportFileValidationTests(WeeklyReportTestBase):

    def test_pdf_extension_is_required(self):
        upload = make_pdf(name="weekly-report.txt")
        with self.assertRaises(ValidationError):
            validate_weekly_report_pdf(upload)

    def test_pdf_mime_type_is_checked_when_supplied(self):
        upload = make_pdf(content_type="text/plain")
        with self.assertRaises(ValidationError):
            validate_weekly_report_pdf(upload)

    def test_pdf_header_is_required(self):
        upload = make_pdf(
            content=b"NOT-A-PDF\n" + b"x" * 20 + b"\n%%EOF",
        )
        with self.assertRaises(ValidationError):
            validate_weekly_report_pdf(upload)

    def test_pdf_eof_marker_is_required(self):
        upload = make_pdf(
            content=b"%PDF-1.4\n" + b"x" * 20 + b"\nNO-END-MARKER",
        )
        with self.assertRaises(ValidationError):
            validate_weekly_report_pdf(upload)

    def test_empty_pdf_is_rejected(self):
        upload = make_pdf(content=b"")
        with self.assertRaises(ValidationError):
            validate_weekly_report_pdf(upload)

    def test_file_over_configured_size_is_rejected(self):
        upload = make_pdf(
            content=VALID_PDF_BYTES + (b"x" * 32),
        )
        with override_settings(
            WEEKLY_REPORT_MAX_BYTES=len(VALID_PDF_BYTES)
        ):
            with self.assertRaises(ValidationError):
                validate_weekly_report_pdf(upload)

    def test_correct_pdf_without_optional_mime_metadata_is_accepted(self):
        upload = make_pdf(content_type=None)
        validate_weekly_report_pdf(upload)



class WeeklyReportAPITests(WeeklyReportTestBase):

    def post_json(self, url_name, args=None, data=None):
        return self.client.post(
            reverse(url_name, args=args or []),
            data=json.dumps(data or {}),
            content_type="application/json",
        )

    def test_student_can_submit_weekly_report_through_api(self):
        self.client.force_login(self.student)

        response = self.client.post(
            reverse("api_weekly_report_list"),
            {
                "placement_id": self.placement.pk,
                "week_start": self.week_start.isoformat(),
                "week_end": self.week_end.isoformat(),
                "pdf_file": make_pdf(),
            },
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["result"]["status"], "pending")
        self.assertEqual(WeeklyReport.objects.count(), 1)

    def test_student_list_only_contains_own_reports(self):
        self.create_report(placement=self.placement)
        self.create_report(placement=self.other_placement)
        self.client.force_login(self.student)

        response = self.client.get(reverse("api_weekly_report_list"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["count"], 1)
        self.assertEqual(
            response.json()["results"][0]["placement_id"],
            self.placement.pk,
        )

    def test_assigned_adviser_list_only_contains_advised_reports(self):
        self.create_report(placement=self.placement)
        self.create_report(placement=self.other_placement)
        self.client.force_login(self.adviser)

        response = self.client.get(reverse("api_weekly_report_list"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["count"], 1)
        self.assertEqual(
            response.json()["results"][0]["placement_id"],
            self.placement.pk,
        )

    def test_student_cannot_view_another_students_report_detail(self):
        other_report = self.create_report(placement=self.other_placement)
        self.client.force_login(self.student)

        response = self.client.get(
            reverse("api_weekly_report_detail", args=[other_report.pk])
        )

        self.assertEqual(response.status_code, 404)

    def test_adviser_can_review_report_through_api(self):
        report = self.create_report()
        self.client.force_login(self.adviser)

        response = self.post_json(
            "api_weekly_report_review",
            args=[report.pk],
            data={"decision": "approved", "remarks": "Looks good."},
        )

        report.refresh_from_db()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(report.status, "approved")
        self.assertEqual(report.reviewed_by, self.adviser)

    def test_student_cannot_use_adviser_review_endpoint(self):
        report = self.create_report()
        self.client.force_login(self.student)

        response = self.post_json(
            "api_weekly_report_review",
            args=[report.pk],
            data={"decision": "approved"},
        )

        self.assertEqual(response.status_code, 403)

    def test_unassigned_adviser_cannot_review_report_through_api(self):
        report = self.create_report()
        self.client.force_login(self.other_adviser)

        response = self.post_json(
            "api_weekly_report_review",
            args=[report.pk],
            data={"decision": "approved"},
        )

        self.assertEqual(response.status_code, 404)

    def test_student_can_download_own_report_with_private_headers(self):
        report = self.create_report()
        self.client.force_login(self.student)

        response = self.client.get(
            reverse("api_weekly_report_download", args=[report.pk])
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertEqual(response["Cache-Control"], "private, no-store")
        self.assertEqual(response["X-Content-Type-Options"], "nosniff")
        self.assertIn("attachment", response["Content-Disposition"])
        self.assertEqual(b"".join(response.streaming_content), VALID_PDF_BYTES)

    def test_assigned_adviser_can_download_report(self):
        report = self.create_report()
        self.client.force_login(self.adviser)

        response = self.client.get(
            reverse("api_weekly_report_download", args=[report.pk])
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(b"".join(response.streaming_content), VALID_PDF_BYTES)

    def test_unassigned_adviser_cannot_download_report(self):
        report = self.create_report()
        self.client.force_login(self.other_adviser)

        response = self.client.get(
            reverse("api_weekly_report_download", args=[report.pk])
        )

        self.assertEqual(response.status_code, 404)

    def test_industry_mentor_cannot_download_weekly_report(self):
        report = self.create_report()
        self.client.force_login(self.mentor)

        response = self.client.get(
            reverse("api_weekly_report_download", args=[report.pk])
        )

        self.assertEqual(response.status_code, 403)

    def test_missing_private_file_returns_404(self):
        report = self.create_report()
        stored_name = report.pdf_file.name
        private_report_storage.delete(stored_name)
        self.client.force_login(self.student)

        response = self.client.get(
            reverse("api_weekly_report_download", args=[report.pk])
        )

        self.assertEqual(response.status_code, 404)


def timezone_now():
    from django.utils import timezone

    return timezone.now()
