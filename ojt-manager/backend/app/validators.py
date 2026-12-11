from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError


def validate_weekly_report_pdf(uploaded_file):
    """
    Validate a weekly report's extension, size, MIME type,
    PDF header, and PDF end marker.
    """

    if not uploaded_file:
        raise ValidationError("A PDF report is required.")

    # 1. Extension validation
    filename = str(getattr(uploaded_file, "name", ""))

    if Path(filename).suffix.lower() != ".pdf":
        raise ValidationError("Only PDF files are accepted.")

    # 2. File size validation
    file_size = getattr(uploaded_file, "size", 0)
    maximum_size = settings.WEEKLY_REPORT_MAX_BYTES

    if file_size <= 0:
        raise ValidationError("The uploaded file is empty.")

    if file_size > maximum_size:
        raise ValidationError(
            f"The PDF exceeds the maximum allowed size of "
            f"{maximum_size // (1024 * 1024)} MB."
        )

    # 3. MIME type validation when supplied by the upload handler
    content_type = getattr(uploaded_file, "content_type", None)

    if content_type:
        content_type = content_type.split(";")[0].strip().lower()

        if content_type != "application/pdf":
            raise ValidationError(
                "The uploaded file must have an application/pdf MIME type."
            )

    # 4. Inspect the file's PDF signature
    original_position = uploaded_file.tell()

    try:
        uploaded_file.seek(0)
        header = uploaded_file.read(1024)

        uploaded_file.seek(max(0, file_size - 4096))
        ending = uploaded_file.read(4096)

    finally:
        uploaded_file.seek(original_position)

    if b"%PDF-" not in header:
        raise ValidationError(
            "The file does not contain a valid PDF header."
        )

    if b"%%EOF" not in ending:
        raise ValidationError(
            "The file does not contain a valid PDF end marker."
        )


def validate_milestone_document(uploaded_file):
    """
    Validate a milestone submission document.

    Checks:
        1. Filename extension against the configured allowlist.
        2. Non-empty file.
        3. Maximum file size.
        4. Basic content signature for supported binary formats.
        5. Binary null-byte rejection for text formats.

    MIME metadata is not treated as authoritative because browser-
    supplied content types can be inaccurate or manipulated.

    This is basic file validation, NOT malware scanning.
    """

    if uploaded_file is None:
        return

    filename = str(getattr(uploaded_file, "name", ""))

    extension = Path(filename).suffix.lower()

    allowed_extensions = {
        value.lower()
        if value.startswith(".")
        else f".{value.lower()}"
        for value in settings.MILESTONE_ALLOWED_EXTENSIONS
    }

    if extension not in allowed_extensions:
        raise ValidationError(
            "This document format is not permitted."
        )

    file_size = getattr(uploaded_file, "size", 0)

    maximum_size = settings.MILESTONE_SUBMISSION_MAX_BYTES

    if file_size <= 0:
        raise ValidationError(
            "The uploaded document is empty."
        )

    if file_size > maximum_size:
        raise ValidationError(
            "The uploaded document exceeds the maximum "
            f"allowed size of {maximum_size // (1024 * 1024)} MB."
        )

    original_position = uploaded_file.tell()

    try:
        uploaded_file.seek(0)

        header = uploaded_file.read(1024)

        if extension == ".pdf":

            uploaded_file.seek(max(0, file_size - 4096))

            ending = uploaded_file.read(4096)

            if b"%PDF-" not in header:
                raise ValidationError(
                    "The document does not contain a valid PDF header."
                )

            if b"%%EOF" not in ending:
                raise ValidationError(
                    "The document does not contain a valid PDF end marker."
                )

        elif extension == ".png":

            if not header.startswith(b"\x89PNG\r\n\x1a\n"):
                raise ValidationError(
                    "The document does not contain a valid PNG signature."
                )

        elif extension in {".jpg", ".jpeg"}:

            if not header.startswith(b"\xff\xd8\xff"):
                raise ValidationError(
                    "The document does not contain a valid JPEG signature."
                )

        elif extension in {".doc", ".xls", ".ppt"}:

            ole_signature = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"

            if not header.startswith(ole_signature):
                raise ValidationError(
                    "The document does not contain a valid Office file signature."
                )

        elif extension in {".docx", ".xlsx", ".pptx"}:

            if not header.startswith(b"PK\x03\x04"):
                raise ValidationError(
                    "The document does not contain a valid Office archive signature."
                )

        elif extension in {".txt", ".csv"}:

            if b"\x00" in header:
                raise ValidationError(
                    "The text document contains binary data."
                )

    finally:
        uploaded_file.seek(original_position)
