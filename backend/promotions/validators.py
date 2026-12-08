"""Field validators for the promotions app."""

from django.core.validators import RegexValidator

# Campaign (and, in Phase 2, coupon) codes: ASCII system identifiers (§39.7),
# stored upper-case. Letters and digits in hyphen-separated groups, 3 or more
# characters: WEEKEND-DEALS, DASHAIN25.
validate_promo_code = RegexValidator(
    regex=r"^(?=.{3,40}$)[A-Z0-9]+(?:-[A-Z0-9]+)*$",
    message="Use 3 to 40 capital letters and digits, optionally in groups separated by single hyphens.",
    code="invalid_code",
)
