
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("courses", "0016_assign_fees"),
    ]

    operations = [
        migrations.AlterField(
            model_name="internalcourse",
            name="discount_percentage",
            field=models.IntegerField(
                default=50,
                editable=False,
                help_text="Discount for economically disadvantaged groups",
                verbose_name="Discount Percentage",
            ),
        ),
    ]
