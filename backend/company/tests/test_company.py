"""Company singleton, hours validation, public payload, media streaming."""

from __future__ import annotations

from datetime import datetime, timedelta
from unittest import mock

from authenticate.constants import AuthorityType
from core.nepal.constants import NEPAL_TZ
from django.db import IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone
from inventory.tests.factories import make_user, png_bytes, token_for
from rest_framework import status
from rest_framework.test import APITestCase

from company.constants import ErrorCode
from company.models import BusinessHour, Company
from company.services import get_or_create_company, update_company


def _week(closed_sunday: bool = True) -> list[dict]:
    rows = [{"weekday": day, "opens_at": "10:00:00", "closes_at": "19:00:00", "is_closed": False} for day in range(6)]
    rows.append(
        {"weekday": 6, "opens_at": None, "closes_at": None, "is_closed": closed_sunday}
        if closed_sunday
        else {"weekday": 6, "opens_at": "11:00:00", "closes_at": "17:00:00", "is_closed": False}
    )
    return rows


class CompanyTests(APITestCase):
    def setUp(self) -> None:
        self.admin = make_user("adming", AuthorityType.ADMIN)
        self.client_s = self.client_class()
        self.client_s.credentials(HTTP_AUTHORIZATION=f"Bearer {token_for(self.admin)}")

    def test_singleton_created_on_first_access(self) -> None:
        first = get_or_create_company()
        second = get_or_create_company()
        self.assertEqual(first.id, second.id)
        self.assertEqual(Company.objects.count(), 1)

    def test_public_profile_no_auth(self) -> None:
        response = self.client.get(reverse("v1:company:public-profile"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.data["data"]
        self.assertIn("hours", data)
        self.assertIsNone(data["is_open_now"])  # no hours set yet
        # Public since 2026-09-26 by the owner's decision (ROADMAP.md §18.1), empty until set.
        self.assertEqual((data["pan_number"], data["vat_registered"]), ("", False))

    def test_public_profile_has_its_full_shape_before_the_first_save(self) -> None:
        response = self.client.get(reverse("v1:company:public-profile"))
        data = response.data["data"]
        self.assertEqual(Company.objects.count(), 0)  # a public read never writes
        self.assertEqual(data["name"], "Microworld")
        for field in ("tagline", "contact_email", "phone_primary", "address", "facebook_url"):
            self.assertEqual(data[field], "", field)
        self.assertIsNone(data["latitude"])
        self.assertEqual(data["media"], {"logo_light": None, "logo_dark": None, "hero_image": None})
        self.assertEqual(data["hours"], [])
        self.assertIsNone(data["is_open_now"])

    def test_admin_update_profile(self) -> None:
        response = self.client_s.patch(
            reverse("v1:company:admin-profile"),
            {"name": "Microworld Nepal", "tagline": "Tech that works", "pan_number": "601234567"},
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["data"]["name"], "Microworld Nepal")
        self.assertEqual(response.data["data"]["pan_number"], "601234567")

    def test_profile_update_rejects_anonymous_and_admits_admin(self) -> None:
        """The staff tier was removed on 2026-08-18, so no authenticated authority is
        refused here any more — this asserts the two facts that remain: an
        anonymous caller is rejected, and an admin gets through. The tier that
        used to fail this gate is the one the store actually employs.
        """
        anonymous = self.client.patch(reverse("v1:company:admin-profile"), {"name": "X"})
        self.assertEqual(anonymous.status_code, status.HTTP_401_UNAUTHORIZED)
        allowed = self.client_s.patch(reverse("v1:company:admin-profile"), {"name": "X"})
        self.assertEqual(allowed.status_code, status.HTTP_200_OK)

    def test_hours_set_and_public_open_now(self) -> None:
        response = self.client_s.put(reverse("v1:company:admin-hours"), _week(), format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(BusinessHour.objects.count(), 7)
        public = self.client.get(reverse("v1:company:public-profile"))
        self.assertEqual(len(public.data["data"]["hours"]), 7)
        self.assertIsNotNone(public.data["data"]["is_open_now"])

    def test_public_open_now_reads_the_loaded_week(self) -> None:
        """The public profile serializes the week's hours and derives "open now"
        from those same rows: the hours table is read once (2026-12-11)."""
        self.client_s.put(reverse("v1:company:admin-hours"), _week(closed_sunday=True), format="json")
        cases = (
            (datetime(2026, 12, 14, 12, 0, tzinfo=NEPAL_TZ), True),  # Monday, inside 10:00–19:00
            (datetime(2026, 12, 14, 20, 0, tzinfo=NEPAL_TZ), False),  # Monday, after closing
            (datetime(2026, 12, 13, 12, 0, tzinfo=NEPAL_TZ), False),  # Sunday, closed all day
        )
        for moment, expected in cases:
            with self.subTest(moment=moment), mock.patch("company.selectors.timezone.now", return_value=moment):
                with CaptureQueriesContext(connection) as captured:
                    public = self.client.get(reverse("v1:company:public-profile"))
                self.assertEqual(public.data["data"]["is_open_now"], expected)
                hour_reads = [query for query in captured if 'FROM "company_businesshour"' in query["sql"]]
                self.assertEqual(len(hour_reads), 1)

    def test_hours_can_be_reset(self) -> None:
        """Regression: the second PUT must replace, not collide with, the first."""
        first = self.client_s.put(reverse("v1:company:admin-hours"), _week(), format="json")
        self.assertEqual(first.status_code, status.HTTP_200_OK)
        second = self.client_s.put(reverse("v1:company:admin-hours"), _week(closed_sunday=False), format="json")
        self.assertEqual(second.status_code, status.HTTP_200_OK, second.data)
        self.assertEqual(BusinessHour.objects.count(), 7)
        self.assertFalse(BusinessHour.objects.get(weekday=6).is_closed)

    def test_hours_require_all_seven_days(self) -> None:
        response = self.client_s.put(reverse("v1:company:admin-hours"), _week()[:6], format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["error"]["code"], ErrorCode.HOURS_INVALID)

    def test_hours_reject_backwards_times(self) -> None:
        rows = _week()
        rows[0]["opens_at"], rows[0]["closes_at"] = "19:00:00", "10:00:00"
        response = self.client_s.put(reverse("v1:company:admin-hours"), rows, format="json")
        self.assertEqual(response.data["error"]["code"], ErrorCode.HOURS_INVALID)

    def test_media_upload_and_stream(self) -> None:
        from django.core.files.uploadedfile import SimpleUploadedFile

        upload = SimpleUploadedFile("logo.png", png_bytes(), content_type="image/png")
        response = self.client_s.patch(reverse("v1:company:admin-profile"), {"logo_light": upload}, format="multipart")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        # The path is versioned (?v=) so a replaced image gets a new URL (core.media).
        first_url = response.data["data"]["media"]["logo_light"]
        self.assertRegex(first_url, r"^/api/v1/company/media/logo_light/\?v=\d+$")
        streamed = self.client.get(first_url)
        self.assertEqual(streamed.status_code, status.HTTP_200_OK)
        replacement = SimpleUploadedFile("logo.png", png_bytes(), content_type="image/png")
        replaced = self.client_s.patch(
            reverse("v1:company:admin-profile"), {"logo_light": replacement}, format="multipart"
        )
        self.assertNotEqual(replaced.data["data"]["media"]["logo_light"], first_url)
        missing = self.client.get(reverse("v1:company:media", args=["hero_image"]))
        self.assertEqual(missing.status_code, status.HTTP_404_NOT_FOUND)
        bogus = self.client.get(reverse("v1:company:media", args=["passwords"]))
        self.assertEqual(bogus.status_code, status.HTTP_404_NOT_FOUND)

    def test_audit_emitted_on_update(self) -> None:
        from audit.models import AuditEvent

        self.client_s.patch(reverse("v1:company:admin-profile"), {"name": "Microworld"})
        self.assertIn("company_updated", set(AuditEvent.objects.values_list("action", flat=True)))


class StorefrontContactFieldTests(APITestCase):
    """WhatsApp number, map link, VAT flag and the public PAN (ROADMAP.md §18 Phase 7)."""

    def setUp(self) -> None:
        self.admin = make_user("adm-contact", AuthorityType.ADMIN)
        self.client_s = self.client_class()
        self.client_s.credentials(HTTP_AUTHORIZATION=f"Bearer {token_for(self.admin)}")
        self.url = reverse("v1:company:admin-profile")

    def test_the_new_fields_are_saved_and_public(self) -> None:
        response = self.client_s.patch(
            self.url,
            {
                "whatsapp_number": "+977 980-1234567",
                "map_url": "https://maps.app.goo.gl/abc123",
                "pan_number": "601234567",
                "vat_registered": True,
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(response.data["data"]["whatsapp_number"], "+9779801234567")  # spaces and dashes dropped
        public = self.client.get(reverse("v1:company:public-profile")).data["data"]
        self.assertEqual(
            (public["whatsapp_number"], public["map_url"], public["pan_number"], public["vat_registered"]),
            ("+9779801234567", "https://maps.app.goo.gl/abc123", "601234567", True),
        )

    def test_a_local_or_malformed_whatsapp_number_is_refused(self) -> None:
        for bad in ("9801234567", "+0123456789", "+97798abc", "+1234"):
            with self.subTest(number=bad):
                response = self.client_s.patch(self.url, {"whatsapp_number": bad}, format="json")
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
                self.assertIn("whatsapp_number", response.data["error"]["details"])

    def test_the_map_link_must_be_https(self) -> None:
        response = self.client_s.patch(self.url, {"map_url": "http://maps.example.com/x"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("map_url", response.data["error"]["details"])

    def test_the_empty_profile_carries_the_new_fields(self) -> None:
        data = self.client.get(reverse("v1:company:public-profile")).data["data"]
        self.assertEqual(
            (data["whatsapp_number"], data["map_url"], data["pan_number"], data["vat_registered"]), ("", "", "", False)
        )


class CompanyAdminHoursTests(APITestCase):
    """The admin read carries the weekly hours (admin-portal request 5.2)."""

    def setUp(self) -> None:
        self.staff = make_user("adminhours", AuthorityType.ADMIN)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_for(self.staff)}")

    def test_admin_get_and_patch_include_hours(self) -> None:
        week = [{"weekday": day, "opens_at": "10:00", "closes_at": "19:00", "is_closed": day == 6} for day in range(7)]
        self.client.put(reverse("v1:company:admin-hours"), week, format="json")
        read = self.client.get(reverse("v1:company:admin-profile"))
        self.assertEqual(read.status_code, status.HTTP_200_OK)
        self.assertEqual(len(read.data["data"]["hours"]), 7)
        self.assertTrue(read.data["data"]["hours"][6]["is_closed"])
        patched = self.client.patch(reverse("v1:company:admin-profile"), {"tagline": "Tech for all"}, format="json")
        self.assertEqual(len(patched.data["data"]["hours"]), 7)

    def test_hours_are_empty_before_they_are_set(self) -> None:
        self.assertEqual(self.client.get(reverse("v1:company:admin-profile")).data["data"]["hours"], [])


class CompanyImageClearingTests(APITestCase):
    """An image can be cleared with ``null``; a cleared or replaced file is purged after commit."""

    def setUp(self) -> None:
        from inventory.tests.factories import uploaded_png

        self.admin = make_user("admini", AuthorityType.ADMIN)
        self.client_s = self.client_class()
        self.client_s.credentials(HTTP_AUTHORIZATION=f"Bearer {token_for(self.admin)}")
        self.url = reverse("v1:company:admin-profile")
        company = get_or_create_company()
        company.logo_light = uploaded_png("store-logo.png")
        company.hero_image = uploaded_png("store-hero.png")
        company.save()
        self.logo_name, self.hero_name = company.logo_light.name, company.hero_image.name
        self.storage = company.logo_light.storage
        self.addCleanup(self._remove_files)

    def _remove_files(self) -> None:
        company = get_or_create_company()
        for field in ("logo_light", "logo_dark", "hero_image"):
            if getattr(company, field):
                getattr(company, field).delete(save=False)
        for name in (self.logo_name, self.hero_name):
            if self.storage.exists(name):
                self.storage.delete(name)

    def test_null_clears_the_image_and_purges_the_file(self) -> None:
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client_s.patch(self.url, {"logo_light": None}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertIsNone(response.data["data"]["media"]["logo_light"])
        self.assertIsNotNone(response.data["data"]["media"]["hero_image"])
        self.assertFalse(get_or_create_company().logo_light)
        self.assertFalse(self.storage.exists(self.logo_name))
        self.assertTrue(self.storage.exists(self.hero_name))
        self.assertEqual(self.client.get(reverse("v1:company:media", args=["logo_light"])).status_code, 404)

    def test_replacing_an_image_purges_the_old_file(self) -> None:
        from django.core.files.uploadedfile import SimpleUploadedFile

        upload = SimpleUploadedFile("new-hero.png", png_bytes(), content_type="image/png")
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client_s.patch(self.url, {"hero_image": upload}, format="multipart")
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        new_name = get_or_create_company().hero_image.name
        self.assertTrue(self.storage.exists(new_name))
        self.assertFalse(self.storage.exists(self.hero_name))
        self.assertTrue(self.storage.exists(self.logo_name))

    def test_an_upload_is_stored_without_metadata_under_a_generated_name(self) -> None:
        """Like the catalogue's images (§14): EXIF dropped, client name never stored."""
        import io

        from django.core.files.uploadedfile import SimpleUploadedFile
        from PIL import ExifTags, Image

        exif = Image.Exif()
        exif[ExifTags.Base.Make] = "SpyCam"
        exif.get_ifd(ExifTags.IFD.GPSInfo)[ExifTags.GPS.GPSLatitudeRef] = "N"
        buffer = io.BytesIO()
        Image.new("RGB", (40, 20), "red").save(buffer, format="JPEG", exif=exif)
        upload = SimpleUploadedFile("owner-home.jpg", buffer.getvalue(), content_type="image/jpeg")
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client_s.patch(self.url, {"hero_image": upload}, format="multipart")
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        stored = get_or_create_company().hero_image
        self.assertNotIn("owner-home", stored.name)
        self.assertTrue(stored.name.endswith(".jpg"), stored.name)
        with stored.open("rb") as handle, Image.open(handle) as image:
            exif_after = image.getexif()
            self.assertNotIn(ExifTags.Base.Make, exif_after)
            self.assertEqual(dict(exif_after.get_ifd(ExifTags.IFD.GPSInfo)), {})

    def test_an_unrelated_edit_keeps_every_file(self) -> None:
        with self.captureOnCommitCallbacks(execute=True):
            self.client_s.patch(self.url, {"tagline": "Laptops and more"}, format="json")
        self.assertTrue(self.storage.exists(self.logo_name))
        self.assertTrue(self.storage.exists(self.hero_name))

    def test_a_rolled_back_update_keeps_the_file(self) -> None:
        from unittest import mock

        from company.services import update_company

        with mock.patch("company.services._audit", side_effect=RuntimeError("boom")):
            with self.assertRaises(RuntimeError):
                with self.captureOnCommitCallbacks(execute=True):
                    update_company(actor=self.admin, logo_light=None)
        self.assertTrue(get_or_create_company().logo_light)
        self.assertTrue(self.storage.exists(self.logo_name))


class SingletonIntegrityTests(APITestCase):
    """The one-row rule is the database's, and an update writes only what was sent
    (2026-09-27, ``docs/DEBUG_HISTORY.md``)."""

    def setUp(self) -> None:
        self.admin = make_user("adminsingle", AuthorityType.ADMIN)

    def test_a_second_company_row_is_refused_by_the_database(self) -> None:
        get_or_create_company()
        with self.assertRaises(IntegrityError), transaction.atomic():
            Company.objects.create(name="Duplicate")
        self.assertEqual(Company.objects.count(), 1)

    def test_an_update_writes_only_the_fields_it_was_sent(self) -> None:
        company = get_or_create_company()
        company.phone_primary = "01-4000000"
        company.save()
        with CaptureQueriesContext(connection) as queries:
            update_company(actor=self.admin, tagline="New tagline")
        updates = [query["sql"] for query in queries.captured_queries if query["sql"].startswith("UPDATE")]
        company_updates = [sql for sql in updates if "company_company" in sql]
        self.assertEqual(len(company_updates), 1, updates)
        self.assertIn("tagline", company_updates[0])
        self.assertNotIn("phone_primary", company_updates[0])


class SingletonMigrationTests(TransactionTestCase):
    """``0003_company_singleton_constraint`` removes only empty duplicate rows and
    stops, deleting nothing, when two rows hold data."""

    migrate_from = [("company", "0002_storefront_contact_fields")]
    migrate_to = [("company", "0003_company_singleton_constraint")]

    def setUp(self) -> None:
        executor = MigrationExecutor(connection)
        executor.migrate(self.migrate_from)
        self.OldCompany = executor.loader.project_state(self.migrate_from).apps.get_model("company", "Company")

    def tearDown(self) -> None:
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(executor.loader.graph.leaf_nodes())

    def _rows(self, *specs: dict) -> list:
        rows = []
        for offset, spec in enumerate(specs):
            row = self.OldCompany.objects.create(**{"name": "Microworld", **spec})
            self.OldCompany.objects.filter(pk=row.pk).update(created_at=timezone.now() + timedelta(seconds=offset))
            rows.append(row)
        return rows

    def _migrate(self) -> None:
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(self.migrate_to)

    def test_empty_duplicates_leave_the_oldest_row(self) -> None:
        oldest, _newer = self._rows({}, {})
        self._migrate()
        self.assertEqual(list(Company.objects.values_list("id", flat=True)), [oldest.id])

    def test_the_row_holding_data_is_kept_over_an_older_empty_one(self) -> None:
        _empty, edited = self._rows({}, {"phone_primary": "01-4000000"})
        self._migrate()
        self.assertEqual(list(Company.objects.values_list("id", flat=True)), [edited.id])

    def test_two_rows_holding_data_stop_the_migration(self) -> None:
        first, second = self._rows({"name": "Microworld Pvt"}, {"tagline": "Tech"})
        with self.assertRaisesMessage(RuntimeError, "Nothing was deleted"):
            self._migrate()
        self.assertEqual(self.OldCompany.objects.count(), 2)
        self.OldCompany.objects.filter(pk=second.pk).delete()  # the operator's manual merge
        self._migrate()
        self.assertEqual(list(Company.objects.values_list("id", flat=True)), [first.id])
