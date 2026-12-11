"""Campaign description and image (owner request 2026-12-12).

Additive: two optional columns, blank and null by default, so every existing
campaign reads as "no description, no image". Reversing drops both columns;
uploaded files stay on disk under MEDIA_ROOT/promotions/campaigns/.
"""

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("promotions", "0003_tidy_fk_indexes"),
    ]

    operations = [
        migrations.AddField(
            model_name="campaign",
            name="description",
            field=models.TextField(blank=True, max_length=2000),
        ),
        migrations.AddField(
            model_name="campaign",
            name="image",
            field=models.ImageField(blank=True, null=True, upload_to="promotions/campaigns/"),
        ),
    ]
