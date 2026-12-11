"""Seed (or remove) the demo catalogue.

Part of the demo dataset orchestrated by ``core.seed_demo_data``. Builds a
coherent tech-store catalogue through the inventory services — so every row
obeys the same rules as API-created data (leaf categories bound to a product
type, variant coordinates on variant-axis attributes only, the stock ledger as
the source of truth, publish blocked without a variant and an image) — and
fills every field the storefront and the admin portal can show:

- 5 departments; 7 product types (with descriptions) carrying 17 typed
  attributes, colour attributes shown as swatches with a hex per value;
  10 categories (a parent/child branch under Audio) with a landing photo,
  description, and SEO fields; 10 brands with generated logos and SEO fields;
- 22 products — 20 published, 1 draft, 1 archived — with long descriptions,
  tags, warranty terms, SEO fields, a product video on six of them, grouped
  spec sheets, non-axis attribute values, and related links;
- 1–3 variants each with price, sale (compare-at) price, cost, an EAN-13
  barcode, shipping weight, and a low-stock threshold — including one
  discontinued (inactive) variant;
- real product photos (``inventory/demo_assets/``, Wikimedia Commons, see its
  ``CREDITS.md``), colour photos bound to their variant so the gallery follows
  the colour picker; a product whose photo file is missing falls back to a
  generated image;
- a backdated stock ledger per variant (opening stock ~11 weeks ago, restocks,
  a damage write-off, count corrections), including one sold-out and one
  low-stock variant so every availability state shows;
- 30 days of page-view counts per published product (the trading report and
  the "popular" signals).

Idempotent: rows are found by natural key (slug, name, code, SKU) and reused;
taxonomy rows that already exist only get their *blank* fields filled. A
product that already exists is left as it is — ``seed_demo_data --reset``
rebuilds it from this file. ``--remove`` deletes the seeded products (with
their variants, ledger rows, view counts, and image files) and then each seeded
taxonomy row that nothing else still uses — a taxonomy row a hand-made product
depends on is kept and reported.
"""

from __future__ import annotations

import hashlib
import random
from datetime import timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

from authenticate.selectors import get_first_active_staff_account, get_user_by_username
from core.demo_seed import DEMO_FILE_PREFIX, days_ago, render_logo, render_product_image, require_development
from core.nepal.calendar import nepal_today
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Model, ProtectedError

from inventory import services
from inventory.constants import IMAGE_DERIVATIVE_WIDTHS, AttributeDisplay, ProductStatus, StockMovementReason
from inventory.models import (
    Attribute,
    AttributeValue,
    Brand,
    Category,
    Department,
    Product,
    ProductType,
    ProductVariant,
    ProductViewDaily,
    RelatedProduct,
    StockMovement,
)

ASSETS = Path(__file__).resolve().parents[2] / "demo_assets"
VIEW_HISTORY_DAYS = 30

# ---------------------------------------------------------------------------
# Taxonomy
# ---------------------------------------------------------------------------

DEPARTMENTS = [
    ("computing", "Computing", "Laptops, monitors and everything for the desk."),
    ("mobile", "Mobile & Tablets", "Smartphones and tablets from the major brands."),
    ("audio", "Audio", "Headphones and earbuds for commuting, work and play."),
    ("peripherals", "Peripherals", "Keyboards, mice and desk upgrades."),
    ("gaming", "Gaming", "High-refresh gaming laptops and gear."),
]

PRODUCT_TYPE_DESCRIPTIONS = {
    "Laptop": "Portable computers; variants differ by memory and storage.",
    "Smartphone": "Phones; variants differ by storage and colour.",
    "Tablet": "Tablets; variants differ by storage and Wi-Fi or cellular.",
    "Headphones": "Over-ear headphones and earbuds; variants differ by colour.",
    "Monitor": "External displays; one variant per model.",
    "Keyboard": "Keyboards; variants differ by switch type.",
    "Mouse": "Mice; variants differ by colour.",
}

# product type → attributes: (code, name, value_type, unit, is_variant_axis, is_filterable)
PRODUCT_TYPES: dict[str, list[tuple[str, str, str, str, bool, bool]]] = {
    "Laptop": [
        ("ram", "RAM", "integer", "GB", True, True),
        ("storage", "Storage", "integer", "GB", True, True),
        ("panel", "Panel", "text", "", False, True),
        ("processor", "Processor", "text", "", False, True),
    ],
    "Smartphone": [
        ("storage", "Storage", "integer", "GB", True, True),
        ("colour", "Colour", "text", "", True, True),
    ],
    "Tablet": [
        ("storage", "Storage", "integer", "GB", True, True),
        ("connectivity", "Connectivity", "text", "", True, True),
    ],
    "Headphones": [
        ("colour", "Colour", "text", "", True, True),
        ("noise_cancelling", "Noise cancelling", "boolean", "", False, True),
    ],
    "Monitor": [
        ("screen_size", "Screen size", "decimal", "in", False, True),
        ("refresh_rate", "Refresh rate", "integer", "Hz", False, True),
        ("panel", "Panel", "text", "", False, True),
    ],
    "Keyboard": [
        ("switch", "Switch", "text", "", True, True),
        ("layout", "Layout", "text", "", False, True),
    ],
    "Mouse": [
        ("colour", "Colour", "text", "", True, True),
        ("connectivity", "Connectivity", "text", "", False, True),
    ],
}

# Attributes the storefront shows as colour dots; every value gets a hex from SWATCHES.
SWATCH_ATTRIBUTE_CODES = {"colour"}
SWATCHES = {
    "Black": "#1C1C1E",
    "White": "#F2F1EC",
    "Titanium Grey": "#7D7A75",
    "Titanium Violet": "#6B5B95",
    "Ocean Blue": "#1F5F8B",
    "Midnight Black": "#222226",
    "Platinum Silver": "#CFCBC4",
    "Graphite": "#4A4F57",
    "Pale Grey": "#D5D8DC",
    "Awesome Lightgray": "#DADDE0",
    "Awesome Graphite": "#3B3D42",
    "Magenta": "#E0307A",
}

# slug → (name, department slug, parent slug, product type, display order, description)
CATEGORIES: list[tuple[str, str, str, str | None, str | None, int, str]] = [
    (
        "laptops",
        "Laptops",
        "computing",
        None,
        "Laptop",
        1,
        "Thin-and-light ultrabooks and business laptops for study, work and travel.",
    ),
    (
        "monitors",
        "Monitors",
        "computing",
        None,
        "Monitor",
        2,
        "Office, creative and high-refresh gaming monitors from 27 inches up.",
    ),
    (
        "smartphones",
        "Smartphones",
        "mobile",
        None,
        "Smartphone",
        1,
        "Flagship and mid-range 5G phones from Apple, Samsung and Xiaomi.",
    ),
    ("tablets", "Tablets", "mobile", None, "Tablet", 2, "iPads and Android tablets, with pens and keyboards."),
    ("headphones", "Headphones", "audio", None, None, 1, "Noise-cancelling headphones and true-wireless earbuds."),
    (
        "over-ear-headphones",
        "Over-Ear Headphones",
        "audio",
        "headphones",
        "Headphones",
        1,
        "Full-size wireless headphones with active noise cancelling.",
    ),
    (
        "wireless-earbuds",
        "Wireless Earbuds",
        "audio",
        "headphones",
        "Headphones",
        2,
        "True-wireless earbuds with charging cases.",
    ),
    (
        "keyboards",
        "Keyboards",
        "peripherals",
        None,
        "Keyboard",
        1,
        "Wireless mechanical keyboards with hot-swappable switches.",
    ),
    ("mice", "Mice", "peripherals", None, "Mouse", 2, "Productivity and esports mice, wired and wireless."),
    (
        "gaming-laptops",
        "Gaming Laptops",
        "gaming",
        None,
        "Laptop",
        1,
        "RTX gaming laptops with high-refresh displays.",
    ),
]

# slug → (name, logo colour, description)
BRANDS: list[tuple[str, str, str, str]] = [
    ("asus", "Asus", "#00539B", "Taiwanese maker of ROG, TUF and Zenbook laptops."),
    ("apple", "Apple", "#1D1D1F", "MacBook, iPhone, iPad, AirPods and displays."),
    ("samsung", "Samsung", "#1428A0", "Galaxy phones, tablets and wearables."),
    ("lenovo", "Lenovo", "#E2231A", "Legion, Yoga and ThinkPad laptops."),
    ("dell", "Dell", "#007DB8", "XPS laptops and UltraSharp monitors."),
    ("sony", "Sony", "#2B2B2B", "Class-leading noise-cancelling audio."),
    ("logitech", "Logitech", "#00B8FC", "Mice, keyboards and desk peripherals."),
    ("xiaomi", "Xiaomi", "#FF6900", "Value-packed Redmi and Xiaomi smartphones."),
    ("keychron", "Keychron", "#3A3A3A", "Wireless mechanical keyboards."),
    ("lg", "LG", "#A50034", "UltraGear gaming and UltraFine monitors."),
]

# ---------------------------------------------------------------------------
# Products
#
# Product keys: ``photos`` is the gallery in order — (caption, variant SKU or
# None); photo N is ``demo_assets/products/<slug>-N.jpg`` and the first is the
# primary. ``look`` and ``kind`` only drive the generated fallback image.
# ``weight`` is the shipping weight in grams for every variant; ``views`` is a
# popularity weight for the page-view history.
#
# Variant keys: sku, suffix, price, compare (compare_at_price), cost, axes
# ({attribute code: value}), stock (initial units), restock (units received
# three weeks ago), damage / correction (units), threshold (low-stock
# threshold), active (False = discontinued). ``attrs`` are non-axis values.
# ---------------------------------------------------------------------------

PRODUCTS: list[dict[str, Any]] = [
    {
        "slug": "zephyrus-g14-2026",
        "name": "Asus ROG Zephyrus G14 (2026)",
        "brand": "asus",
        "category": "gaming-laptops",
        "kind": "laptop",
        "short": "14-inch gaming ultrabook with a 120Hz OLED panel and RTX graphics.",
        "description": (
            "The G14 packs a Ryzen AI 9 and RTX 5070 into a 1.5 kg aluminium chassis. The 3K OLED "
            "display runs at 120Hz with G-Sync, and the 73 Wh battery lasts a full working day away "
            "from the charger.\n\n"
            "Tri-fan cooling with liquid-metal on the CPU keeps it quiet in Silent mode and fast in "
            "Turbo. The Slash lighting strip on the lid is programmable, and the keyboard is backlit "
            "per key.\n\n"
            "In the box: the laptop, a 200 W charger and a 100 W USB-C charger for travel."
        ),
        "tags": ["gaming", "oled", "ultrabook", "rtx"],
        "warranty": 24,
        "warranty_note": "2-year Asus Nepal warranty; 1 year for the battery.",
        "year": 2026,
        "featured": True,
        "video": "https://www.youtube.com/watch?v=_rbl-DWjmaU",
        "views": 9,
        "weight": 2600,
        "look": ("#E9EDF5", "#B9C3D6", "#2B2F36", "#7C5CFF"),
        "attrs": {"panel": "OLED", "processor": "AMD Ryzen AI 9 HX 370"},
        "specs": [
            ("Display", "Panel", "14-inch 3K (2880 x 1800) OLED, 120Hz, G-Sync"),
            ("Display", "Brightness", "500 nits HDR, 100% DCI-P3"),
            ("Performance", "Processor", "AMD Ryzen AI 9 HX 370, 12 cores"),
            ("Performance", "Graphics", "NVIDIA GeForce RTX 5070 8 GB, 110 W"),
            ("Memory & Storage", "Memory", "LPDDR5X-7500, soldered"),
            ("Memory & Storage", "Storage", "PCIe 4.0 NVMe SSD, one M.2 slot"),
            ("Connectivity", "Ports", "USB4, USB-C 3.2, 2x USB-A, HDMI 2.1, microSD, 3.5 mm"),
            ("Connectivity", "Wireless", "Wi-Fi 7, Bluetooth 5.4"),
            ("Battery", "Capacity", "73 Wh, 100 W USB-C charging"),
            ("Physical", "Weight", "1.5 kg"),
            ("Physical", "Thickness", "16.3 – 18.3 mm"),
            ("Software", "Operating system", "Windows 11 Home"),
        ],
        "photos": [
            ("Open on the store display", None),
            ("ROG lid in Eclipse Gray", None),
            ("Backlit keyboard close-up", None),
        ],
        "variants": [
            {
                "sku": "ASUS-G14-16-1TB",
                "suffix": "16 GB / 1 TB",
                "price": "285000",
                "compare": "299000",
                "cost": "248000",
                "axes": {"ram": "16", "storage": "1024"},
                "stock": 6,
                "restock": 3,
            },
            {
                "sku": "ASUS-G14-32-1TB",
                "suffix": "32 GB / 1 TB",
                "price": "325000",
                "cost": "284000",
                "axes": {"ram": "32", "storage": "1024"},
                "stock": 3,
                "threshold": 2,
            },
        ],
    },
    {
        "slug": "tuf-gaming-a15",
        "name": "Asus TUF Gaming A15",
        "brand": "asus",
        "category": "gaming-laptops",
        "kind": "laptop",
        "short": "Durable 15-inch gaming laptop with a 144Hz display.",
        "description": (
            "Military-grade durability, an RTX 4060 and a 144Hz IPS panel at a price that leaves room "
            "in the budget for a headset.\n\n"
            "Two RAM slots and a spare M.2 slot make it easy to upgrade later, and the 90 Wh battery "
            "is the largest Asus fits in a 15-inch laptop."
        ),
        "tags": ["gaming", "budget", "rtx"],
        "warranty": 12,
        "warranty_note": "1-year Asus Nepal warranty, parts and labour.",
        "year": 2025,
        "views": 6,
        "weight": 3100,
        "look": ("#1B1F2B", "#0A0C12", "#3B3F45", "#FFB020"),
        "attrs": {"panel": "IPS", "processor": "AMD Ryzen 7 7735HS"},
        "specs": [
            ("Display", "Panel", "15.6-inch FHD IPS, 144Hz, Adaptive-Sync"),
            ("Performance", "Processor", "AMD Ryzen 7 7735HS, 8 cores"),
            ("Performance", "Graphics", "NVIDIA GeForce RTX 4060 8 GB, 140 W"),
            ("Memory & Storage", "Memory", "DDR5-4800, 2 SO-DIMM slots (up to 32 GB)"),
            ("Memory & Storage", "Storage", "PCIe 4.0 NVMe SSD, spare M.2 slot"),
            ("Connectivity", "Ports", "USB-C 3.2 with DisplayPort, 2x USB-A, HDMI 2.1, RJ45"),
            ("Battery", "Capacity", "90 Wh"),
            ("Physical", "Weight", "2.2 kg"),
            ("Physical", "Durability", "MIL-STD-810H tested"),
        ],
        "photos": [
            ("Open with the setup screen", None),
            ("TUF lid in Mecha Gray", None),
        ],
        # Sells its last two units in the demo orders — deliberately out of stock.
        "variants": [
            {
                "sku": "ASUS-TUF-A15-16-512",
                "suffix": "16 GB / 512 GB",
                "price": "198000",
                "cost": "171000",
                "axes": {"ram": "16", "storage": "512"},
                "stock": 2,
            },
        ],
    },
    {
        "slug": "legion-5-pro-gen-10",
        "name": "Lenovo Legion 5 Pro Gen 10",
        "brand": "lenovo",
        "category": "gaming-laptops",
        "kind": "laptop",
        "short": "16-inch 240Hz gaming laptop with an RTX 5070.",
        "description": (
            "Legion's Coldfront cooling keeps the RTX 5070 at full power through long sessions. The "
            "16-inch WQXGA panel runs at 240Hz with 500 nits of brightness.\n\n"
            "The Legion AI Engine shifts power between CPU and GPU per game, and the TrueStrike "
            "keyboard has a full number pad and 1.5 mm of travel."
        ),
        "tags": ["gaming", "240hz", "rtx"],
        "warranty": 24,
        "warranty_note": "2-year Lenovo Premium Care, on-site in Kathmandu valley.",
        "year": 2026,
        "featured": True,
        "views": 8,
        "weight": 3500,
        "look": ("#F4E9E9", "#D7B9B9", "#2E3035", "#E2231A"),
        "attrs": {"panel": "IPS", "processor": "Intel Core Ultra 9 275HX"},
        "specs": [
            ("Display", "Panel", "16-inch WQXGA (2560 x 1600) IPS, 240Hz, 500 nits"),
            ("Display", "Colour", "100% sRGB, Dolby Vision"),
            ("Performance", "Processor", "Intel Core Ultra 9 275HX, 24 cores"),
            ("Performance", "Graphics", "NVIDIA GeForce RTX 5070 8 GB, 140 W"),
            ("Memory & Storage", "Memory", "DDR5-6400, 2 SO-DIMM slots"),
            ("Connectivity", "Ports", "Thunderbolt 5, USB-C, 3x USB-A, HDMI 2.1, RJ45"),
            ("Connectivity", "Wireless", "Wi-Fi 7, Bluetooth 5.4"),
            ("Battery", "Capacity", "80 Wh"),
            ("Physical", "Weight", "2.5 kg"),
        ],
        "photos": [
            ("Open on a desk", None),
            ("Closed, with its charger and a mouse", None),
        ],
        "variants": [
            {
                "sku": "LEN-LEGION5P-16-1TB",
                "suffix": "16 GB / 1 TB",
                "price": "245000",
                "compare": "259000",
                "cost": "214000",
                "axes": {"ram": "16", "storage": "1024"},
                "stock": 5,
                "restock": 2,
            },
            {
                "sku": "LEN-LEGION5P-32-1TB",
                "suffix": "32 GB / 1 TB",
                "price": "279000",
                "cost": "243000",
                "axes": {"ram": "32", "storage": "1024"},
                "stock": 2,
                "threshold": 2,
            },
        ],
    },
    {
        "slug": "macbook-air-13-m4",
        "name": "Apple MacBook Air 13 (M4)",
        "brand": "apple",
        "category": "laptops",
        "kind": "laptop",
        "short": "Fanless, 18-hour battery, now with 16 GB as standard.",
        "description": (
            "The M4 MacBook Air is silent under any load and lasts up to 18 hours on a charge. The "
            "13.6-inch Liquid Retina display supports two external monitors with the lid open.\n\n"
            "A 12 MP Center Stage camera keeps you framed on calls, and MagSafe charging frees both "
            "USB-C ports. Apple Intelligence runs on-device.\n\n"
            "In the box: MagSafe 3 cable and a 30 W USB-C power adapter."
        ),
        "tags": ["macbook", "student", "ultrabook", "macos"],
        "warranty": 12,
        "warranty_note": "Apple limited warranty, serviced through Microworld.",
        "year": 2025,
        "featured": True,
        "video": "https://www.youtube.com/watch?v=LXlxautmMps",
        "views": 10,
        "weight": 1900,
        "look": ("#EEF1F4", "#C9D1DA", "#C4C7CC", "#3DA5FF"),
        "attrs": {"panel": "Liquid Retina IPS", "processor": "Apple M4"},
        "specs": [
            ("Display", "Panel", "13.6-inch Liquid Retina, 2560 x 1664, 500 nits"),
            ("Performance", "Chip", "Apple M4, 10-core CPU, 8-core GPU, 16-core Neural Engine"),
            ("Memory & Storage", "Memory", "Unified memory, configured per variant"),
            ("Camera", "Webcam", "12 MP Center Stage"),
            ("Connectivity", "Ports", "2x Thunderbolt 4, MagSafe 3, 3.5 mm"),
            ("Connectivity", "Wireless", "Wi-Fi 6E, Bluetooth 5.3"),
            ("Battery", "Battery life", "Up to 18 hours video playback"),
            ("Physical", "Weight", "1.24 kg"),
            ("Physical", "Thickness", "11.3 mm"),
            ("Software", "Operating system", "macOS"),
        ],
        "photos": [
            ("Open, in Silver", None),
            ("Closed lid", None),
            ("MagSafe charging port", None),
        ],
        "variants": [
            {
                "sku": "APL-MBA13-M4-16-256",
                "suffix": "16 GB / 256 GB",
                "price": "189900",
                "compare": "199900",
                "cost": "168000",
                "axes": {"ram": "16", "storage": "256"},
                "stock": 8,
                "restock": 4,
            },
            {
                "sku": "APL-MBA13-M4-24-512",
                "suffix": "24 GB / 512 GB",
                "price": "239900",
                "cost": "212000",
                "axes": {"ram": "24", "storage": "512"},
                "stock": 4,
            },
        ],
    },
    {
        "slug": "iphone-17",
        "name": "Apple iPhone 17",
        "brand": "apple",
        "category": "smartphones",
        "kind": "phone",
        "short": "6.3-inch ProMotion display and the A19 chip.",
        "description": (
            "iPhone 17 brings the 120Hz ProMotion display to the standard model, a 48 MP Fusion "
            "camera system and all-day battery life.\n\n"
            "The Ceramic Shield 2 front is three times more scratch resistant, the 18 MP Center Stage "
            "front camera takes landscape selfies holding the phone upright, and storage now starts "
            "at 256 GB.\n\n"
            "In the box: iPhone and a USB-C cable (no charger)."
        ),
        "tags": ["iphone", "5g", "ios"],
        "warranty": 12,
        "warranty_note": "Apple limited warranty; TRC-registered handset.",
        "year": 2025,
        "featured": True,
        "video": "https://www.youtube.com/watch?v=rng_yUSwrgU",
        "views": 10,
        "weight": 420,
        "look": ("#FDF1E6", "#E8C4A2", "#1C1C1E", "#FF8A3D"),
        "specs": [
            ("Display", "Screen", "6.3-inch Super Retina XDR OLED, 120Hz ProMotion"),
            ("Display", "Brightness", "3000 nits peak outdoor"),
            ("Performance", "Chip", "A19, 6-core CPU, 5-core GPU"),
            ("Camera", "Rear", "48 MP Fusion + 48 MP Ultra Wide"),
            ("Camera", "Front", "18 MP Center Stage"),
            ("Battery", "Battery life", "Up to 30 hours video playback"),
            ("Battery", "Charging", "40 W wired, 25 W MagSafe"),
            ("Connectivity", "Network", "5G, Wi-Fi 7, Bluetooth 6"),
            ("Connectivity", "SIM", "Nano-SIM + eSIM"),
            ("Physical", "Weight", "177 g"),
            ("Physical", "Water resistance", "IP68"),
        ],
        "photos": [
            ("Front, showing the display", None),
            ("Back in Black", "APL-IP17-256-BLK"),
            ("Back in White", "APL-IP17-256-WHT"),
            ("On its box", None),
        ],
        "variants": [
            {
                "sku": "APL-IP17-256-BLK",
                "suffix": "256 GB · Black",
                "price": "164900",
                "cost": "146000",
                "axes": {"storage": "256", "colour": "Black"},
                "stock": 7,
                "restock": 5,
            },
            {
                "sku": "APL-IP17-256-WHT",
                "suffix": "256 GB · White",
                "price": "164900",
                "cost": "146000",
                "axes": {"storage": "256", "colour": "White"},
                "stock": 5,
            },
            {
                "sku": "APL-IP17-512-BLK",
                "suffix": "512 GB · Black",
                "price": "199900",
                "cost": "178000",
                "axes": {"storage": "512", "colour": "Black"},
                "stock": 2,
                "threshold": 2,
            },
        ],
    },
    {
        "slug": "galaxy-s26-ultra",
        "name": "Samsung Galaxy S26 Ultra",
        "brand": "samsung",
        "category": "smartphones",
        "kind": "phone",
        "short": "200 MP camera, built-in S Pen, seven years of updates.",
        "description": (
            "Samsung's flagship pairs a 200 MP main camera with 5x optical zoom and Galaxy AI. The "
            "titanium frame houses a 5000 mAh battery and the S Pen.\n\n"
            "Corning Gorilla Armor 2 cuts reflections on the flat 6.9-inch display, and Samsung "
            "promises seven years of Android and security updates."
        ),
        "tags": ["galaxy", "5g", "s-pen", "android"],
        "warranty": 12,
        "warranty_note": "Samsung Nepal warranty; TRC-registered handset.",
        "year": 2026,
        "views": 8,
        "weight": 480,
        "look": ("#EDEBF5", "#C3BEDB", "#4A4A52", "#8E7CFF"),
        "specs": [
            ("Display", "Screen", "6.9-inch Dynamic AMOLED 2X, QHD+, 1–120Hz"),
            ("Display", "Protection", "Corning Gorilla Armor 2"),
            ("Performance", "Chip", "Snapdragon 8 Elite for Galaxy"),
            ("Performance", "Memory", "12 GB RAM"),
            ("Camera", "Rear", "200 MP + 50 MP 5x + 10 MP 3x + 50 MP UW"),
            ("Camera", "Front", "12 MP"),
            ("Battery", "Capacity", "5000 mAh, 45 W wired, 15 W wireless"),
            ("Connectivity", "Network", "5G, Wi-Fi 7, Bluetooth 5.4, UWB"),
            ("Physical", "Weight", "218 g"),
            ("Physical", "Water resistance", "IP68"),
            ("Software", "Updates", "7 years of OS and security updates"),
        ],
        "photos": [
            ("Front, on the store display", None),
            ("Back in Titanium Grey", "SAM-S26U-256-GRY"),
            ("Unboxed", None),
            ("Titanium side frame", None),
        ],
        "variants": [
            {
                "sku": "SAM-S26U-256-GRY",
                "suffix": "256 GB · Titanium Grey",
                "price": "189999",
                "compare": "199999",
                "cost": "166000",
                "axes": {"storage": "256", "colour": "Titanium Grey"},
                "stock": 4,
            },
            {
                "sku": "SAM-S26U-256-VIO",
                "suffix": "256 GB · Titanium Violet",
                "price": "189999",
                "cost": "166000",
                "axes": {"storage": "256", "colour": "Titanium Violet"},
                "stock": 3,
                "threshold": 3,
            },
            {
                "sku": "SAM-S26U-512-GRY",
                "suffix": "512 GB · Titanium Grey",
                "price": "219999",
                "cost": "192000",
                "axes": {"storage": "512", "colour": "Titanium Grey"},
                "stock": 2,
                "threshold": 2,
            },
        ],
    },
    {
        "slug": "redmi-note-15-pro",
        "name": "Xiaomi Redmi Note 15 Pro",
        "brand": "xiaomi",
        "category": "smartphones",
        "kind": "phone",
        "short": "The best-value mid-ranger: 200 MP camera and 120Hz AMOLED.",
        "description": (
            "A 6.67-inch 120Hz AMOLED, a 200 MP camera with OIS and 45 W charging — at a price that "
            "undercuts most of its rivals.\n\n"
            "IP68 dust and water resistance, stereo speakers and an in-display fingerprint reader "
            "round out a phone that feels more expensive than it is."
        ),
        "tags": ["budget", "5g", "android"],
        "warranty": 12,
        "warranty_note": "Xiaomi Nepal warranty; charger and cable 6 months.",
        "year": 2026,
        "views": 7,
        "weight": 410,
        "look": ("#E6F3FB", "#A9CFE8", "#1F5F8B", "#46C2A5"),
        "specs": [
            ("Display", "Screen", "6.67-inch 1.5K AMOLED, 120Hz"),
            ("Performance", "Chip", "MediaTek Dimensity 7300 Ultra"),
            ("Performance", "Memory", "8 GB / 12 GB LPDDR4X"),
            ("Camera", "Rear", "200 MP with OIS + 8 MP UW + 2 MP macro"),
            ("Camera", "Front", "20 MP"),
            ("Battery", "Capacity", "5110 mAh, 45 W HyperCharge"),
            ("Connectivity", "Network", "5G dual SIM, Wi-Fi 6, NFC, IR blaster"),
            ("Physical", "Weight", "190 g"),
            ("Physical", "Water resistance", "IP68"),
            ("Software", "Operating system", "Xiaomi HyperOS 2 (Android 15)"),
        ],
        "photos": [
            ("Front, running HyperOS", None),
            ("Back in Ocean Blue", "XMI-RN15P-128-BLU"),
            ("Back in Midnight Black", "XMI-RN15P-256-BLK"),
            ("200 MP camera module", None),
        ],
        "variants": [
            # Low stock on purpose: 4 left against a threshold of 5 (one unit written off).
            {
                "sku": "XMI-RN15P-128-BLU",
                "suffix": "128 GB · Ocean Blue",
                "price": "42999",
                "cost": "36500",
                "axes": {"storage": "128", "colour": "Ocean Blue"},
                "stock": 5,
                "damage": 1,
            },
            {
                "sku": "XMI-RN15P-256-BLK",
                "suffix": "256 GB · Midnight Black",
                "price": "47999",
                "cost": "40800",
                "axes": {"storage": "256", "colour": "Midnight Black"},
                "stock": 9,
                "restock": 6,
            },
        ],
    },
    {
        "slug": "ipad-air-11-m3",
        "name": "Apple iPad Air 11 (M3)",
        "brand": "apple",
        "category": "tablets",
        "kind": "tablet",
        "short": "M3 performance in a 6.1 mm body, Apple Pencil Pro ready.",
        "description": (
            "The 11-inch iPad Air runs the M3 chip and supports Apple Pencil Pro and the Magic "
            "Keyboard — a genuine laptop alternative for students.\n\n"
            "The landscape front camera sits where it should for video calls, and Touch ID in the "
            "top button unlocks it in any orientation."
        ),
        "tags": ["ipad", "student", "ipados"],
        "warranty": 12,
        "warranty_note": "Apple limited warranty, serviced through Microworld.",
        "year": 2025,
        "views": 6,
        "weight": 900,
        "look": ("#EEF4FB", "#C4D6EA", "#9DB4CC", "#3D7BFF"),
        "specs": [
            ("Display", "Screen", "11-inch Liquid Retina, 2360 x 1640, 500 nits"),
            ("Performance", "Chip", "Apple M3, 8-core CPU, 9-core GPU"),
            ("Camera", "Rear", "12 MP Wide"),
            ("Camera", "Front", "12 MP landscape Center Stage"),
            ("Connectivity", "Port", "USB-C (USB 3, 10 Gb/s)"),
            ("Connectivity", "Accessories", "Apple Pencil Pro, Magic Keyboard for iPad Air"),
            ("Battery", "Battery life", "Up to 10 hours"),
            ("Physical", "Thickness", "6.1 mm"),
            ("Physical", "Weight", "460 g (Wi-Fi)"),
        ],
        "photos": [
            ("With the Magic Keyboard in White", None),
            ("With the Magic Keyboard in Black", None),
            ("Rear camera and volume buttons", None),
        ],
        "variants": [
            {
                "sku": "APL-IPADAIR11-128-WIFI",
                "suffix": "128 GB · Wi-Fi",
                "price": "99900",
                "cost": "87000",
                "axes": {"storage": "128", "connectivity": "Wi-Fi"},
                "stock": 5,
            },
            {
                "sku": "APL-IPADAIR11-128-CELL",
                "suffix": "128 GB · Wi-Fi + Cellular",
                "price": "124900",
                "cost": "109000",
                "axes": {"storage": "128", "connectivity": "Wi-Fi + Cellular"},
                "stock": 2,
                "threshold": 2,
            },
        ],
    },
    {
        "slug": "galaxy-tab-s10-fe",
        "name": "Samsung Galaxy Tab S10 FE",
        "brand": "samsung",
        "category": "tablets",
        "kind": "tablet",
        "status": ProductStatus.DRAFT,  # still being prepared: priced, no stock yet
        "short": "10.9-inch tablet with S Pen in the box.",
        "description": "Launching soon at Microworld. Pre-orders open once stock lands.",
        "tags": ["galaxy", "coming-soon"],
        "warranty": 12,
        "year": 2026,
        "weight": 850,
        "look": ("#EAF0F7", "#BFCBDA", "#A9B4C2", "#5B8CFF"),
        "specs": [
            ("Display", "Screen", "10.9-inch LCD, 90Hz"),
            ("Connectivity", "Accessories", "S Pen included"),
        ],
        "photos": [
            ("With the S Pen", None),
            ("Front, settings screen", None),
        ],
        "variants": [
            {
                "sku": "SAM-TABS10FE-128-WIFI",
                "suffix": "128 GB · Wi-Fi",
                "price": "64999",
                "cost": "56000",
                "axes": {"storage": "128", "connectivity": "Wi-Fi"},
                "stock": 0,
            },
        ],
    },
    {
        "slug": "sony-wh-1000xm6",
        "name": "Sony WH-1000XM6",
        "brand": "sony",
        "category": "over-ear-headphones",
        "kind": "headphones",
        "short": "Industry-leading noise cancelling, redesigned folding frame.",
        "description": (
            "Twelve microphones and the new QN3 processor make the XM6 Sony's quietest headphones yet. "
            "30 hours of battery with ANC on, and they fold flat again.\n\n"
            "Tuned with mastering engineers, they support LDAC hi-res wireless and connect to two "
            "devices at once. Three minutes of charging gives three hours of playback.\n\n"
            "In the box: headphones, a magnetic carry case, a USB-C cable and a 3.5 mm audio cable."
        ),
        "tags": ["anc", "travel", "wireless", "hi-res"],
        "warranty": 12,
        "warranty_note": "Sony Nepal warranty; ear pads are not covered.",
        "year": 2025,
        "featured": True,
        "video": "https://www.youtube.com/watch?v=IrHNqd0poGM",
        "views": 8,
        "weight": 650,
        "look": ("#2B2F3A", "#10131A", "#2A2A2E", "#E0B25C"),
        "attrs": {"noise_cancelling": "true"},
        "specs": [
            ("Audio", "Driver", "30 mm carbon fibre"),
            ("Audio", "Noise cancelling", "Adaptive, QN3 processor, 12 microphones"),
            ("Audio", "Codecs", "LDAC, AAC, SBC, LC3"),
            ("Battery", "Battery life", "30 h (ANC on), 40 h (ANC off)"),
            ("Battery", "Quick charge", "3 min for 3 h"),
            ("Connectivity", "Bluetooth", "5.3, multipoint (2 devices)"),
            ("Connectivity", "Wired", "3.5 mm, USB-C audio"),
            ("Physical", "Weight", "254 g"),
            ("Physical", "Design", "Folding, magnetic carry case"),
        ],
        "photos": [
            ("Flat, ear cups up", None),
            ("In Black", "SONY-WH1000XM6-BLK"),
            ("In Platinum Silver, on a stand", "SONY-WH1000XM6-SLV"),
            ("Folded in the carry case", None),
        ],
        "variants": [
            {
                "sku": "SONY-WH1000XM6-BLK",
                "suffix": "Black",
                "price": "64990",
                "cost": "55000",
                "axes": {"colour": "Black"},
                "stock": 6,
                "restock": 4,
            },
            {
                "sku": "SONY-WH1000XM6-SLV",
                "suffix": "Platinum Silver",
                "price": "64990",
                "cost": "55000",
                "axes": {"colour": "Platinum Silver"},
                "stock": 3,
                "threshold": 3,
            },
        ],
    },
    {
        "slug": "sony-wh-1000xm5",
        "name": "Sony WH-1000XM5",
        "brand": "sony",
        "category": "over-ear-headphones",
        "kind": "headphones",
        "status": ProductStatus.ARCHIVED,  # superseded by the XM6
        "short": "The previous-generation flagship noise-cancelling headphones.",
        "description": "Replaced by the WH-1000XM6.",
        "tags": ["anc", "wireless"],
        "warranty": 12,
        "year": 2022,
        "weight": 620,
        "look": ("#2E3440", "#151922", "#1E1E22", "#9AA5B1"),
        "attrs": {"noise_cancelling": "true"},
        "specs": [("Battery", "Battery life", "30 h (ANC on)")],
        "photos": [("In the carry case", None)],
        "variants": [
            {
                "sku": "SONY-WH1000XM5-BLK",
                "suffix": "Black",
                "price": "49990",
                "cost": "42000",
                "axes": {"colour": "Black"},
                "stock": 1,
            },
        ],
    },
    {
        "slug": "sony-wf-1000xm5",
        "name": "Sony WF-1000XM5",
        "brand": "sony",
        "category": "wireless-earbuds",
        "kind": "earbuds",
        "short": "The smallest, quietest Sony earbuds yet.",
        "description": (
            "Dynamic Driver X and dual processors deliver class-leading noise cancelling in an earbud "
            "25% smaller than the XM4. Eight hours per charge, 24 with the case.\n\n"
            "Foam tips in four sizes seal out the city, and bone-conduction sensors keep your voice "
            "clear on calls."
        ),
        "tags": ["anc", "wireless", "earbuds"],
        "warranty": 12,
        "warranty_note": "Sony Nepal warranty; ear tips are not covered.",
        "year": 2023,
        "views": 6,
        "weight": 280,
        "look": ("#E8F6F2", "#B6DDD2", "#F2F2F2", "#46C2A5"),
        "attrs": {"noise_cancelling": "true"},
        "specs": [
            ("Audio", "Driver", "8.4 mm Dynamic Driver X"),
            ("Audio", "Noise cancelling", "Integrated Processor V2 + QN2e"),
            ("Audio", "Codecs", "LDAC, AAC, SBC, LC3"),
            ("Battery", "Battery life", "8 h + 16 h (case)"),
            ("Battery", "Charging", "USB-C, Qi wireless"),
            ("Connectivity", "Bluetooth", "5.3, multipoint"),
            ("Physical", "Earbud weight", "5.9 g each"),
            ("Physical", "Water resistance", "IPX4"),
        ],
        "photos": [("In Platinum Silver, case open", "SONY-WF1000XM5-SLV")],
        "variants": [
            {
                "sku": "SONY-WF1000XM5-BLK",
                "suffix": "Black",
                "price": "34990",
                "compare": "37990",
                "cost": "29500",
                "axes": {"colour": "Black"},
                "stock": 8,
            },
            {
                "sku": "SONY-WF1000XM5-SLV",
                "suffix": "Platinum Silver",
                "price": "34990",
                "cost": "29500",
                "axes": {"colour": "Platinum Silver"},
                "stock": 4,
            },
        ],
    },
    {
        "slug": "lg-ultragear-27gs95qe",
        "name": "LG UltraGear 27GS95QE",
        "brand": "lg",
        "category": "monitors",
        "kind": "monitor",
        "short": "27-inch 240Hz OLED gaming monitor, 0.03 ms response.",
        "description": (
            "LG's WOLED panel delivers true blacks, a 0.03 ms response time and 240Hz at 1440p. "
            "DisplayHDR True Black 400 certified.\n\n"
            "An anti-glare, low-reflection coating keeps it usable in a bright room, and the stand "
            "tilts, swivels and adjusts for height."
        ),
        "tags": ["gaming", "oled", "240hz"],
        "warranty": 24,
        "warranty_note": "2-year LG warranty, including OLED burn-in.",
        "year": 2024,
        "views": 5,
        "weight": 8200,
        "look": ("#1B1F2B", "#0A0C12", "#23252B", "#FF4D6D"),
        "attrs": {"screen_size": "27", "refresh_rate": "240", "panel": "OLED"},
        "specs": [
            ("Display", "Panel", "27-inch QHD (2560 x 1440) WOLED, 240Hz"),
            ("Display", "Response time", "0.03 ms (GtG)"),
            ("Display", "HDR", "VESA DisplayHDR True Black 400"),
            ("Display", "Colour", "98.5% DCI-P3"),
            ("Connectivity", "Ports", "2x HDMI 2.1, DisplayPort 1.4, USB hub, 3.5 mm"),
            ("Features", "Sync", "G-Sync compatible, FreeSync Premium Pro"),
            ("Physical", "Stand", "Height, tilt, swivel; VESA 100"),
        ],
        "photos": [
            ("On a gaming desk", None),
            ("Set up for play", None),
        ],
        "variants": [
            {
                "sku": "LG-27GS95QE",
                "suffix": "",
                "price": "119000",
                "cost": "101000",
                "stock": 3,
                "threshold": 2,
            },
        ],
    },
    {
        "slug": "dell-ultrasharp-u2724d",
        "name": "Dell UltraSharp U2724D",
        "brand": "dell",
        "category": "monitors",
        "kind": "monitor",
        "short": "27-inch QHD IPS Black office monitor with 120Hz.",
        "description": (
            "IPS Black technology doubles the contrast of standard IPS; 120Hz makes everyday scrolling "
            "smooth. Fully adjustable stand included.\n\n"
            "ComfortView Plus cuts blue light in hardware without tinting the picture, and a built-in "
            "USB hub turns it into a desk dock."
        ),
        "tags": ["office", "ips", "qhd"],
        "warranty": 36,
        "warranty_note": "3-year Dell advanced exchange.",
        "year": 2024,
        "views": 4,
        "weight": 9500,
        "look": ("#EEF2F6", "#C2CCD8", "#2F3238", "#2F80ED"),
        "attrs": {"screen_size": "27", "refresh_rate": "120", "panel": "IPS Black"},
        "specs": [
            ("Display", "Panel", "27-inch QHD IPS Black, 120Hz"),
            ("Display", "Contrast", "2000:1"),
            ("Display", "Colour", "100% sRGB, 98% DCI-P3, factory calibrated"),
            ("Connectivity", "Ports", "HDMI, DisplayPort in/out, USB-C hub"),
            ("Features", "Eye comfort", "ComfortView Plus, TÜV 4-star"),
            ("Physical", "Stand", "Height, tilt, swivel, pivot"),
        ],
        "photos": [
            ("On its stand", None),
            ("On a desk beside a laptop", None),
        ],
        "variants": [
            {
                "sku": "DELL-U2724D",
                "suffix": "",
                "price": "72000",
                "compare": "78000",
                "cost": "61000",
                "stock": 6,
                "correction": 1,
            },
        ],
    },
    {
        "slug": "keychron-k2-pro",
        "name": "Keychron K2 Pro",
        "brand": "keychron",
        "category": "keyboards",
        "kind": "keyboard",
        "short": "75% wireless mechanical keyboard, hot-swappable, QMK/VIA.",
        "description": (
            "A compact 84-key layout with Bluetooth and wired modes, hot-swappable switches and full "
            "QMK/VIA remapping. Mac and Windows keycaps included.\n\n"
            "Double-shot PBT keycaps, a gasket-style mount and sound-dampening foam make it a "
            "quiet, solid typist out of the box."
        ),
        "tags": ["mechanical", "wireless", "hot-swap"],
        "warranty": 12,
        "warranty_note": "1-year warranty; switches are user-replaceable.",
        "year": 2023,
        "views": 5,
        "weight": 1300,
        "look": ("#F5F2EA", "#D9CFB8", "#3A3F47", "#F2C94C"),
        "attrs": {"layout": "75% ANSI"},
        "specs": [
            ("Keyboard", "Layout", "75%, 84 keys, ANSI"),
            ("Keyboard", "Switches", "Keychron K Pro, hot-swappable (3 and 5 pin)"),
            ("Keyboard", "Keycaps", "Double-shot PBT, OSA profile"),
            ("Keyboard", "Programming", "QMK / VIA"),
            ("Connectivity", "Modes", "Bluetooth 5.1 (3 devices), USB-C wired"),
            ("Battery", "Capacity", "4000 mAh"),
            ("Physical", "Weight", "794 g"),
        ],
        "photos": [
            ("From above", None),
            ("On a desk", None),
            ("Keycap close-up", None),
        ],
        "variants": [
            {
                "sku": "KEY-K2PRO-RED",
                "suffix": "Red switches",
                "price": "15500",
                "compare": "16900",
                "cost": "12400",
                "axes": {"switch": "Red"},
                "stock": 10,
            },
            {
                "sku": "KEY-K2PRO-BRN",
                "suffix": "Brown switches",
                "price": "15500",
                "cost": "12400",
                "axes": {"switch": "Brown"},
                "stock": 7,
            },
            # Discontinued by the supplier: kept for order history, hidden from the storefront.
            {
                "sku": "KEY-K2PRO-BLU",
                "suffix": "Blue switches",
                "price": "15500",
                "cost": "12400",
                "axes": {"switch": "Blue"},
                "stock": 0,
                "active": False,
            },
        ],
    },
    {
        "slug": "logitech-mx-master-3s",
        "name": "Logitech MX Master 3S",
        "brand": "logitech",
        "category": "mice",
        "kind": "mouse",
        "short": "Quiet-click productivity mouse with an 8K DPI sensor.",
        "description": (
            "MagSpeed scrolling, quiet clicks and an 8000 DPI sensor that tracks on glass. Pairs with "
            "three devices and switches between them at a button press.\n\n"
            "The thumb wheel scrolls sideways through timelines and spreadsheets, and Logi Options+ "
            "sets per-app shortcuts. A minute of charging lasts three hours."
        ),
        "tags": ["productivity", "wireless"],
        "warranty": 12,
        "warranty_note": "1-year Logitech warranty.",
        "year": 2022,
        "video": "https://www.youtube.com/watch?v=9Kcope1zLWc",
        "views": 6,
        "weight": 300,
        "look": ("#EAF2F8", "#BCD2E2", "#4A4F57", "#56CCF2"),
        "attrs": {"connectivity": "Bluetooth + Bolt receiver"},
        "specs": [
            ("Sensor", "DPI", "200–8000"),
            ("Sensor", "Tracking", "Darkfield, works on glass"),
            ("Buttons", "Count", "7, quiet clicks"),
            ("Buttons", "Scroll", "MagSpeed electromagnetic wheel + thumb wheel"),
            ("Battery", "Battery life", "Up to 70 days, USB-C fast charge"),
            ("Connectivity", "Pairing", "3 devices, Bluetooth + Logi Bolt"),
            ("Physical", "Weight", "141 g"),
        ],
        "photos": [
            ("Side view", None),
            ("In Graphite", "LOGI-MXM3S-GRA"),
            ("MagSpeed scroll wheel", None),
            ("Underside", None),
        ],
        "variants": [
            {
                "sku": "LOGI-MXM3S-GRA",
                "suffix": "Graphite",
                "price": "13500",
                "cost": "10900",
                "axes": {"colour": "Graphite"},
                "stock": 12,
                "restock": 6,
            },
            {
                "sku": "LOGI-MXM3S-PGR",
                "suffix": "Pale Grey",
                "price": "13500",
                "cost": "10900",
                "axes": {"colour": "Pale Grey"},
                "stock": 5,
            },
        ],
    },
    {
        "slug": "dell-xps-13-9350",
        "name": "Dell XPS 13 (9350)",
        "brand": "dell",
        "category": "laptops",
        "kind": "laptop",
        "short": "13.4-inch premium ultrabook with Intel Lunar Lake and all-day battery.",
        "description": (
            "Intel's Core Ultra 200V chips put the XPS 13 among the longest-lasting Windows laptops, "
            "with Copilot+ AI features running on the 48 TOPS NPU.\n\n"
            "The CNC-machined aluminium body weighs 1.2 kg, the edge-to-edge keyboard has a haptic "
            "glass touchpad, and the 13.4-inch panel is available as OLED."
        ),
        "tags": ["ultrabook", "copilot-plus", "business"],
        "warranty": 12,
        "warranty_note": "1-year Dell Premium Support with accidental damage cover.",
        "year": 2024,
        "views": 5,
        "weight": 1900,
        "look": ("#EEF1F4", "#C9D1DA", "#B8BCC2", "#2F80ED"),
        "attrs": {"panel": "OLED", "processor": "Intel Core Ultra 7 258V"},
        "specs": [
            ("Display", "Panel", "13.4-inch 3K OLED touch, 120Hz"),
            ("Performance", "Processor", "Intel Core Ultra 7 258V, 8 cores"),
            ("Performance", "Graphics", "Intel Arc 140V"),
            ("Performance", "NPU", "48 TOPS"),
            ("Memory & Storage", "Memory", "LPDDR5X-8533, on package"),
            ("Connectivity", "Ports", "2x Thunderbolt 4"),
            ("Connectivity", "Wireless", "Wi-Fi 7, Bluetooth 5.4"),
            ("Battery", "Capacity", "55 Wh"),
            ("Physical", "Weight", "1.2 kg"),
            ("Software", "Operating system", "Windows 11 Home"),
        ],
        "photos": [
            ("Open, front view", None),
            ("Open at an angle", None),
            ("Closed lids", None),
        ],
        "variants": [
            {
                "sku": "DELL-XPS13-9350-16-512",
                "suffix": "16 GB / 512 GB",
                "price": "219000",
                "cost": "189000",
                "axes": {"ram": "16", "storage": "512"},
                "stock": 4,
            },
            {
                "sku": "DELL-XPS13-9350-32-1TB",
                "suffix": "32 GB / 1 TB",
                "price": "259000",
                "cost": "224000",
                "axes": {"ram": "32", "storage": "1024"},
                "stock": 2,
                "threshold": 2,
            },
        ],
    },
    {
        "slug": "thinkpad-x1-carbon-gen-13",
        "name": "Lenovo ThinkPad X1 Carbon Gen 13",
        "brand": "lenovo",
        "category": "laptops",
        "kind": "laptop",
        "short": "The lightest X1 Carbon yet — 986 g, OLED, and a full ThinkPad keyboard.",
        "description": (
            "Under a kilogram with a 2.8K OLED panel, a 57 Wh battery and the TrackPoint business "
            "users swear by.\n\n"
            "The carbon-fibre and magnesium chassis passes 12 MIL-STD tests, the 5 MP camera has an "
            "IR sensor for Windows Hello, and the keyboard is spill-resistant.\n\n"
            "Ships with a 65 W USB-C charger."
        ),
        "tags": ["business", "ultrabook", "thinkpad"],
        "warranty": 36,
        "warranty_note": "3-year Lenovo Premier Support, on-site.",
        "year": 2025,
        "featured": True,
        "views": 5,
        "weight": 1700,
        "look": ("#2A2C30", "#111214", "#1E1F22", "#E2231A"),
        "attrs": {"panel": "OLED", "processor": "Intel Core Ultra 7 268V"},
        "specs": [
            ("Display", "Panel", "14-inch 2.8K OLED, 120Hz, 400 nits"),
            ("Performance", "Processor", "Intel Core Ultra 7 268V, vPro"),
            ("Performance", "Graphics", "Intel Arc 140V"),
            ("Memory & Storage", "Memory", "LPDDR5X-8533, on package"),
            ("Camera", "Webcam", "5 MP + IR, privacy shutter"),
            ("Connectivity", "Ports", "2x Thunderbolt 4, 2x USB-A, HDMI 2.1"),
            ("Connectivity", "Wireless", "Wi-Fi 7, Bluetooth 5.4"),
            ("Battery", "Capacity", "57 Wh, Rapid Charge"),
            ("Physical", "Weight", "986 g"),
            ("Physical", "Durability", "MIL-STD-810H, spill-resistant keyboard"),
            ("Software", "Operating system", "Windows 11 Pro"),
        ],
        "photos": [
            ("Open at an angle", None),
            ("Front view", None),
            ("Keyboard and TrackPoint", None),
            ("Closed lid", None),
        ],
        "variants": [
            {
                "sku": "LEN-X1C13-16-512",
                "suffix": "16 GB / 512 GB",
                "price": "289000",
                "cost": "251000",
                "axes": {"ram": "16", "storage": "512"},
                "stock": 3,
                "threshold": 2,
            },
            {
                "sku": "LEN-X1C13-32-1TB",
                "suffix": "32 GB / 1 TB",
                "price": "335000",
                "compare": "349000",
                "cost": "291000",
                "axes": {"ram": "32", "storage": "1024"},
                "stock": 2,
                "threshold": 2,
            },
        ],
    },
    {
        "slug": "galaxy-a56",
        "name": "Samsung Galaxy A56 5G",
        "brand": "samsung",
        "category": "smartphones",
        "kind": "phone",
        "short": "Mid-range Galaxy with a 6.7-inch AMOLED and six years of updates.",
        "description": (
            "A 120Hz Super AMOLED panel, a 50 MP OIS camera and 45 W charging in a slim metal frame. "
            "Awesome Intelligence brings Circle to Search and AI photo editing.\n\n"
            "Samsung promises six generations of Android updates — rare at this price."
        ),
        "tags": ["galaxy", "5g", "android", "mid-range"],
        "warranty": 12,
        "warranty_note": "Samsung Nepal warranty; TRC-registered handset.",
        "year": 2025,
        "views": 7,
        "weight": 400,
        "look": ("#F1F3F5", "#D5DADF", "#DADDE0", "#5B8CFF"),
        "specs": [
            ("Display", "Screen", "6.7-inch FHD+ Super AMOLED, 120Hz, 1200 nits"),
            ("Performance", "Chip", "Exynos 1580"),
            ("Performance", "Memory", "8 GB RAM"),
            ("Camera", "Rear", "50 MP OIS + 12 MP UW + 5 MP macro"),
            ("Camera", "Front", "12 MP"),
            ("Battery", "Capacity", "5000 mAh, 45 W"),
            ("Connectivity", "Network", "5G dual SIM, Wi-Fi 6E, NFC"),
            ("Physical", "Weight", "198 g"),
            ("Physical", "Water resistance", "IP67"),
            ("Software", "Updates", "6 years of OS and security updates"),
        ],
        "photos": [
            ("Front, on the store display", None),
            ("Back in Awesome Lightgray", "SAM-A56-128-LGY"),
            ("Back, flat", None),
            ("Triple camera", None),
        ],
        "variants": [
            {
                "sku": "SAM-A56-128-LGY",
                "suffix": "128 GB · Awesome Lightgray",
                "price": "54999",
                "compare": "59999",
                "cost": "47000",
                "axes": {"storage": "128", "colour": "Awesome Lightgray"},
                "stock": 9,
                "restock": 5,
            },
            {
                "sku": "SAM-A56-256-LGY",
                "suffix": "256 GB · Awesome Lightgray",
                "price": "62999",
                "cost": "54000",
                "axes": {"storage": "256", "colour": "Awesome Lightgray"},
                "stock": 4,
            },
            {
                "sku": "SAM-A56-256-GPH",
                "suffix": "256 GB · Awesome Graphite",
                "price": "62999",
                "cost": "54000",
                "axes": {"storage": "256", "colour": "Awesome Graphite"},
                "stock": 6,
                "correction": -1,
            },
        ],
    },
    {
        "slug": "airpods-pro-3",
        "name": "Apple AirPods Pro 3",
        "brand": "apple",
        "category": "wireless-earbuds",
        "kind": "earbuds",
        "short": "Apple's best noise cancelling, heart-rate sensing and live translation.",
        "description": (
            "AirPods Pro 3 double the noise cancelling of the previous generation, with a new "
            "foam-infused tip that seals better and five sizes in the box.\n\n"
            "Built-in heart-rate sensing tracks workouts without a watch, Live Translation works "
            "between iPhone conversations, and battery life is up to 8 hours with ANC on.\n\n"
            "The USB-C case has a speaker for Find My and charges on MagSafe or Apple Watch chargers."
        ),
        "tags": ["anc", "earbuds", "wireless", "ios"],
        "warranty": 12,
        "warranty_note": "Apple limited warranty, serviced through Microworld.",
        "year": 2025,
        "featured": True,
        "video": "https://www.youtube.com/watch?v=teo0166zE-s",
        "views": 9,
        "weight": 250,
        "look": ("#F4F6F8", "#D9DEE3", "#F2F1EC", "#3DA5FF"),
        "attrs": {"noise_cancelling": "true"},
        "specs": [
            ("Audio", "Noise cancelling", "Active, up to 2x AirPods Pro 2"),
            ("Audio", "Features", "Adaptive Audio, Transparency, Spatial Audio"),
            ("Health", "Sensors", "Heart-rate sensing"),
            ("Battery", "Battery life", "8 h (ANC on), 24 h with case"),
            ("Battery", "Charging", "USB-C, MagSafe, Qi2"),
            ("Connectivity", "Chip", "Apple H2"),
            ("Physical", "Water resistance", "IP57 (earbuds and case)"),
            ("Physical", "In the box", "XXS, XS, S, M, L ear tips; USB-C cable"),
        ],
        "photos": [
            ("Case open", None),
            ("Earbuds", None),
            ("In the box", None),
            ("Earbuds beside the case", None),
        ],
        "variants": [
            {
                "sku": "APL-AIRPODSPRO3",
                "suffix": "White",
                "price": "39900",
                "cost": "34500",
                "axes": {"colour": "White"},
                "stock": 14,
                "restock": 10,
                "threshold": 6,
            },
        ],
    },
    {
        "slug": "apple-studio-display",
        "name": "Apple Studio Display",
        "brand": "apple",
        "category": "monitors",
        "kind": "monitor",
        "short": "27-inch 5K Retina display with a 12 MP camera and six speakers.",
        "description": (
            "Five million pixels at 600 nits, P3 wide colour and True Tone make the Studio Display "
            "the natural partner for a Mac.\n\n"
            "A 12 MP Ultra Wide camera with Center Stage, studio-quality microphones and a six-speaker "
            "sound system replace a desk full of accessories. One Thunderbolt cable charges a laptop "
            "at 96 W."
        ),
        "tags": ["5k", "mac", "creative"],
        "warranty": 12,
        "warranty_note": "Apple limited warranty, serviced through Microworld.",
        "year": 2022,
        "views": 4,
        "weight": 9800,
        "look": ("#EEF1F4", "#C9D1DA", "#C4C7CC", "#7C5CFF"),
        "attrs": {"screen_size": "27", "refresh_rate": "60", "panel": "IPS"},
        "specs": [
            ("Display", "Panel", "27-inch 5K Retina (5120 x 2880) IPS, 60Hz"),
            ("Display", "Brightness", "600 nits, P3 wide colour, True Tone"),
            ("Camera", "Webcam", "12 MP Ultra Wide, Center Stage"),
            ("Audio", "Speakers", "Six speakers with force-cancelling woofers"),
            ("Audio", "Microphones", "Three-mic array"),
            ("Connectivity", "Ports", "Thunderbolt 3 (96 W charging), 3x USB-C"),
            ("Physical", "Stand", "Tilt-adjustable"),
        ],
        "photos": [
            ("On a desk with a Mac Studio", None),
            ("Front view", None),
        ],
        "variants": [
            {
                "sku": "APL-STUDIODISPLAY-STD",
                "suffix": "Standard glass · Tilt-adjustable stand",
                "price": "229900",
                "cost": "201000",
                "stock": 2,
                "threshold": 1,
            },
        ],
    },
    {
        "slug": "logitech-g-pro-x-superlight-2",
        "name": "Logitech G Pro X Superlight 2",
        "brand": "logitech",
        "category": "mice",
        "kind": "mouse",
        "short": "60 g wireless esports mouse with a 32K HERO 2 sensor.",
        "description": (
            "The mouse most esports pros use, made lighter: 60 g, LIGHTFORCE hybrid switches and a "
            "HERO 2 sensor tracking to 32,000 DPI with an 8 kHz polling option.\n\n"
            "Ninety-five hours of battery per charge, and a USB-C port that also takes the optional "
            "POWERPLAY wireless charging mat."
        ),
        "tags": ["gaming", "esports", "wireless"],
        "warranty": 24,
        "warranty_note": "2-year Logitech G warranty.",
        "year": 2023,
        "views": 5,
        "weight": 250,
        "look": ("#2A1E2C", "#120C13", "#E0307A", "#E0307A"),
        "attrs": {"connectivity": "Lightspeed wireless"},
        "specs": [
            ("Sensor", "Sensor", "HERO 2, 100–32,000 DPI"),
            ("Sensor", "Polling rate", "Up to 8 kHz"),
            ("Buttons", "Switches", "LIGHTFORCE hybrid optical-mechanical"),
            ("Battery", "Battery life", "Up to 95 hours"),
            ("Connectivity", "Wireless", "Lightspeed 2.4 GHz"),
            ("Physical", "Weight", "60 g"),
        ],
        "photos": [("In Magenta", "LOGI-GPXSL2-MAG")],
        "variants": [
            {
                "sku": "LOGI-GPXSL2-BLK",
                "suffix": "Black",
                "price": "21500",
                "cost": "17800",
                "axes": {"colour": "Black"},
                "stock": 6,
            },
            {
                "sku": "LOGI-GPXSL2-WHT",
                "suffix": "White",
                "price": "21500",
                "cost": "17800",
                "axes": {"colour": "White"},
                "stock": 4,
            },
            {
                "sku": "LOGI-GPXSL2-MAG",
                "suffix": "Magenta",
                "price": "21500",
                "compare": "23500",
                "cost": "17800",
                "axes": {"colour": "Magenta"},
                "stock": 3,
                "threshold": 3,
            },
        ],
    },
]

# (from slug, to slug, relation)
RELATED: list[tuple[str, str, str]] = [
    ("zephyrus-g14-2026", "legion-5-pro-gen-10", "similar"),
    ("legion-5-pro-gen-10", "zephyrus-g14-2026", "similar"),
    ("tuf-gaming-a15", "legion-5-pro-gen-10", "similar"),
    ("zephyrus-g14-2026", "logitech-mx-master-3s", "accessory"),
    ("zephyrus-g14-2026", "logitech-g-pro-x-superlight-2", "accessory"),
    ("legion-5-pro-gen-10", "logitech-g-pro-x-superlight-2", "accessory"),
    ("macbook-air-13-m4", "logitech-mx-master-3s", "accessory"),
    ("macbook-air-13-m4", "sony-wf-1000xm5", "accessory"),
    ("macbook-air-13-m4", "apple-studio-display", "accessory"),
    ("macbook-air-13-m4", "dell-xps-13-9350", "similar"),
    ("dell-xps-13-9350", "thinkpad-x1-carbon-gen-13", "similar"),
    ("thinkpad-x1-carbon-gen-13", "dell-xps-13-9350", "similar"),
    ("thinkpad-x1-carbon-gen-13", "dell-ultrasharp-u2724d", "accessory"),
    ("iphone-17", "sony-wf-1000xm5", "accessory"),
    ("iphone-17", "airpods-pro-3", "accessory"),
    ("iphone-17", "galaxy-s26-ultra", "similar"),
    ("galaxy-s26-ultra", "iphone-17", "similar"),
    ("redmi-note-15-pro", "galaxy-s26-ultra", "similar"),
    ("redmi-note-15-pro", "galaxy-a56", "similar"),
    ("galaxy-a56", "redmi-note-15-pro", "similar"),
    ("sony-wh-1000xm6", "sony-wf-1000xm5", "similar"),
    ("airpods-pro-3", "sony-wf-1000xm5", "similar"),
    ("sony-wf-1000xm5", "airpods-pro-3", "similar"),
    ("lg-ultragear-27gs95qe", "keychron-k2-pro", "accessory"),
    ("lg-ultragear-27gs95qe", "logitech-g-pro-x-superlight-2", "accessory"),
    ("dell-ultrasharp-u2724d", "logitech-mx-master-3s", "accessory"),
    ("apple-studio-display", "dell-ultrasharp-u2724d", "similar"),
]

# Products an earlier, smaller revision of this seed created. Not re-seeded, but
# removed by --remove so an old demo database cleans up fully.
LEGACY_PRODUCT_SLUGS = ("proart-studiobook-16",)


def ean13(sku: str) -> str:
    """A stable, check-digit-valid EAN-13 for a demo SKU, in the GS1 in-store range (prefix 2)."""
    body = "20" + str(int(hashlib.sha256(sku.encode()).hexdigest(), 16))[:10]
    total = sum(int(digit) * (3 if index % 2 else 1) for index, digit in enumerate(body))
    return body + str((10 - total % 10) % 10)


def _try_delete(instance: Model) -> bool:
    """Delete in a savepoint; False (and nothing changed) if another row still PROTECTs it."""
    try:
        with transaction.atomic():
            instance.delete()
    except ProtectedError:
        return False
    return True


def _asset(*parts: str) -> ContentFile | None:
    """A demo photo from ``inventory/demo_assets/`` as an upload, or None when the file is absent."""
    path = ASSETS.joinpath(*parts)
    if not path.is_file():
        return None
    return ContentFile(path.read_bytes(), name=f"{DEMO_FILE_PREFIX}{path.name}")


def _seo_title(name: str) -> str:
    title = f"{name} Price in Nepal | Microworld"
    return title if len(title) <= 70 else f"{name} | Microworld"[:70]


def _seo_description(text: str, suffix: str = " Genuine stock with warranty, delivered across Nepal.") -> str:
    return text + suffix if len(text + suffix) <= 160 else text[:160]


class Command(BaseCommand):
    help = (
        "Seed the demo catalogue — 5 departments, 10 categories with landing photos, 10 brands with logos, "
        "7 product types with typed attributes and colour swatches, 22 products (20 published, 1 draft, "
        "1 archived) with variants, barcodes, sale prices, specs, real photos, videos, a backdated stock "
        "ledger, 30 days of view counts, and related links — or remove it with --remove. "
        "Development-only; idempotent."
    )

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("--remove", action="store_true", help="Delete the seeded catalogue.")

    @transaction.atomic
    def handle(self, *args: Any, **options: Any) -> None:
        require_development("seed_demo_catalogue")
        if options["remove"]:
            self._remove()
            return
        self.actor = get_user_by_username("demo.inventory") or get_first_active_staff_account()
        if self.actor is None:
            raise CommandError("No active staff account. Run seed_demo_staff (or bootstrap_superadmin) first.")
        self._seed_taxonomy()
        created = [
            self._seed_product(spec) for spec in PRODUCTS if not Product.objects.filter(slug=spec["slug"]).exists()
        ]
        links = self._seed_related()
        views = self._seed_views()
        self.stdout.write(
            f"  catalogue: {len(created)} product(s) created ({len(PRODUCTS)} total), {links} related link(s), "
            f"{views} daily view count(s)."
        )

    # -- taxonomy -----------------------------------------------------------

    def _seed_taxonomy(self) -> None:
        self.departments: dict[str, Department] = {}
        for order, (slug, name, description) in enumerate(DEPARTMENTS, start=1):
            self.departments[slug] = Department.objects.filter(slug=slug).first() or services.create_taxonomy_record(
                actor=self.actor,
                model=Department,
                entity_type="department",
                name=name,
                slug=slug,
                description=description,
                display_order=order,
            )

        self.types: dict[str, ProductType] = {}
        self.attributes: dict[tuple[str, str], Attribute] = {}
        for type_name, attributes in PRODUCT_TYPES.items():
            description = PRODUCT_TYPE_DESCRIPTIONS[type_name]
            product_type = ProductType.objects.filter(name=type_name).first()
            if product_type is None:
                product_type = services.create_taxonomy_record(
                    actor=self.actor,
                    model=ProductType,
                    entity_type="product_type",
                    name=type_name,
                    description=description,
                )
            elif not product_type.description:
                services.update_taxonomy_record(
                    actor=self.actor, instance=product_type, entity_type="product_type", description=description
                )
            self.types[type_name] = product_type
            for order, (code, name, value_type, unit, is_axis, is_filterable) in enumerate(attributes, start=1):
                display = AttributeDisplay.SWATCH if code in SWATCH_ATTRIBUTE_CODES else AttributeDisplay.TEXT
                attribute = Attribute.objects.filter(product_type=product_type, code=code).first()
                if attribute is None:
                    attribute = services.create_taxonomy_record(
                        actor=self.actor,
                        model=Attribute,
                        entity_type="attribute",
                        product_type=product_type,
                        code=code,
                        name=name,
                        value_type=value_type,
                        unit=unit,
                        is_variant_axis=is_axis,
                        is_filterable=is_filterable,
                        display_as=display,
                        display_order=order,
                    )
                elif attribute.display_as != display and display == AttributeDisplay.SWATCH:
                    services.update_taxonomy_record(
                        actor=self.actor, instance=attribute, entity_type="attribute", display_as=display
                    )
                self.attributes[(type_name, code)] = attribute
                if display == AttributeDisplay.SWATCH:
                    for value in attribute.values.filter(swatch_hex=""):
                        if value.value_text in SWATCHES:
                            services.update_attribute_value(
                                actor=self.actor, value=value, swatch_hex=SWATCHES[value.value_text]
                            )

        self.categories: dict[str, Category] = {}
        for slug, name, department, parent, type_name, order, description in CATEGORIES:
            content = {
                "description": description,
                "meta_title": _seo_title(name),
                "meta_description": _seo_description(description),
            }
            category = Category.objects.filter(slug=slug).first()
            if category is None:
                category = services.create_category(
                    actor=self.actor,
                    department=self.departments[department],
                    parent=self.categories[parent] if parent else None,
                    product_type=self.types[type_name] if type_name else None,
                    name=name,
                    slug=slug,
                    display_order=order,
                    image=_asset("categories", f"{slug}.jpg"),
                    **content,
                )
            else:
                blanks = {field: value for field, value in content.items() if not getattr(category, field)}
                if not category.image and (image := _asset("categories", f"{slug}.jpg")) is not None:
                    blanks["image"] = image
                if blanks:
                    services.update_category(actor=self.actor, category=category, **blanks)
            self.categories[slug] = category

        self.brands: dict[str, Brand] = {}
        for slug, name, colour, description in BRANDS:
            content = {
                "meta_title": f"{name} in Nepal — Official Products | Microworld"[:70],
                "meta_description": _seo_description(f"Shop {name} at Microworld. {description}"),
            }
            brand = Brand.objects.filter(slug=slug).first()
            if brand is None:
                brand = services.create_taxonomy_record(
                    actor=self.actor,
                    model=Brand,
                    entity_type="brand",
                    name=name,
                    slug=slug,
                    description=description,
                    logo=render_logo(text=name, background=colour, name=f"brand-{slug}"),
                    **content,
                )
            else:
                blanks = {field: value for field, value in content.items() if not getattr(brand, field)}
                if not brand.logo:
                    blanks["logo"] = render_logo(text=name, background=colour, name=f"brand-{slug}")
                if blanks:
                    services.update_taxonomy_record(actor=self.actor, instance=brand, entity_type="brand", **blanks)
            self.brands[slug] = brand

    def _value(self, type_name: str, code: str, text: str) -> AttributeValue:
        attribute = self.attributes[(type_name, code)]
        existing = AttributeValue.objects.filter(attribute=attribute, value_text=text).first()
        if existing is not None:
            return existing
        order = attribute.values.count() + 1
        swatch = SWATCHES.get(text, "") if attribute.display_as == AttributeDisplay.SWATCH else ""
        return services.create_attribute_value(
            actor=self.actor, attribute=attribute, value_text=text, display_order=order, swatch_hex=swatch
        )

    # -- products -----------------------------------------------------------

    def _seed_product(self, spec: dict[str, Any]) -> Product:
        category = self.categories[spec["category"]]
        type_name = category.product_type.name
        product = services.create_product(
            actor=self.actor,
            name=spec["name"],
            slug=spec["slug"],
            brand=self.brands[spec["brand"]],
            category=category,
            short_description=spec["short"],
            description=spec["description"],
            tags=spec["tags"],
            warranty_months=spec.get("warranty"),
            warranty_note=spec.get("warranty_note", ""),
            release_year=spec.get("year"),
            is_featured=spec.get("featured", False),
            meta_title=_seo_title(spec["name"]),
            meta_description=_seo_description(spec["short"]),
            video_url=spec.get("video", ""),
        )
        services.set_specifications(
            actor=self.actor,
            product=product,
            rows=[{"group": group, "label": label, "value": value} for group, label, value in spec["specs"]],
        )
        if spec.get("attrs"):
            services.set_product_attribute_values(
                actor=self.actor,
                product=product,
                attribute_values=[self._value(type_name, code, text) for code, text in spec["attrs"].items()],
            )

        stocked_at = days_ago(78, hour=10)
        variants: dict[str, ProductVariant] = {}
        for vspec in spec["variants"]:
            variant = services.create_variant(
                actor=self.actor,
                product=product,
                sku=vspec["sku"],
                name_suffix=vspec["suffix"],
                price=Decimal(vspec["price"]),
                compare_at_price=Decimal(vspec["compare"]) if vspec.get("compare") else None,
                cost_price=Decimal(vspec["cost"]),
                low_stock_threshold=vspec.get("threshold", 5),
                barcode=ean13(vspec["sku"]),
                weight_grams=spec.get("weight"),
                is_active=vspec.get("active", True),
                attribute_values=[self._value(type_name, code, text) for code, text in vspec.get("axes", {}).items()],
            )
            variants[variant.sku] = variant
            self._seed_ledger(variant, vspec, stocked_at)

        self._seed_images(product, spec, variants)

        status = spec.get("status", ProductStatus.PUBLISHED)
        if status != ProductStatus.DRAFT:
            services.publish_product(actor=self.actor, product=product)
        if status == ProductStatus.ARCHIVED:
            services.archive_product(actor=self.actor, product=product)
        # Backdate so "new arrivals", listing order, and time-series views look lived-in.
        Product.objects.filter(pk=product.pk).update(
            created_at=stocked_at - timedelta(days=2),
            published_at=stocked_at if status != ProductStatus.DRAFT else None,
        )
        return product

    def _seed_ledger(self, variant: ProductVariant, vspec: dict[str, Any], stocked_at: Any) -> None:
        """Initial stock ~11 weeks ago, then optional restock / write-off / count correction."""
        events: list[tuple[Any, int, str, str, str]] = []
        if vspec["stock"]:
            events.append((stocked_at, vspec["stock"], StockMovementReason.INITIAL, "", "Opening stock"))
        if vspec.get("restock"):
            events.append(
                (
                    days_ago(21, hour=15),
                    vspec["restock"],
                    StockMovementReason.GOODS_RECEIVED,
                    "GRN-2082-0417",
                    "Restock from distributor",
                )
            )
        if vspec.get("damage"):
            events.append(
                (days_ago(33, hour=16), -vspec["damage"], StockMovementReason.DAMAGE, "", "Cracked screen on unboxing")
            )
        if vspec.get("correction"):
            events.append(
                (days_ago(9, hour=18), vspec["correction"], StockMovementReason.CORRECTION, "", "Monthly stock count")
            )
        # Written in date order: record_stock_movement stamps each row's
        # balance_after under the row lock, so the rows must be recorded in the
        # order their backdated created_at will show them.
        for moment, quantity, reason, reference, note in sorted(events, key=lambda event: event[0]):
            movement = services.record_stock_movement(
                actor=self.actor, variant=variant, quantity=quantity, reason=reason, reference=reference, note=note
            )
            StockMovement.objects.filter(pk=movement.pk).update(created_at=moment)

    def _seed_images(self, product: Product, spec: dict[str, Any], variants: dict[str, ProductVariant]) -> None:
        """The gallery from ``demo_assets/products``; a missing file falls back to a generated shot."""
        brand_name = self.brands[spec["brand"]].name
        backdrop_top, backdrop_bottom, body, accent = spec["look"]
        for order, (caption, sku) in enumerate(spec["photos"]):
            image = _asset("products", f"{spec['slug']}-{order + 1}.jpg") or render_product_image(
                kind=spec["kind"],
                title=spec["name"].removeprefix(f"{brand_name} "),
                brand=brand_name,
                caption=caption,
                body=body,
                accent=accent,
                backdrop=(backdrop_top, backdrop_bottom),
                view=order % 2,
                name=f"{spec['slug']}-{order + 1}",
            )
            services.add_image(
                actor=self.actor,
                product=product,
                image=image,
                alt_text=f"{spec['name']} — {caption}"[:255],
                display_order=order,
                is_primary=order == 0,
                variant=variants[sku] if sku else None,
            )

    def _seed_related(self) -> int:
        created = 0
        for from_slug, to_slug, relation in RELATED:
            source = Product.objects.filter(slug=from_slug).first()
            target = Product.objects.filter(slug=to_slug).first()
            if source is None or target is None:
                continue
            if RelatedProduct.objects.filter(from_product=source, to_product=target).exists():
                continue
            services.link_related(actor=self.actor, from_product=source, to_product=target, relation=relation)
            created += 1
        return created

    def _seed_views(self) -> int:
        """30 days of page-view counts per published seeded product, busier at weekends.

        Days that already have a count (a real beacon, or an earlier seed run)
        are left alone. Deterministic per product, so re-seeding draws the same curve.
        """
        today = nepal_today()
        rows: list[ProductViewDaily] = []
        for spec in PRODUCTS:
            product = Product.objects.filter(slug=spec["slug"], status=ProductStatus.PUBLISHED).first()
            if product is None:
                continue
            taken = set(product.daily_views.values_list("day", flat=True))
            draw = random.Random(spec["slug"])  # noqa: S311 — demo data, not security
            for back in range(1, VIEW_HISTORY_DAYS + 1):
                day = today - timedelta(days=back)
                if day in taken:
                    continue
                weekend = 1.4 if day.weekday() in (4, 5) else 1.0  # Friday/Saturday in Nepal
                count = round(spec.get("views", 3) * 6 * weekend * draw.uniform(0.6, 1.4))
                rows.append(ProductViewDaily(product=product, day=day, count=max(count, 1)))
        ProductViewDaily.objects.bulk_create(rows, ignore_conflicts=True)
        return len(rows)

    # -- removal ------------------------------------------------------------

    def _remove(self) -> None:
        removed, kept = 0, []
        slugs = [spec["slug"] for spec in PRODUCTS] + list(LEGACY_PRODUCT_SLUGS)
        for product in Product.objects.filter(slug__in=slugs):
            files = [image.image.name for image in product.images.all()]
            storage = product.images.model._meta.get_field("image").storage
            try:
                with transaction.atomic():
                    # The ledger PROTECTs its variants; it goes with the product it describes.
                    StockMovement.objects.filter(variant__product=product).delete()
                    product.delete()
            except ProtectedError:
                kept.append(f"product '{product.slug}' (ordered or reviewed by a non-demo customer)")
                continue
            for name in files:
                storage.delete(name)
                for width in IMAGE_DERIVATIVE_WIDTHS:  # the WebP copies beside the original
                    storage.delete(services.image_derivative_name(name, width))
            removed += 1

        taxonomy_removed = 0
        for type_name, attributes in PRODUCT_TYPES.items():
            for code, *_ in attributes:
                attribute = Attribute.objects.filter(product_type__name=type_name, code=code).first()
                if attribute is None:
                    continue
                for value in attribute.values.all():
                    _try_delete(value)
                if _try_delete(attribute):
                    taxonomy_removed += 1
                else:
                    kept.append(f"attribute '{type_name}.{code}'")
        category_storage = Category._meta.get_field("image").storage
        for slug, *_ in reversed(CATEGORIES):  # children before parents
            category = Category.objects.filter(slug=slug).first()
            if category is None:
                continue
            image = category.image.name if category.image else ""
            seeded_image = image.rsplit("/", 1)[-1].startswith(DEMO_FILE_PREFIX)
            if _try_delete(category):
                taxonomy_removed += 1
                if seeded_image:
                    category_storage.delete(image)
            else:
                kept.append(f"category '{slug}'")
                if seeded_image:
                    # A kept (hand-made) category whose blank image the seed filled in.
                    category.image.delete(save=False)
                    category.image = None
                    category.save(update_fields=["image", "updated_at"])
        for type_name in PRODUCT_TYPES:
            product_type = ProductType.objects.filter(name=type_name).first()
            if product_type is not None:
                if _try_delete(product_type):
                    taxonomy_removed += 1
                else:
                    kept.append(f"product type '{type_name}'")
        for slug, *_ in BRANDS:
            brand = Brand.objects.filter(slug=slug).first()
            if brand is None:
                continue
            logo = brand.logo.name if brand.logo else ""
            if _try_delete(brand):
                taxonomy_removed += 1
                if logo:
                    Brand._meta.get_field("logo").storage.delete(logo)
            else:
                kept.append(f"brand '{slug}'")
                if logo.rsplit("/", 1)[-1].startswith(DEMO_FILE_PREFIX):
                    # A kept (hand-made) brand whose blank logo the seed filled in.
                    brand.logo.delete(save=False)
                    brand.logo = None
                    brand.save(update_fields=["logo", "updated_at"])
        for slug, *_ in DEPARTMENTS:
            department = Department.objects.filter(slug=slug).first()
            if department is not None:
                if _try_delete(department):
                    taxonomy_removed += 1
                else:
                    kept.append(f"department '{slug}'")

        self.stdout.write(f"  catalogue: removed {removed} product(s) and {taxonomy_removed} taxonomy row(s).")
        if kept:
            self.stdout.write("  catalogue: kept (still used by non-demo data): " + "; ".join(kept))
