
import django.core.validators
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("fees", "0005_legacy_prices_to_fees"),
    ]

    operations = [
        migrations.AddField(
            model_name="fee",
            name="discount_percentage",
            field=models.IntegerField(
                default=50,
                help_text="Discount for economically disadvantaged groups",
                validators=[
                    django.core.validators.MinValueValidator(0),
                    django.core.validators.MaxValueValidator(100),
                ],
                verbose_name="Discount Percentage",
            ),
        ),
    ]
