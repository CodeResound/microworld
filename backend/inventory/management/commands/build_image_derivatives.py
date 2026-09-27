"""Write the fixed-width WebP copies of product images (API.md §13.1)."""

from typing import Any

from django.core.management.base import BaseCommand

from inventory.exceptions import OversizeImageError
from inventory.models import ProductImage
from inventory.services import build_image_derivatives


class Command(BaseCommand):
    help = (
        "Write the 320/640/1024-pixel WebP copies that the image stream serves for ?w=, for every product "
        "image missing them (all of them with --force). New uploads get theirs automatically; run this once "
        "after upgrading to a release that introduced them, or after restoring media. Safe to repeat. "
        "An image over the upload pixel cap (40 megapixels) is skipped without being decoded and reported; "
        "skips do not fail the run, other errors do (exit status 1)."
    )

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("--force", action="store_true", help="Rewrite copies that already exist.")

    def handle(self, *args: Any, **options: Any) -> None:
        written, images, skipped, failed = 0, 0, 0, 0
        for image in ProductImage.objects.order_by("created_at").iterator():
            images += 1
            try:
                written += build_image_derivatives(image, force=options["force"])
            except OversizeImageError as exc:
                skipped += 1
                self.stderr.write(f"Image {image.pk}: skipped, {exc}")
            except Exception as exc:  # a missing or corrupt original must not stop the run
                failed += 1
                self.stderr.write(f"Image {image.pk}: {exc}")
        message = f"Wrote {written} image cop(ies) for {images} image(s); {skipped} skipped; {failed} failed."
        self.stdout.write(self.style.WARNING(message) if failed or skipped else self.style.SUCCESS(message))
        if failed:
            raise SystemExit(1)
