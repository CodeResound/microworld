"""Seed (or remove) the demo catalogue.

Part of the demo dataset orchestrated by ``core.seed_demo_data``. Builds a
coherent tech-store catalogue through the inventory services — so every row
obeys the same rules as API-created data (leaf categories bound to a product
type, variant coordinates on variant-axis attributes only, the stock ledger as
the source of truth, publish blocked without a variant and an image):

- 5 departments, 7 product types with 17 typed attributes, 10 categories (with
  a parent/child branch under Audio), 10 brands with generated logos;
- 16 products — 14 published, 1 draft, 1 archived — with 1–3 variants each,
  grouped specifications, non-axis attribute values, generated gallery images
  (colour variants get their own variant-bound shot), and related links;
- a backdated stock ledger per variant (initial stock ~11 weeks ago, restocks,
  one damage write-off, one count correction), including one sold-out and one
  low-stock variant so availability states are all exercised.

Idempotent: rows are found by natural key (slug, name, code, SKU) and reused.
``--remove`` deletes the seeded products (with their variants, ledger rows, and
image files) and then each seeded taxonomy row that nothing else still uses —
a taxonomy row a hand-made product depends on is kept and reported.
"""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
from typing import Any

from authenticate.selectors import get_first_active_staff_account, get_user_by_username
from core.demo_seed import DEMO_FILE_PREFIX, days_ago, render_logo, render_product_image, require_development
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Model, ProtectedError

from inventory import services
from inventory.constants import ProductStatus, StockMovementReason
from inventory.models import (
    Attribute,
    AttributeValue,
    Brand,
    Category,
    Department,
    Product,
    ProductType,
    ProductVariant,
    RelatedProduct,
    StockMovement,
)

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

# slug → (name, department slug, parent slug, product type, display order)
CATEGORIES: list[tuple[str, str, str, str | None, str | None, int]] = [
    ("laptops", "Laptops", "computing", None, "Laptop", 1),
    ("monitors", "Monitors", "computing", None, "Monitor", 2),
    ("smartphones", "Smartphones", "mobile", None, "Smartphone", 1),
    ("tablets", "Tablets", "mobile", None, "Tablet", 2),
    ("headphones", "Headphones", "audio", None, None, 1),
    ("over-ear-headphones", "Over-Ear Headphones", "audio", "headphones", "Headphones", 1),
    ("wireless-earbuds", "Wireless Earbuds", "audio", "headphones", "Headphones", 2),
    ("keyboards", "Keyboards", "peripherals", None, "Keyboard", 1),
    ("mice", "Mice", "peripherals", None, "Mouse", 2),
    ("gaming-laptops", "Gaming Laptops", "gaming", None, "Laptop", 1),
]

# slug → (name, logo colour, description)
BRANDS: list[tuple[str, str, str, str]] = [
    ("asus", "Asus", "#00539B", "Taiwanese maker of ROG, TUF and Zenbook laptops."),
    ("apple", "Apple", "#1D1D1F", "MacBook, iPhone and iPad."),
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
# Variant keys: sku, suffix, price, compare (compare_at_price), cost, axes
# ({attribute code: value}), stock (initial units), restock (units received
# three weeks ago), threshold (low-stock threshold), body (device colour for its
# variant-bound image). ``attrs`` are non-axis attribute values.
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
            "from the charger."
        ),
        "tags": ["gaming", "oled", "ultrabook"],
        "warranty": 24,
        "year": 2026,
        "featured": True,
        "look": ("#E9EDF5", "#B9C3D6", "#2B2F36", "#7C5CFF"),
        "attrs": {"panel": "OLED", "processor": "AMD Ryzen AI 9 HX 370"},
        "specs": [
            ("Display", "Panel", "14-inch 3K OLED, 120Hz, G-Sync"),
            ("Performance", "Processor", "AMD Ryzen AI 9 HX 370"),
            ("Performance", "Graphics", "NVIDIA GeForce RTX 5070 8 GB"),
            ("Battery", "Capacity", "73 Wh"),
            ("Physical", "Weight", "1.5 kg"),
        ],
        "variants": [
            {
                "sku": "ASUS-G14-16-1TB",
                "suffix": "16 GB / 1 TB",
                "price": "285000",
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
            "in the budget for a headset."
        ),
        "tags": ["gaming", "budget"],
        "warranty": 12,
        "year": 2025,
        "look": ("#1B1F2B", "#0A0C12", "#3B3F45", "#FFB020"),
        "attrs": {"panel": "IPS", "processor": "AMD Ryzen 7 7735HS"},
        "specs": [
            ("Display", "Panel", "15.6-inch FHD IPS, 144Hz"),
            ("Performance", "Processor", "AMD Ryzen 7 7735HS"),
            ("Performance", "Graphics", "NVIDIA GeForce RTX 4060 8 GB"),
            ("Physical", "Weight", "2.2 kg"),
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
            "16-inch WQXGA panel runs at 240Hz with 500 nits of brightness."
        ),
        "tags": ["gaming", "240hz"],
        "warranty": 24,
        "year": 2026,
        "featured": True,
        "look": ("#F4E9E9", "#D7B9B9", "#2E3035", "#E2231A"),
        "attrs": {"panel": "IPS", "processor": "Intel Core Ultra 9 275HX"},
        "specs": [
            ("Display", "Panel", "16-inch WQXGA IPS, 240Hz, 500 nits"),
            ("Performance", "Processor", "Intel Core Ultra 9 275HX"),
            ("Performance", "Graphics", "NVIDIA GeForce RTX 5070 8 GB"),
            ("Battery", "Capacity", "80 Wh"),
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
            "13.6-inch Liquid Retina display supports two external monitors with the lid open."
        ),
        "tags": ["macbook", "student", "ultrabook"],
        "warranty": 12,
        "warranty_note": "Apple limited warranty, serviced through Microworld.",
        "year": 2025,
        "featured": True,
        "look": ("#EEF1F4", "#C9D1DA", "#C4C7CC", "#3DA5FF"),
        "attrs": {"panel": "Liquid Retina IPS", "processor": "Apple M4"},
        "specs": [
            ("Display", "Panel", "13.6-inch Liquid Retina, 500 nits"),
            ("Performance", "Chip", "Apple M4, 10-core CPU, 8-core GPU"),
            ("Battery", "Battery life", "Up to 18 hours"),
            ("Physical", "Weight", "1.24 kg"),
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
            "camera system and all-day battery life. Includes a USB-C cable."
        ),
        "tags": ["iphone", "5g"],
        "warranty": 12,
        "year": 2025,
        "featured": True,
        "look": ("#FDF1E6", "#E8C4A2", "#1C1C1E", "#FF8A3D"),
        "specs": [
            ("Display", "Screen", "6.3-inch Super Retina XDR, 120Hz"),
            ("Performance", "Chip", "A19"),
            ("Camera", "Rear", "48 MP Fusion + 48 MP Ultra Wide"),
            ("Connectivity", "Network", "5G, Wi-Fi 7"),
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
                "body": "#1C1C1E",
            },
            {
                "sku": "APL-IP17-256-WHT",
                "suffix": "256 GB · White",
                "price": "164900",
                "cost": "146000",
                "axes": {"storage": "256", "colour": "White"},
                "stock": 5,
                "body": "#E9E7E2",
            },
            {
                "sku": "APL-IP17-512-BLK",
                "suffix": "512 GB · Black",
                "price": "199900",
                "cost": "178000",
                "axes": {"storage": "512", "colour": "Black"},
                "stock": 2,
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
            "titanium frame houses a 5000 mAh battery and the S Pen."
        ),
        "tags": ["galaxy", "5g", "s-pen"],
        "warranty": 12,
        "year": 2026,
        "look": ("#EDEBF5", "#C3BEDB", "#4A4A52", "#8E7CFF"),
        "specs": [
            ("Display", "Screen", "6.9-inch Dynamic AMOLED 2X, 120Hz"),
            ("Performance", "Chip", "Snapdragon 8 Elite for Galaxy"),
            ("Camera", "Rear", "200 MP + 50 MP 5x + 12 MP UW"),
            ("Battery", "Capacity", "5000 mAh, 45 W"),
        ],
        "variants": [
            {
                "sku": "SAM-S26U-256-GRY",
                "suffix": "256 GB · Titanium Grey",
                "price": "189999",
                "cost": "166000",
                "axes": {"storage": "256", "colour": "Titanium Grey"},
                "stock": 4,
                "body": "#4A4A52",
            },
            {
                "sku": "SAM-S26U-256-VIO",
                "suffix": "256 GB · Titanium Violet",
                "price": "189999",
                "cost": "166000",
                "axes": {"storage": "256", "colour": "Titanium Violet"},
                "stock": 3,
                "body": "#6B5B95",
            },
            {
                "sku": "SAM-S26U-512-GRY",
                "suffix": "512 GB · Titanium Grey",
                "price": "219999",
                "cost": "192000",
                "axes": {"storage": "512", "colour": "Titanium Grey"},
                "stock": 2,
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
            "undercuts most of its rivals."
        ),
        "tags": ["budget", "5g"],
        "warranty": 12,
        "year": 2026,
        "look": ("#E6F3FB", "#A9CFE8", "#1F5F8B", "#46C2A5"),
        "specs": [
            ("Display", "Screen", "6.67-inch AMOLED, 120Hz"),
            ("Performance", "Chip", "MediaTek Dimensity 7300 Ultra"),
            ("Camera", "Rear", "200 MP with OIS"),
            ("Battery", "Capacity", "5110 mAh, 45 W"),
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
                "body": "#1F5F8B",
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
                "body": "#222226",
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
            "Keyboard — a genuine laptop alternative for students."
        ),
        "tags": ["ipad", "student"],
        "warranty": 12,
        "year": 2025,
        "look": ("#EEF4FB", "#C4D6EA", "#9DB4CC", "#3D7BFF"),
        "specs": [
            ("Display", "Screen", "11-inch Liquid Retina"),
            ("Performance", "Chip", "Apple M3"),
            ("Physical", "Thickness", "6.1 mm"),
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
        "description": "Launching soon at Microworld.",
        "tags": ["galaxy", "coming-soon"],
        "warranty": 12,
        "year": 2026,
        "look": ("#EAF0F7", "#BFCBDA", "#A9B4C2", "#5B8CFF"),
        "specs": [("Display", "Screen", "10.9-inch LCD, 90Hz")],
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
            "30 hours of battery with ANC on, and they fold flat again."
        ),
        "tags": ["anc", "travel", "wireless"],
        "warranty": 12,
        "year": 2025,
        "featured": True,
        "look": ("#2B2F3A", "#10131A", "#2A2A2E", "#E0B25C"),
        "attrs": {"noise_cancelling": "true"},
        "specs": [
            ("Audio", "Driver", "30 mm carbon fibre"),
            ("Audio", "Noise cancelling", "Adaptive, 12 microphones"),
            ("Battery", "Battery life", "30 h (ANC on)"),
            ("Connectivity", "Bluetooth", "5.3, LDAC, multipoint"),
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
                "body": "#2A2A2E",
            },
            {
                "sku": "SONY-WH1000XM6-SLV",
                "suffix": "Platinum Silver",
                "price": "64990",
                "cost": "55000",
                "axes": {"colour": "Platinum Silver"},
                "stock": 3,
                "body": "#CFCBC4",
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
        "look": ("#2E3440", "#151922", "#1E1E22", "#9AA5B1"),
        "attrs": {"noise_cancelling": "true"},
        "specs": [("Battery", "Battery life", "30 h (ANC on)")],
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
            "25% smaller than the XM4. Eight hours per charge, 24 with the case."
        ),
        "tags": ["anc", "wireless", "earbuds"],
        "warranty": 12,
        "year": 2023,
        "look": ("#E8F6F2", "#B6DDD2", "#F2F2F2", "#46C2A5"),
        "specs": [
            ("Audio", "Driver", "8.4 mm Dynamic Driver X"),
            ("Battery", "Battery life", "8 h + 16 h (case)"),
            ("Physical", "Water resistance", "IPX4"),
        ],
        "variants": [
            {
                "sku": "SONY-WF1000XM5-BLK",
                "suffix": "Black",
                "price": "34990",
                "cost": "29500",
                "axes": {"colour": "Black"},
                "stock": 8,
                "body": "#2A2A2E",
            },
            {
                "sku": "SONY-WF1000XM5-SLV",
                "suffix": "Platinum Silver",
                "price": "34990",
                "cost": "29500",
                "axes": {"colour": "Platinum Silver"},
                "stock": 4,
                "body": "#F2F2F2",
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
            "DisplayHDR True Black 400 certified."
        ),
        "tags": ["gaming", "oled", "240hz"],
        "warranty": 24,
        "year": 2024,
        "look": ("#1B1F2B", "#0A0C12", "#23252B", "#FF4D6D"),
        "attrs": {"screen_size": "27", "refresh_rate": "240", "panel": "OLED"},
        "specs": [
            ("Display", "Panel", "27-inch QHD WOLED, 240Hz"),
            ("Display", "Response time", "0.03 ms (GtG)"),
            ("Connectivity", "Ports", "2x HDMI 2.1, DisplayPort 1.4"),
        ],
        "variants": [
            {"sku": "LG-27GS95QE", "suffix": "", "price": "119000", "cost": "101000", "stock": 3},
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
            "smooth. Fully adjustable stand included."
        ),
        "tags": ["office", "ips"],
        "warranty": 36,
        "warranty_note": "3-year Dell advanced exchange.",
        "year": 2024,
        "look": ("#EEF2F6", "#C2CCD8", "#2F3238", "#2F80ED"),
        "attrs": {"screen_size": "27", "refresh_rate": "120", "panel": "IPS Black"},
        "specs": [
            ("Display", "Panel", "27-inch QHD IPS Black, 120Hz"),
            ("Connectivity", "Ports", "HDMI, DisplayPort, USB-C hub"),
        ],
        "variants": [
            {"sku": "DELL-U2724D", "suffix": "", "price": "72000", "cost": "61000", "stock": 6, "correction": 1},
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
            "QMK/VIA remapping. Mac and Windows keycaps included."
        ),
        "tags": ["mechanical", "wireless"],
        "warranty": 12,
        "year": 2023,
        "look": ("#F5F2EA", "#D9CFB8", "#3A3F47", "#F2C94C"),
        "attrs": {"layout": "75% ANSI"},
        "specs": [
            ("Keyboard", "Layout", "75%, 84 keys"),
            ("Connectivity", "Modes", "Bluetooth 5.1, USB-C wired"),
            ("Battery", "Capacity", "4000 mAh"),
        ],
        "variants": [
            {
                "sku": "KEY-K2PRO-RED",
                "suffix": "Red switches",
                "price": "15500",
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
            "three devices and switches between them at a button press."
        ),
        "tags": ["productivity", "wireless"],
        "warranty": 12,
        "year": 2022,
        "look": ("#EAF2F8", "#BCD2E2", "#4A4F57", "#56CCF2"),
        "attrs": {"connectivity": "Bluetooth + Bolt receiver"},
        "specs": [
            ("Sensor", "DPI", "200–8000"),
            ("Battery", "Battery life", "Up to 70 days"),
            ("Connectivity", "Pairing", "3 devices, Bluetooth + Logi Bolt"),
        ],
        "variants": [
            {
                "sku": "LOGI-MXM3S-GRA",
                "suffix": "Graphite",
                "price": "13500",
                "cost": "10900",
                "axes": {"colour": "Graphite"},
                "stock": 12,
                "body": "#4A4F57",
            },
            {
                "sku": "LOGI-MXM3S-PGR",
                "suffix": "Pale Grey",
                "price": "13500",
                "cost": "10900",
                "axes": {"colour": "Pale Grey"},
                "stock": 5,
                "body": "#D5D8DC",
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
    ("macbook-air-13-m4", "logitech-mx-master-3s", "accessory"),
    ("macbook-air-13-m4", "sony-wf-1000xm5", "accessory"),
    ("iphone-17", "sony-wf-1000xm5", "accessory"),
    ("iphone-17", "galaxy-s26-ultra", "similar"),
    ("galaxy-s26-ultra", "iphone-17", "similar"),
    ("redmi-note-15-pro", "galaxy-s26-ultra", "similar"),
    ("sony-wh-1000xm6", "sony-wf-1000xm5", "similar"),
    ("lg-ultragear-27gs95qe", "keychron-k2-pro", "accessory"),
    ("dell-ultrasharp-u2724d", "logitech-mx-master-3s", "accessory"),
]

# Products an earlier, smaller revision of this seed created. Not re-seeded, but
# removed by --remove so an old demo database cleans up fully.
LEGACY_PRODUCT_SLUGS = ("proart-studiobook-16",)


def _try_delete(instance: Model) -> bool:
    """Delete in a savepoint; False (and nothing changed) if another row still PROTECTs it."""
    try:
        with transaction.atomic():
            instance.delete()
    except ProtectedError:
        return False
    return True


class Command(BaseCommand):
    help = (
        "Seed the demo catalogue — 5 departments, 10 categories, 10 brands with logos, 7 product types "
        "with typed attributes, 16 products (14 published, 1 draft, 1 archived) with variants, specs, "
        "generated images, a backdated stock ledger, and related links — or remove it with --remove. "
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
        self.stdout.write(
            f"  catalogue: {len(created)} product(s) created ({len(PRODUCTS)} total), {links} related link(s)."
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
            product_type = ProductType.objects.filter(name=type_name).first() or services.create_taxonomy_record(
                actor=self.actor, model=ProductType, entity_type="product_type", name=type_name
            )
            self.types[type_name] = product_type
            for order, (code, name, value_type, unit, is_axis, is_filterable) in enumerate(attributes, start=1):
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
                        display_order=order,
                    )
                self.attributes[(type_name, code)] = attribute

        self.categories: dict[str, Category] = {}
        for slug, name, department, parent, type_name, order in CATEGORIES:
            self.categories[slug] = Category.objects.filter(slug=slug).first() or services.create_category(
                actor=self.actor,
                department=self.departments[department],
                parent=self.categories[parent] if parent else None,
                product_type=self.types[type_name] if type_name else None,
                name=name,
                slug=slug,
                display_order=order,
            )

        self.brands: dict[str, Brand] = {}
        for slug, name, colour, description in BRANDS:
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
                )
            elif not brand.logo:
                brand.logo = render_logo(text=name, background=colour, name=f"brand-{slug}")
                brand.save(update_fields=["logo", "updated_at"])
            self.brands[slug] = brand

    def _value(self, type_name: str, code: str, text: str) -> AttributeValue:
        attribute = self.attributes[(type_name, code)]
        existing = AttributeValue.objects.filter(attribute=attribute, value_text=text).first()
        if existing is not None:
            return existing
        order = attribute.values.count() + 1
        return services.create_attribute_value(
            actor=self.actor, attribute=attribute, value_text=text, display_order=order
        )

    # -- products -----------------------------------------------------------

    def _seed_product(self, spec: dict[str, Any]) -> Product:
        category = self.categories[spec["category"]]
        type_name = category.product_type.name
        backdrop_top, backdrop_bottom, body, accent = spec["look"]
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
            meta_title=f"{spec['name']} | Microworld"[:70],
            meta_description=spec["short"][:160],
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
        variants: list[tuple[ProductVariant, dict[str, Any]]] = []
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
                attribute_values=[self._value(type_name, code, text) for code, text in vspec.get("axes", {}).items()],
            )
            variants.append((variant, vspec))
            self._seed_ledger(variant, vspec, stocked_at)

        self._seed_images(product, spec, variants, backdrop=(backdrop_top, backdrop_bottom), body=body, accent=accent)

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

    def _seed_images(
        self,
        product: Product,
        spec: dict[str, Any],
        variants: list[tuple[ProductVariant, dict[str, Any]]],
        *,
        backdrop: tuple[str, str],
        body: str,
        accent: str,
    ) -> None:
        brand_name = self.brands[spec["brand"]].name
        coloured = [(variant, vspec) for variant, vspec in variants if vspec.get("body")]
        default_body = coloured[0][1]["body"] if coloured else body
        # One variant-bound shot per colour, so the gallery switches with the colour
        # picker. A phone or tablet shows its colour on the back (the front is all
        # screen), so those get an unbound front hero first and colour-bound backs.
        colour_view = 1 if spec["kind"] in ("phone", "tablet") else 0
        colour_shots = [
            {"view": colour_view, "body": vspec["body"], "caption": vspec["axes"]["colour"], "variant": variant}
            for variant, vspec in coloured
        ]
        general = {"view": 1 - colour_view, "body": default_body, "caption": spec["short"], "variant": None}
        if not coloured:
            shots = [{"view": 0, "body": body, "caption": spec["short"], "variant": None}, general]
        elif colour_view == 1:
            shots = [general, *colour_shots]
        else:
            shots = [*colour_shots, general]

        for order, shot in enumerate(shots):
            services.add_image(
                actor=self.actor,
                product=product,
                image=render_product_image(
                    kind=spec["kind"],
                    title=spec["name"].removeprefix(f"{brand_name} "),
                    brand=brand_name,
                    caption=shot["caption"],
                    body=shot["body"],
                    accent=accent,
                    backdrop=backdrop,
                    view=shot["view"],
                    name=f"{spec['slug']}-{order + 1}",
                ),
                alt_text=f"{spec['name']}"
                + (f" in {shot['caption']}" if shot["variant"] else "")
                + (" — back view" if shot["view"] == 1 else ""),
                display_order=order,
                is_primary=order == 0,
                variant=shot["variant"],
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
        for slug, *_ in reversed(CATEGORIES):  # children before parents
            category = Category.objects.filter(slug=slug).first()
            if category is not None:
                if _try_delete(category):
                    taxonomy_removed += 1
                else:
                    kept.append(f"category '{slug}'")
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
