"""Fees become objects a course chooses.

The old price rows (model Fee) become FeeItem. A new model Fee groups the
items of a course and holds the billing rules.
"""
import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("fees", "0003_alter_fee_course_type_alter_fee_fee_category"),
    ]

    operations = [
        migrations.AlterUniqueTogether(name="fee", unique_together=set()),
        migrations.RenameModel(old_name="Fee", new_name="FeeItem"),
        migrations.AlterModelOptions(
            name="feeitem",
            options={"verbose_name": "Fee item", "verbose_name_plural": "Fee items"},
        ),
        migrations.RenameField(model_name="feeitem", old_name="fee_type", new_name="item_type"),
        migrations.AlterField(
            model_name="feeitem",
            name="item_type",
            field=models.CharField(
                choices=[
                    ("unit", "Single session or day"),
                    ("unit_special", "Single session or day with dan preparation / dan seminar"),
                    ("entire", "Entire Course"),
                    ("entire_special", "Entire course with dan preparation / dan seminar"),
                ],
                max_length=50,
                verbose_name="Type",
            ),
        ),
        migrations.AlterField(
            model_name="feeitem",
            name="course_type",
            field=models.CharField(
                blank=True,
                choices=[
                    ("sensei_emmerson", "Sensei Emmerson"),
                    ("hombu_dojo", "Hombu Dojo Instructor"),
                    ("external_teacher", "External Teacher"),
                    ("dan_bw_teacher", "D.A.N. BW Teacher"),
                    ("children", "Children"),
                    ("family_reunion", "Family Reunion"),
                    ("other", "Other Course"),
                ],
                editable=False,
                max_length=50,
                null=True,
            ),
        ),
        migrations.AlterField(
            model_name="feeitem",
            name="fee_category",
            field=models.CharField(
                blank=True,
                choices=[
                    ("regular", "Regular Course"),
                    ("dan_seminar", "Dan Seminar"),
                    ("family_reunion", "Family Reunion"),
                    ("other", "Other Course"),
                ],
                editable=False,
                max_length=50,
                null=True,
            ),
        ),
        migrations.CreateModel(
            name="Fee",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=100, unique=True, verbose_name="Name")),
                (
                    "billing_unit",
                    models.CharField(
                        choices=[("session", "Per session"), ("day", "Per day"), ("course", "Entire course only")],
                        default="session",
                        help_text=(
                            "Per session: participants book single sessions. Per day: every booked day is charged "
                            "once. Entire course only: all sessions are booked automatically."
                        ),
                        max_length=20,
                        verbose_name="Billing Unit",
                    ),
                ),
                (
                    "cap_at_entire_course",
                    models.BooleanField(
                        default=False,
                        help_text="Single sessions or days never cost more than the entire course.",
                        verbose_name="Cap at entire course price",
                    ),
                ),
            ],
            options={"ordering": ["name"], "verbose_name": "Fee", "verbose_name_plural": "Fees"},
        ),
        migrations.AddField(
            model_name="feeitem",
            name="fee",
            field=models.ForeignKey(
                null=True,
                on_delete=django.db.models.deletion.CASCADE,
                related_name="items",
                to="fees.fee",
                verbose_name="Fee",
            ),
        ),
        migrations.AddConstraint(
            model_name="feeitem",
            constraint=models.UniqueConstraint(fields=("fee", "item_type"), name="unique_item_type_per_fee"),
        ),
    ]
