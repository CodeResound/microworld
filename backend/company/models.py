"""Data models for the company app.

See ``company/docs/DATA_CONTRACT.md``. One Company row (enforced by the
database — ``uniq_company_singleton`` on ``singleton_key``, always 1), seven
BusinessHour rows.
"""

from __future__ import annotations

from core.models import BaseModel
from django.db import models


class Company(BaseModel):
    """The one store profile row."""

    # Always COMPANY_SINGLETON_KEY (1). Unique, so two concurrent first reads
    # cannot create two profiles; never serialized.
    singleton_key = models.PositiveSmallIntegerField(default=1, editable=False)
    name = models.CharField(max_length=150)
    tagline = models.CharField(max_length=200, blank=True)
    description = models.TextField(blank=True)
    pan_number = models.CharField(max_length=20, blank=True)
    vat_registered = models.BooleanField(default=False)
    contact_email = models.EmailField(blank=True)
    support_email = models.EmailField(blank=True)
    phone_primary = models.CharField(max_length=20, blank=True)
    phone_secondary = models.CharField(max_length=20, blank=True)
    # International form, e.g. +9779801234567: the storefront's wa.me link needs it.
    whatsapp_number = models.CharField(max_length=16, blank=True)
    address = models.CharField(max_length=255, blank=True)
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    # A map place page (reviews, photos, directions), not just a pin.
    map_url = models.URLField(max_length=500, blank=True)
    logo_light = models.ImageField(upload_to="company/", null=True, blank=True)
    logo_dark = models.ImageField(upload_to="company/", null=True, blank=True)
    hero_image = models.ImageField(upload_to="company/", null=True, blank=True)
    facebook_url = models.URLField(blank=True)
    instagram_url = models.URLField(blank=True)
    tiktok_url = models.URLField(blank=True)
    traffic_note = models.CharField(max_length=255, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["singleton_key"], name="uniq_company_singleton"),
            models.CheckConstraint(condition=models.Q(singleton_key=1), name="chk_company_singleton_key"),
        ]

    def __str__(self) -> str:
        return self.name


class BusinessHour(BaseModel):
    """One row per weekday (0=Monday … 6=Sunday), real times, unique day."""

    weekday = models.PositiveSmallIntegerField(unique=True)
    opens_at = models.TimeField(null=True, blank=True)
    closes_at = models.TimeField(null=True, blank=True)
    is_closed = models.BooleanField(default=False)

    class Meta:
        ordering = ["weekday"]
        constraints = [
            models.CheckConstraint(condition=models.Q(weekday__lte=6), name="chk_hour_weekday_range"),
        ]

    def __str__(self) -> str:
        if self.is_closed:
            return f"Day {self.weekday}: closed"
        return f"Day {self.weekday}: {self.opens_at}–{self.closes_at}"
