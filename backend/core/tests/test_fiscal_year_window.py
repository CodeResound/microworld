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
