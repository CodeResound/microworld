"""Fiscal-year windows must cover the whole of Ashadh, including a 32nd day (§39.4).

Regression for a helper that returned Ashadh 31 as the fiscal-year end, which
every caller treated as exclusive. That dropped Ashadh 31 in every year, and in
a 32-day Ashadh it dropped Ashadh 32 as well.
"""

from datetime import date

from django.test import SimpleTestCase

from core.nepal.calendar import fiscal_year_gregorian_range, to_bs
from core.querying import resolve_window


class FiscalYearRangeTests(SimpleTestCase):
    def test_end_is_the_next_fiscal_years_first_day(self) -> None:
        # FY 2081/82: Shrawan 1 2081 → Ashadh 32 2082 (a 32-day Ashadh).
        start, end = fiscal_year_gregorian_range("2081/82")
        self.assertEqual(start, date(2024, 7, 16))
        self.assertEqual(end, date(2025, 7, 17))
        self.assertEqual(fiscal_year_gregorian_range("2082/83")[0], end)

    def test_the_last_day_of_a_32_day_ashadh_is_inside_the_range(self) -> None:
        start, end = fiscal_year_gregorian_range("2081/82")
        last_day = date(2025, 7, 16)
        self.assertEqual((to_bs(last_day).month, to_bs(last_day).day), (3, 32))
        self.assertTrue(start <= last_day < end)

    def test_the_last_day_of_a_31_day_ashadh_is_inside_the_range(self) -> None:
        start, end = fiscal_year_gregorian_range("2079/80")
        last_day = date(2023, 7, 16)
        self.assertEqual((to_bs(last_day).month, to_bs(last_day).day), (3, 31))
        self.assertTrue(start <= last_day < end)

    def test_resolve_window_passes_the_exclusive_end_through(self) -> None:
        self.assertEqual(
            resolve_window(fiscal_year="2081/82"),
            (date(2024, 7, 16), date(2025, 7, 17)),
        )


class FiscalYearLabelTests(SimpleTestCase):
    """The part after "/" must name the year that follows the first part.

    Regression: the helper read only the first part, so ``?fiscal_year=2082/99``
    was accepted and silently answered as 2082/83.
    """

    def test_a_mismatched_suffix_is_refused(self) -> None:
        for label in ("2082/99", "2082/82", "2082/3", "2082/083", "2082/8a", "02082/83"):
            with self.subTest(label=label), self.assertRaises(ValueError):
                fiscal_year_gregorian_range(label)

    def test_the_matching_suffix_is_accepted(self) -> None:
        self.assertEqual(fiscal_year_gregorian_range("2082/83")[0], fiscal_year_gregorian_range(" 2082/83 ")[0])

    def test_the_shared_validator_refuses_a_mismatched_suffix(self) -> None:
        from django.core.exceptions import ValidationError

        from core.validators import validate_fiscal_year_label

        validate_fiscal_year_label("2082/83")
        with self.assertRaises(ValidationError):
            validate_fiscal_year_label("2082/99")


class ToBsNaiveDatetimeTests(SimpleTestCase):
    """A naive datetime is read as UTC, as the docstring always said.

    Regression: it was labelled NPT instead, so 20:00 UTC on 15 July 2025 (01:45
    NPT on the 16th) rendered as the 15th's BS date.
    """

    def test_a_naive_datetime_is_treated_as_utc(self) -> None:
        from datetime import UTC, datetime

        naive = datetime(2025, 7, 15, 20, 0)
        self.assertEqual(str(to_bs(naive)), str(to_bs(naive.replace(tzinfo=UTC))))
        self.assertEqual((to_bs(naive).month, to_bs(naive).day), (3, 32))
