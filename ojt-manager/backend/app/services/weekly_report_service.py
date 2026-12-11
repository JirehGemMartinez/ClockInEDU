"""
===============================================================
OJT MANAGER — WEEKLY REPORT SERVICE
===============================================================

MINI README
-----------
File:
    app/services/weekly_report_service.py

Purpose:
    Handles the business logic for Student weekly PDF submissions
    and Faculty Adviser report reviews.

Architecture:
    Django Views
        |
        v
    Weekly Report Service
        |
        v
    Django Models / ORM
        |
        v
    MariaDB / MySQL

    Uploaded documents are handled through the model's configured
    private storage backend.

RESPONSIBILITIES
----------------
1. Authenticate and validate the Student submitting a report.
2. Verify that the internship placement belongs to the Student.
3. Validate reporting dates and placement boundaries.
4. Validate the uploaded PDF.
5. Prevent duplicate weekly submissions.
6. Allow resubmission after a correction request.
7. Clean up files when database operations fail.
8. Preserve old documents until a replacement commits successfully.
9. Authenticate and authorize Faculty Adviser review actions.
10. Record approval, rejection, feedback, reviewer and timestamp.

TABLE OF CONTENTS
-----------------
SECTION 1  — Imports and Configuration
SECTION 2  — File Cleanup Helpers
SECTION 3  — Service Exception Classes
SECTION 4  — User Role Validation
SECTION 5  — Reporting Period Validation
SECTION 6  — Weekly Report Submission
SECTION 7  — Faculty Adviser Review
SECTION 8  — Review Decision Constants

CLASSES
-------
WeeklyReportServiceError
UnauthorizedWeeklyReportAction
WeeklyReportPlacementNotFoundError
InvalidReportingPeriodError
DuplicateWeeklyReportError
WeeklyReportNotFoundError
WeeklyReportAlreadyReviewedError
InvalidWeeklyReportDecisionError
WeeklyReportRemarksRequiredError

FUNCTIONS
---------
cleanup_failed_weekly_report_upload()
delete_old_weekly_report_file()
_require_student()
_require_faculty_adviser()
_validate_reporting_period()
submit_weekly_report()
review_weekly_report()

BUSINESS RULES
--------------
STUDENT:
    - Only authenticated Students may submit reports.
    - Students can only submit reports for their own placement.
    - Only one report may exist per placement and week_start.
    - Only revision_requested reports may be resubmitted.

FACULTY ADVISER:
    - Only authenticated Faculty Advisers may review reports.
    - Advisers may only review reports belonging to their assigned
      internship placements.
    - Only pending reports may be reviewed.
    - Rejection and correction requests require feedback.

REPORT STATUS FLOW
------------------
    pending
       |
       +----> approved
       |
       +----> rejected
       |
       +----> revision_requested
                    |
                    v
              Student resubmits
                    |
                    v
                 pending

FILE SAFETY
-----------
    - New uploads are tracked after storage writes them.
    - Failed database operations trigger cleanup of new files.
    - Existing files are protected during failed resubmissions.
    - Old documents are deleted only after successful database commit.

IMPORTANT NOTES
---------------
1. PDF validation is delegated to app/validators.py.
2. Private storage is configured in app/storage.py and app/models.py.
3. This module does not generate public document URLs.
4. Views are responsible for converting service exceptions into
   appropriate HTTP responses.
5. The service does not perform malware scanning or full PDF parsing.

===============================================================
"""


# ===============================================================
# SECTION 1 — IMPORTS AND CONFIGURATION
# ===============================================================

# STANDARD LIBRARY
import logging
from datetime import date, datetime

# DJANGO
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

# APPLICATION MODELS
from ..models import InternshipPlacement, WeeklyReport

# APPLICATION ROLES
from ..roles import (
    ROLE_STUDENT,
    ROLE_FACULTY_ADVISER,
    get_user_role,
)

# FILE VALIDATION
from ..validators import validate_weekly_report_pdf


# Logger used to record file cleanup failures.
logger = logging.getLogger(__name__)


# ===============================================================
# SECTION 2 — FILE CLEANUP HELPERS
# ===============================================================
#
# These functions manage uploaded documents when database
# transactions succeed or fail.
#
# WHY THIS SECTION EXISTS:
#
# Django database transactions do not automatically roll back
# files already written to the filesystem.
#
# Therefore, uploaded documents must be cleaned up separately.
# ===============================================================


def cleanup_failed_weekly_report_upload(
    storage,
    file_name,
    previous_file_name=None,
):
    """
    FUNCTION: cleanup_failed_weekly_report_upload()

    PURPOSE:
        Deletes a newly uploaded report file when its associated
        database operation fails.

    PARAMETERS:
        storage:
            Storage backend responsible for the uploaded document.

        file_name:
            Name of the newly uploaded document.

        previous_file_name:
            Existing document's filename, if this is a resubmission.

    IMPORTANT:
        The previous document must never be deleted when a new
        submission or replacement fails.

    EXAMPLE:
        A Student uploads a replacement PDF.
        The database transaction fails.
        This function removes the new PDF while preserving the
        previously submitted document.
    """

    # Ignore missing storage or filename information.
    if storage is None or not file_name:
        return

    # Never delete the previous document.
    if file_name == previous_file_name:
        return

    # Restrict cleanup to the expected weekly report directory.
    if not file_name.startswith("weekly_reports/"):
        return

    try:
        storage.delete(file_name)

    except Exception:
        # Cleanup failure must not hide the original database error.
        logger.exception(
            "Failed to clean up weekly report file: %s",
            file_name,
        )


def delete_old_weekly_report_file(storage, file_name):
    """
    FUNCTION: delete_old_weekly_report_file()

    PURPOSE:
        Deletes the previous PDF after a replacement has been
        successfully committed to the database.

    WHY IT IS SEPARATE:
        The old document must remain available until the new
        database record is safely saved.

    FAILURE HANDLING:
        If deleting the old file fails, the successful submission
        remains successful. The cleanup failure is logged instead.
    """

    if storage is None or not file_name:
        return

    try:
        storage.delete(file_name)

    except Exception:
        logger.exception(
            "Failed to delete old weekly report file: %s",
            file_name,
        )


# ===============================================================
# SECTION 3 — SERVICE EXCEPTION CLASSES
# ===============================================================
#
# These exceptions represent expected business-rule failures.
#
# Django views can catch them and return appropriate HTTP
# responses without placing business logic inside the views.
# ===============================================================


class WeeklyReportServiceError(Exception):
    """
    CLASS: WeeklyReportServiceError

    PURPOSE:
        Base exception for errors raised by the Weekly Report
        service.

    All custom Weekly Report service exceptions inherit from this.
    """


class UnauthorizedWeeklyReportAction(WeeklyReportServiceError):
    """
    CLASS: UnauthorizedWeeklyReportAction

    PURPOSE:
        Raised when a user attempts an action not permitted
        for their assigned role.
    """


class WeeklyReportPlacementNotFoundError(WeeklyReportServiceError):
    """
    CLASS: WeeklyReportPlacementNotFoundError

    PURPOSE:
        Raised when the requested internship placement does not
        belong to the submitting Student.
    """


class InvalidReportingPeriodError(WeeklyReportServiceError):
    """
    CLASS: InvalidReportingPeriodError

    PURPOSE:
        Raised when the reporting period contains invalid dates
        or falls outside the internship placement period.
    """


class DuplicateWeeklyReportError(WeeklyReportServiceError):
    """
    CLASS: DuplicateWeeklyReportError

    PURPOSE:
        Raised when a report already exists for the same
        placement and reporting week.
    """


class WeeklyReportNotFoundError(WeeklyReportServiceError):
    """
    CLASS: WeeklyReportNotFoundError

    PURPOSE:
        Raised when a report does not exist or is outside the
        assigned Faculty Adviser's access.
    """


class WeeklyReportAlreadyReviewedError(WeeklyReportServiceError):
    """
    CLASS: WeeklyReportAlreadyReviewedError

    PURPOSE:
        Raised when an Adviser attempts to review a report that
        is no longer awaiting review.
    """


class InvalidWeeklyReportDecisionError(WeeklyReportServiceError):
    """
    CLASS: InvalidWeeklyReportDecisionError

    PURPOSE:
        Raised when the supplied review decision is not supported.
    """


class WeeklyReportRemarksRequiredError(WeeklyReportServiceError):
    """
    CLASS: WeeklyReportRemarksRequiredError

    PURPOSE:
        Raised when required feedback is missing for a rejection
        or correction request.
    """


# ===============================================================
# SECTION 4 — USER ROLE VALIDATION
# ===============================================================
#
# These helper functions ensure that the correct user role
# performs each operation.
# ===============================================================


def _require_student(student):
    """
    FUNCTION: _require_student()

    PURPOSE:
        Ensures that the submitting account is authenticated
        and assigned the Student role.

    USED BY:
        submit_weekly_report()

    RESTRICTION:
        Industry Mentors and Faculty Advisers cannot submit
        weekly reports through the Student submission service.
    """

    if not student or not student.is_authenticated:
        raise UnauthorizedWeeklyReportAction(
            "Authentication is required."
        )

    if get_user_role(student) != ROLE_STUDENT:
        raise UnauthorizedWeeklyReportAction(
            "Only Students may submit weekly reports."
        )


def _require_faculty_adviser(adviser):
    """
    FUNCTION: _require_faculty_adviser()

    PURPOSE:
        Ensures that the reviewing account is authenticated
        and assigned the Faculty Adviser role.

    USED BY:
        review_weekly_report()

    RESTRICTION:
        Industry Mentors and Students cannot review weekly reports.
    """

    if not adviser or not adviser.is_authenticated:
        raise UnauthorizedWeeklyReportAction(
            "Authentication is required."
        )

    if get_user_role(adviser) != ROLE_FACULTY_ADVISER:
        raise UnauthorizedWeeklyReportAction(
            "Only a Faculty Adviser may review weekly reports."
        )


# ===============================================================
# SECTION 5 — REPORTING PERIOD VALIDATION
# ===============================================================
#
# Reporting periods must contain actual Python date objects.
# This prevents comparison errors when a caller supplies strings
# or datetime objects instead of dates.
# ===============================================================


def _validate_reporting_period(week_start, week_end):
    """
    FUNCTION: _validate_reporting_period()

    PURPOSE:
        Validates the data types and chronological order of the
        submitted reporting dates.

    ACCEPTED:
        datetime.date objects.

    REJECTED:
        - String dates
        - datetime.datetime objects
        - Missing or invalid date values

    RULE:
        The reporting period end date cannot be before its
        start date.

    WHY DATETIME IS REJECTED:
        datetime is a subclass of date in Python. An explicit
        check is necessary because this application uses date
        fields rather than datetime fields for reporting periods.
    """

    valid_start = (
        isinstance(week_start, date)
        and not isinstance(week_start, datetime)
    )

    valid_end = (
        isinstance(week_end, date)
        and not isinstance(week_end, datetime)
    )

    if not valid_start or not valid_end:
        raise InvalidReportingPeriodError(
            "The reporting period must contain valid date values."
        )

    if week_start > week_end:
        raise InvalidReportingPeriodError(
            "The reporting period end date cannot be before its start date."
        )


# ===============================================================
# SECTION 6 — WEEKLY REPORT SUBMISSION
# ===============================================================
#
# Main Student submission workflow.
#
# Handles:
#     - Student authorization
#     - PDF validation
#     - Reporting period validation
#     - Placement ownership
#     - Duplicate prevention
#     - First-time submission
#     - Correction resubmission
#     - Database transactions
#     - Uploaded file cleanup
# ===============================================================


def submit_weekly_report(
    *,
    student,
    placement_id,
    week_start,
    week_end,
    pdf_file,
):
    """
    FUNCTION: submit_weekly_report()

    PURPOSE:
        Creates a new Weekly Report or replaces an existing
        report that has been marked revision_requested.

    PARAMETERS:
        student:
            Authenticated Student account.

        placement_id:
            Internship Placement associated with the report.

        week_start:
            Beginning of the reporting period.

        week_end:
            Ending of the reporting period.

        pdf_file:
            Uploaded PDF document.

    RETURNS:
        WeeklyReport model instance.

    BUSINESS RULES:
        1. Only authenticated Students may submit.
        2. The placement must belong to the Student.
        3. Reporting dates must be valid.
        4. The reporting period must overlap the placement.
        5. The uploaded document must pass PDF validation.
        6. Only one report may exist per placement and week_start.
        7. Only revision_requested reports may be resubmitted.
        8. Resubmission resets the report to pending.
        9. Approved and rejected reports cannot be overwritten.

    FILE SAFETY:
        - Newly uploaded documents are tracked.
        - Failed database operations trigger cleanup.
        - Previous documents are preserved if replacement fails.
        - Old documents are deleted only after successful commit.
    """

    # -----------------------------------------------------------
    # 6.1 — VERIFY THE SUBMITTING USER
    # -----------------------------------------------------------

    _require_student(student)

    # -----------------------------------------------------------
    # 6.2 — VALIDATE THE REPORTING PERIOD
    # -----------------------------------------------------------

    _validate_reporting_period(
        week_start=week_start,
        week_end=week_end,
    )

    # -----------------------------------------------------------
    # 6.3 — VALIDATE THE UPLOADED PDF
    # -----------------------------------------------------------

    if not pdf_file:
        raise ValidationError(
            "A PDF report is required."
        )

    validate_weekly_report_pdf(pdf_file)

    file_size = pdf_file.size

    # -----------------------------------------------------------
    # 6.4 — INITIALIZE FILE TRACKING
    # -----------------------------------------------------------

    upload_storage = None
    new_file_name = None

    previous_file_name = None
    previous_file_storage = None

    is_resubmission = False

    try:

        # =======================================================
        # 6.5 — BEGIN DATABASE TRANSACTION
        # =======================================================

        with transaction.atomic():

            # ---------------------------------------------------
            # VERIFY PLACEMENT OWNERSHIP
            # ---------------------------------------------------
            #
            # select_for_update() locks the placement row during
            # this transaction to reduce conflicting operations.
            # ---------------------------------------------------

            placement = (
                InternshipPlacement.objects
                .select_for_update()
                .filter(
                    pk=placement_id,
                    student=student,
                )
                .first()
            )

            if placement is None:
                raise WeeklyReportPlacementNotFoundError(
                    "The requested internship placement was not found."
                )

            # ---------------------------------------------------
            # VERIFY REPORTING PERIOD AGAINST PLACEMENT
            # ---------------------------------------------------

            if week_end < placement.start_date:
                raise InvalidReportingPeriodError(
                    "The reporting period is before the internship placement."
                )

            if (
                placement.end_date
                and week_start > placement.end_date
            ):
                raise InvalidReportingPeriodError(
                    "The reporting period is after the internship placement."
                )

            # ---------------------------------------------------
            # CHECK FOR AN EXISTING REPORT
            # ---------------------------------------------------

            existing_report = (
                WeeklyReport.objects
                .select_for_update()
                .filter(
                    placement=placement,
                    week_start=week_start,
                )
                .first()
            )

            # ===================================================
            # 6.6 — RESUBMISSION AFTER CORRECTION REQUEST
            # ===================================================

            if existing_report:

                # Only correction-requested reports can be replaced.
                if existing_report.status != "revision_requested":
                    raise DuplicateWeeklyReportError(
                        "A report already exists for this reporting week. "
                        "Only reports marked for revision may be resubmitted."
                    )

                is_resubmission = True

                # Save the existing document information.
                if existing_report.pdf_file:

                    previous_file_name = (
                        existing_report.pdf_file.name
                    )

                    previous_file_storage = (
                        existing_report.pdf_file.storage
                    )

                # Assign the replacement PDF.
                existing_report.pdf_file = pdf_file

                # Record the storage backend for failure cleanup.
                upload_storage = existing_report.pdf_file.storage

                # Update report information.
                existing_report.file_size_bytes = file_size
                existing_report.week_end = week_end

                # ------------------------------------------------
                # RESET REVIEW INFORMATION
                # ------------------------------------------------

                existing_report.status = "pending"
                existing_report.reviewed_by = None
                existing_report.reviewed_at = None
                existing_report.reviewer_remarks = ""

                existing_report.uploaded_at = timezone.now()

                # ------------------------------------------------
                # SAVE THE REPLACEMENT
                # ------------------------------------------------

                try:

                    existing_report.save(
                        update_fields=[
                            "pdf_file",
                            "file_size_bytes",
                            "week_end",
                            "status",
                            "reviewed_by",
                            "reviewed_at",
                            "reviewer_remarks",
                            "uploaded_at",
                        ]
                    )

                finally:

                    # Capture the newly generated filename.
                    # This remains available for cleanup if the
                    # database save fails after storage succeeds.

                    new_file_name = existing_report.pdf_file.name

                # ------------------------------------------------
                # DELETE OLD DOCUMENT AFTER SUCCESSFUL COMMIT
                # ------------------------------------------------

                if (
                    previous_file_name
                    and previous_file_name != new_file_name
                ):

                    transaction.on_commit(
                        lambda storage=previous_file_storage,
                        name=previous_file_name:
                            delete_old_weekly_report_file(
                                storage,
                                name,
                            )
                    )

                return existing_report

            # ===================================================
            # 6.7 — FIRST-TIME REPORT SUBMISSION
            # ===================================================

            report = WeeklyReport(
                placement=placement,
                week_start=week_start,
                week_end=week_end,
                file_size_bytes=file_size,
                status="pending",
            )

            # Attach the uploaded document.
            report.pdf_file = pdf_file

            # Capture the storage backend.
            upload_storage = report.pdf_file.storage

            # Save both the file and database record.
            try:

                report.save()

            finally:

                # Capture the generated storage filename.
                # This supports cleanup if the database save fails.

                new_file_name = report.pdf_file.name

            return report

    # ===========================================================
    # 6.8 — HANDLE DATABASE INTEGRITY ERRORS
    # ===========================================================

    except IntegrityError as exc:

        # Remove the new file after a failed database operation.
        #
        # The previous file is protected during resubmission.

        cleanup_failed_weekly_report_upload(
            storage=upload_storage,
            file_name=new_file_name,
            previous_file_name=previous_file_name,
        )

        # Check whether a duplicate report actually exists.
        #
        # An IntegrityError does not always mean a duplicate.
        # Other database constraints may also cause this error.

        duplicate_exists = False

        if not is_resubmission:

            try:

                duplicate_exists = WeeklyReport.objects.filter(
                    placement_id=placement_id,
                    week_start=week_start,
                ).exists()

            except Exception:

                logger.exception(
                    "Unable to check for duplicate weekly report."
                )

        if duplicate_exists:
            raise DuplicateWeeklyReportError(
                "A report already exists for this reporting week."
            ) from exc

        # Preserve unrelated database errors.
        raise

    # ===========================================================
    # 6.9 — HANDLE OTHER FAILED OPERATIONS
    # ===========================================================

    except Exception:

        # If the new document was written to storage but another
        # operation failed, remove the newly uploaded document.

        cleanup_failed_weekly_report_upload(
            storage=upload_storage,
            file_name=new_file_name,
            previous_file_name=previous_file_name,
        )

        # Re-raise the original exception.
        raise


# ===============================================================
# SECTION 7 — FACULTY ADVISER REVIEW
# ===============================================================
#
# Handles the academic review of submitted weekly reports.
#
# The Faculty Adviser is responsible for:
#     - Reviewing assigned Students' reports
#     - Approving reports
#     - Rejecting reports
#     - Requesting corrections
#     - Providing feedback
# ===============================================================


# ---------------------------------------------------------------
# 7.1 — VALID REVIEW DECISIONS
# ---------------------------------------------------------------

VALID_REVIEW_DECISIONS = {
    "approved",
    "revision_requested",
    "rejected",
}


def review_weekly_report(
    *,
    adviser,
    report_id,
    decision,
    remarks="",
):
    """
    FUNCTION: review_weekly_report()

    PURPOSE:
        Processes the Faculty Adviser's decision for a submitted
        weekly accomplishment report.

    PARAMETERS:
        adviser:
            Authenticated Faculty Adviser account.

        report_id:
            ID of the WeeklyReport being reviewed.

        decision:
            One of the supported review decisions:
                - approved
                - revision_requested
                - rejected

        remarks:
            Review feedback or explanation.

    RETURNS:
        Updated WeeklyReport model instance.

    BUSINESS RULES:
        1. Only Faculty Advisers may review reports.
        2. The report must belong to an assigned placement.
        3. Only pending reports may be reviewed.
        4. Approval may contain optional feedback.
        5. Correction requests require feedback.
        6. Rejection requires feedback.
        7. Reviewer identity and review timestamp are recorded.
    """

    # -----------------------------------------------------------
    # 7.2 — VERIFY THE REVIEWER
    # -----------------------------------------------------------

    _require_faculty_adviser(adviser)

    # -----------------------------------------------------------
    # 7.3 — VALIDATE THE REVIEW DECISION
    # -----------------------------------------------------------

    if not isinstance(decision, str):
        raise InvalidWeeklyReportDecisionError(
            "Invalid weekly report decision."
        )

    decision = decision.strip().lower()

    if decision not in VALID_REVIEW_DECISIONS:
        raise InvalidWeeklyReportDecisionError(
            "Decision must be approved, revision_requested, or rejected."
        )

    # -----------------------------------------------------------
    # 7.4 — VALIDATE REVIEW REMARKS
    # -----------------------------------------------------------

    if remarks is None:
        remarks = ""

    if not isinstance(remarks, str):
        raise InvalidWeeklyReportDecisionError(
            "Review remarks must be text."
        )

    remarks = remarks.strip()

    if decision in {"revision_requested", "rejected"} and not remarks:
        raise WeeklyReportRemarksRequiredError(
            "Feedback is required when requesting revisions or rejecting a report."
        )

    # ===========================================================
    # 7.5 — BEGIN REVIEW TRANSACTION
    # ===========================================================

    with transaction.atomic():

        # -------------------------------------------------------
        # FIND REPORT AND VERIFY ADVISER ASSIGNMENT
        # -------------------------------------------------------

        report = (
            WeeklyReport.objects
            .select_for_update()
            .select_related("placement")
            .filter(
                pk=report_id,
                placement__faculty_adviser=adviser,
            )
            .first()
        )

        if report is None:
            raise WeeklyReportNotFoundError(
                "Weekly report not found."
            )

        # -------------------------------------------------------
        # VERIFY THAT THE REPORT IS PENDING
        # -------------------------------------------------------

        if report.status != "pending":
            raise WeeklyReportAlreadyReviewedError(
                "This weekly report is not awaiting review."
            )

        # -------------------------------------------------------
        # APPLY THE REVIEW DECISION
        # -------------------------------------------------------

        report.status = decision
        report.reviewed_by = adviser
        report.reviewed_at = timezone.now()
        report.reviewer_remarks = remarks

        # Save review information.
        report.save(
            update_fields=[
                "status",
                "reviewed_by",
                "reviewed_at",
                "reviewer_remarks",
            ]
        )

        return report


# ===============================================================
# END OF WEEKLY REPORT SERVICE
# ===============================================================
#
# PUBLIC SERVICE FUNCTIONS:
#
#     submit_weekly_report()
#         Used by Student submission views.
#
#     review_weekly_report()
#         Used by Faculty Adviser review views.
#
# INTERNAL HELPERS:
#
#     cleanup_failed_weekly_report_upload()
#     delete_old_weekly_report_file()
#     _require_student()
#     _require_faculty_adviser()
#     _validate_reporting_period()
#
# All service exceptions inherit from WeeklyReportServiceError.
#
# ===============================================================