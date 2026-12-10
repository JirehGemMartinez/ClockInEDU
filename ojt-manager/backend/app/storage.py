import uuid

from django.conf import settings
from django.core.files.storage import FileSystemStorage
from django.utils.deconstruct import deconstructible
from pathlib import Path
from django.core.exceptions import ImproperlyConfigured


@deconstructible
class PrivateReportStorage(FileSystemStorage):
    """
    Storage location for private OJT documents.

    Files are stored outside MEDIA_ROOT and have no public URL.
    """

    def __init__(self):
        private_location = Path(settings.PRIVATE_MEDIA_ROOT).resolve()
        public_location = Path(settings.MEDIA_ROOT).resolve()

        if (
            private_location == public_location
            or public_location in private_location.parents
        ):
            raise ImproperlyConfigured(
                "PRIVATE_MEDIA_ROOT must be outside MEDIA_ROOT."
            )

        super().__init__(
            location=private_location,
            base_url=None,
            file_permissions_mode=0o600,
            directory_permissions_mode=0o700,
        )

    def url(self, name):
        raise ValueError(
            "Private weekly reports do not have public URLs."
        )


private_report_storage = PrivateReportStorage()


def weekly_report_upload_to(instance, filename):
    """
    Generate a server-controlled filename.

    The original uploaded filename is never used as the storage path.
    """

    random_filename = f"{uuid.uuid4().hex}.pdf"

    return (
        f"weekly_reports/"
        f"{instance.placement_id}/"
        f"{random_filename}"
    )


def milestone_submission_upload_to(instance, filename):
    """
    Generate a server-controlled private storage path.

    Directory:
        milestone_submissions/<placement_id>/<milestone_id>/

    Filename:
        Random UUID plus the validated file extension.

    Original filenames are never used as physical storage paths.
    """

    extension = Path(filename).suffix.lower()

    random_filename = f"{uuid.uuid4().hex}{extension}"

    return (
        "milestone_submissions/"
        f"{instance.milestone.placement_id}/"
        f"{instance.milestone_id}/"
        f"{random_filename}"
    )
