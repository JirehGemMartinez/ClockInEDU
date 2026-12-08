
"""
Phase 7.2 — Internship Risk Classification Service

PURPOSE
    Compare approved OJT completion against the progress expected
    from the scheduled internship dates.

GLOSSARY
    Expected progress:
        Percentage of the scheduled internship period elapsed.

    Approved completion:
        Percentage of required hours supported by approved attendance
        AND an approved linked daily log.

    Progress gap:
        Expected progress minus actual approved completion.

    Pending hours:
        Rendered hours awaiting approval. Never counted as approved.

    Risk thresholds:
        Institution-configured limits for On Track, At Risk and Critical.

    Awaiting review:
        A temporary status when pending hours could explain a
        progress gap. It does not increase actual approved completion.

CONFIGURATION
    SystemSetting key:
        risk_classification_thresholds

    Required JSON value:
        {
            "on_track_max_gap_percentage_points": 5,
            "critical_gap_percentage_points": 20
        }

    These are example configuration values, NOT official defaults.
"""

from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from django.utils import timezone

from ..models import SystemSetting
from .progress_service import calculate_placement_progress


RISK_THRESHOLDS_SETTING_KEY = "risk_classification_thresholds"

PERCENT_PRECISION = Decimal("0.01")
ZERO_PERCENT = Decimal("0.00")
HUNDRED_PERCENT = Decimal("100.00")


RISK_LABELS = {
    "on_track": "On Track",
    "at_risk": "At Risk",
    "critical": "Critical",
    "awaiting_review": "Awaiting Approval Review",
    "not_configured": "Risk Thresholds Not Configured",
    "configuration_invalid": "Risk Configuration Invalid",
    "not_applicable": "Not Applicable",
    "unavailable": "Risk Assessment Unavailable",
}


class RiskThresholdConfigurationError(ValueError):
    """
    Raised when risk threshold configuration is missing
    required fields or contains invalid values.
    """


def _to_percentage(value, field_name):
    """
    PURPOSE:
        Convert a supplied threshold into a validated Decimal.

    PARAMETERS:
        value:
            The JSON value retrieved from SystemSetting.

        field_name:
            Configuration field being validated.

    RETURNS:
        Decimal rounded to two decimal places.

    RULES:
        - Must be numeric.
        - Cannot be a boolean.
        - Must be between 0 and 100.
        - Cannot contain NaN or infinity.
    """

    if isinstance(value, bool):
        raise RiskThresholdConfigurationError(
            f"'{field_name}' must be a number, not a boolean."
        )

    try:
        percentage = Decimal(str(value))

    except (InvalidOperation, TypeError, ValueError):
        raise RiskThresholdConfigurationError(
            f"'{field_name}' must be a valid numeric percentage."
        )

    if (
        not percentage.is_finite()
        or not ZERO_PERCENT <= percentage <= HUNDRED_PERCENT
    ):
        raise RiskThresholdConfigurationError(
            f"'{field_name}' must be between 0 and 100."
        )

    return percentage.quantize(
        PERCENT_PRECISION,
        rounding=ROUND_HALF_UP,
    )


def validate_risk_thresholds(raw_value):
    """
    PURPOSE:
        Validate the institution's risk classification configuration.

    PARAMETERS:
        raw_value:
            JSON dictionary stored in SystemSetting.value.

    RETURNS:
        Dictionary containing two validated Decimal thresholds.

    BUSINESS RULE:
        Critical threshold must be greater than the On Track maximum.

        Gap <= On Track maximum: On Track
        Gap >= Critical boundary: Critical
        Otherwise: At Risk
    """

    if not isinstance(raw_value, dict):
        raise RiskThresholdConfigurationError(
            "Risk threshold configuration must be a JSON object."
        )

    required_fields = {
        "on_track_max_gap_percentage_points",
        "critical_gap_percentage_points",
    }

    missing_fields = required_fields - set(raw_value)

    if missing_fields:
        missing = ", ".join(sorted(missing_fields))

        raise RiskThresholdConfigurationError(
            f"Missing risk threshold field(s): {missing}."
        )

    on_track_max_gap = _to_percentage(
        raw_value["on_track_max_gap_percentage_points"],
        "on_track_max_gap_percentage_points",
    )

    critical_gap = _to_percentage(
        raw_value["critical_gap_percentage_points"],
        "critical_gap_percentage_points",
    )

    if critical_gap <= on_track_max_gap:
        raise RiskThresholdConfigurationError(
            "The Critical gap threshold must be greater than "
            "the maximum On Track gap threshold."
        )

    return {
        "on_track_max_gap_percentage_points": on_track_max_gap,
        "critical_gap_percentage_points": critical_gap,
    }


def load_risk_thresholds():
    """
    PURPOSE:
        Retrieve institution-configured risk thresholds.

    RETURNS:
        Validated threshold dictionary, or None if no setting exists.

    DATABASE:
        Reads SystemSetting.

    IMPORTANT:
        This function never creates or changes settings.
        Missing configuration must never be replaced with guessed defaults.
    """

    setting = (
        SystemSetting.objects
        .filter(key=RISK_THRESHOLDS_SETTING_KEY)
        .only("value")
        .first()
    )

    if setting is None:
        return None

    return validate_risk_thresholds(setting.value)


def calculate_expected_schedule_progress(
    placement,
    current_date=None,
):
    """
    PURPOSE:
        Calculate the percentage of the internship calendar period elapsed.

    PARAMETERS:
        placement:
            InternshipPlacement database object.

        current_date:
            Date used for calculation. Defaults to Django's local date.

    RETURNS:
        Decimal percentage from 0.00 to 100.00.

        Returns None if the internship schedule is invalid.

    FORMULA:
        elapsed calendar days / total scheduled calendar days * 100

    RULES:
        Before start date: 0%.
        On start date: 0%.
        On end date: 100%.
        After end date: 100%.

    NOTE:
        This uses linear calendar-day progress. The Phase 0 specification
        does not prescribe a more detailed expected-progress formula.
    """

    if current_date is None:
        current_date = timezone.localdate()

    if not isinstance(current_date, date):
        raise TypeError(
            "current_date must be a datetime.date value."
        )

    start_date = placement.start_date
    end_date = placement.end_date

    if (
        start_date is None
        or end_date is None
        or end_date <= start_date
    ):
        return None

    total_days = (end_date - start_date).days

    elapsed_days = (current_date - start_date).days

    elapsed_days = max(
        0,
        min(elapsed_days, total_days),
    )

    expected_percentage = (
        Decimal(elapsed_days) / Decimal(total_days)
    ) * HUNDRED_PERCENT

    return expected_percentage.quantize(
        PERCENT_PRECISION,
        rounding=ROUND_HALF_UP,
    )


def classify_progress_gap(progress_gap, thresholds):
    """
    PURPOSE:
        Convert a progress gap into an institutional risk classification.

    PARAMETERS:
        progress_gap:
            Expected progress minus actual approved completion.

        thresholds:
            Validated dictionary returned by validate_risk_thresholds().

    RETURNS:
        on_track, at_risk, or critical.

    RULES:
        Gap <= On Track maximum: On Track.
        Gap >= Critical boundary: Critical.
        Otherwise: At Risk.

    NOTE:
        Pending hours are handled separately by calculate_placement_risk().
    """

    gap = Decimal(str(progress_gap))

    on_track_max_gap = (
        thresholds["on_track_max_gap_percentage_points"]
    )

    critical_gap = (
        thresholds["critical_gap_percentage_points"]
    )

    if gap <= on_track_max_gap:
        return "on_track"

    if gap >= critical_gap:
        return "critical"

    return "at_risk"


def calculate_placement_risk(placement, current_date=None):
    """
    PURPOSE:
        Generate a complete risk-monitoring assessment for one placement.

    PARAMETERS:
        placement:
            InternshipPlacement being assessed.

        current_date:
            Optional date for deterministic calculations and testing.

    RETURNS:
        Dictionary containing:
            - Risk classification.
            - Expected progress.
            - Actual approved completion.
            - Provisional progress.
            - Progress gap.
            - Approved, pending and rejected hours.
            - Remaining hours.
            - Overdue information.
            - Threshold configuration status.

    BUSINESS RULES:

        1. Actual completion is obtained from the existing
           calculate_placement_progress() service.

        2. Pending and rejected hours are never counted as
           officially approved hours.

        3. Pending approval hours that could explain a progress
           gap result in awaiting_review.

        4. An overdue placement with incomplete approved hours
           becomes Critical unless pending hours could fulfill
           the complete required-hour target.

        5. Missing thresholds result in not_configured for
           ordinary gap-based classification.

        6. Only active placements with positive required hours
           and valid internship dates are assessable.

    SECURITY BOUNDARY:
        This service does not enforce user authorization.

        API views calling this service must first enforce
        RBAC permissions and placement ownership.

    SIDE EFFECTS:
        Read-only. No database records are modified.
    """

    if current_date is None:
        current_date = timezone.localdate()

    if not isinstance(current_date, date):
        raise TypeError(
            "current_date must be a datetime.date value."
        )

    # --------------------------------------------------------
    # 1. Obtain authoritative progress data.
    # --------------------------------------------------------

    progress = calculate_placement_progress(placement)

    required_hours = progress["required_hours"]
    approved_hours = progress["approved_hours"]
    pending_hours = progress["pending_hours"]
    rejected_hours = progress["rejected_hours"]
    remaining_hours = progress["remaining_hours"]

    actual_percentage = progress["completion_percentage"]

    # --------------------------------------------------------
    # 2. Calculate expected schedule progress.
    # --------------------------------------------------------

    expected_percentage = calculate_expected_schedule_progress(
        placement,
        current_date=current_date,
    )

    schedule_overdue = bool(
        placement.end_date is not None
        and current_date > placement.end_date
        and actual_percentage < HUNDRED_PERCENT
    )

    provisional_percentage = None
    progress_gap = None
    provisional_gap = None

    # --------------------------------------------------------
    # 3. Calculate provisional progress.
    #
    # Pending hours are included only to determine whether
    # outstanding approvals could explain the apparent gap.
    # They do NOT become officially approved completion.
    # --------------------------------------------------------

    if required_hours > 0:
        provisional_percentage = min(
            (
                (approved_hours + pending_hours)
                / required_hours
            ) * HUNDRED_PERCENT,
            HUNDRED_PERCENT,
        ).quantize(
            PERCENT_PRECISION,
            rounding=ROUND_HALF_UP,
        )

    if expected_percentage is not None:
        progress_gap = (
            expected_percentage - actual_percentage
        ).quantize(
            PERCENT_PRECISION,
            rounding=ROUND_HALF_UP,
        )

        if provisional_percentage is not None:
            provisional_gap = (
                expected_percentage - provisional_percentage
            ).quantize(
                PERCENT_PRECISION,
                rounding=ROUND_HALF_UP,
            )

    # --------------------------------------------------------
    # 4. Initialize assessment.
    # --------------------------------------------------------

    classification = "unavailable"
    reason = "invalid_internship_schedule"

    underlying_classification = None
    pending_review_may_explain_gap = None

    thresholds = None
    threshold_configuration_status = "not_checked"

    # --------------------------------------------------------
    # 5. Validate placement eligibility.
    # --------------------------------------------------------

    if placement.status != "active":

        classification = "not_applicable"
        reason = "placement_not_active"

    elif required_hours <= 0:

        classification = "unavailable"
        reason = "required_hours_must_be_positive"

    elif expected_percentage is None:

        classification = "unavailable"
        reason = (
            "internship_schedule_requires_valid_start_and_end_dates"
        )

    else:

        # ----------------------------------------------------
        # 6. Retrieve institution-configured thresholds.
        # ----------------------------------------------------

        try:
            thresholds = load_risk_thresholds()

            threshold_configuration_status = (
                "configured"
                if thresholds is not None
                else "missing"
            )

        except RiskThresholdConfigurationError:
            threshold_configuration_status = "invalid"

        # ----------------------------------------------------
        # 7. Handle overdue internship requirements.
        # ----------------------------------------------------

        if (
            schedule_overdue
            and actual_percentage < HUNDRED_PERCENT
        ):

            if provisional_percentage >= HUNDRED_PERCENT:

                classification = "awaiting_review"

                reason = (
                    "pending_approvals_may_complete_overdue_requirement"
                )

                pending_review_may_explain_gap = True

            else:

                classification = "critical"

                reason = (
                    "internship_period_overdue_with_incomplete_approved_hours"
                )

                pending_review_may_explain_gap = False

        # ----------------------------------------------------
        # 8. Handle missing configuration.
        # ----------------------------------------------------

        elif threshold_configuration_status == "missing":

            # A student already meeting the expected schedule
            # does not need numerical thresholds to establish that
            # they are not falling behind.

            if progress_gap <= ZERO_PERCENT:

                classification = "on_track"

                underlying_classification = "on_track"

                pending_review_may_explain_gap = False

                reason = (
                    "approved_progress_meets_or_exceeds_expected_progress"
                )

            # Pending approvals already explain the progress gap.

            elif provisional_gap <= ZERO_PERCENT:

                classification = "awaiting_review"

                pending_review_may_explain_gap = True

                reason = (
                    "pending_approvals_may_explain_progress_gap"
                )

            else:

                classification = "not_configured"

                reason = (
                    "risk_thresholds_have_not_been_configured"
                )

        # ----------------------------------------------------
        # 9. Handle malformed configuration.
        # ----------------------------------------------------

        elif threshold_configuration_status == "invalid":

            classification = "configuration_invalid"

            reason = (
                "risk_threshold_configuration_is_invalid"
            )

        # ----------------------------------------------------
        # 10. Perform ordinary risk classification.
        # ----------------------------------------------------

        else:

            underlying_classification = classify_progress_gap(
                progress_gap,
                thresholds,
            )

            provisional_classification = classify_progress_gap(
                provisional_gap,
                thresholds,
            )

            pending_review_may_explain_gap = (
                underlying_classification != "on_track"
                and provisional_classification == "on_track"
            )

            if pending_review_may_explain_gap:

                classification = "awaiting_review"

                reason = (
                    "pending_approvals_may_explain_progress_gap"
                )

            else:

                classification = underlying_classification

                reason = {
                    "on_track": (
                        "approved_progress_within_configured_range"
                    ),
                    "at_risk": (
                        "approved_progress_below_expected_range"
                    ),
                    "critical": (
                        "approved_progress_significantly_below_expected"
                    ),
                }[underlying_classification]

    # --------------------------------------------------------
    # 11. Return structured risk assessment.
    # --------------------------------------------------------

    return {
        "placement_id": placement.pk,

        "classification": classification,

        "classification_label": RISK_LABELS[classification],

        "reason": reason,

        "as_of_date": current_date.isoformat(),

        "expected_progress_percentage": expected_percentage,

        "actual_approved_progress_percentage": actual_percentage,

        "provisional_progress_percentage": provisional_percentage,

        "progress_gap_percentage_points": progress_gap,

        "approved_hours": approved_hours,

        "pending_hours": pending_hours,

        "rejected_hours": rejected_hours,

        "remaining_hours": remaining_hours,

        "schedule_overdue": schedule_overdue,

        "pending_review_may_explain_gap": (
            pending_review_may_explain_gap
        ),

        "underlying_classification": underlying_classification,

        "threshold_configuration_status": (
            threshold_configuration_status
        ),

        "thresholds": (
            {
                key: str(value)
                for key, value in thresholds.items()
            }
            if thresholds is not None else None
        ),
    }
