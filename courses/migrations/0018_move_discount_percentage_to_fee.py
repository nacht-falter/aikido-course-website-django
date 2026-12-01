"""Move the discount percentage from the courses to their fee.

All courses with the same fee must have the same discount percentage, so that
no price changes. Fees without courses keep the default.
"""
from django.db import migrations


def forwards(apps, schema_editor):
    Fee = apps.get_model("fees", "Fee")
    InternalCourse = apps.get_model("courses", "InternalCourse")

    for fee in Fee.objects.all():
        values = set(
            InternalCourse.objects.filter(fee=fee).values_list("discount_percentage", flat=True)
        )
        if len(values) > 1:
            raise ValueError(
                f"Courses with fee '{fee.name}' have different discount percentages "
                f"{sorted(values)}. Assign them separate fees before migrating."
            )
        if values:
            fee.discount_percentage = values.pop()
            fee.save(update_fields=["discount_percentage"])


def backwards(apps, schema_editor):
    InternalCourse = apps.get_model("courses", "InternalCourse")

    for course in InternalCourse.objects.exclude(fee=None).select_related("fee"):
        course.discount_percentage = course.fee.discount_percentage
        course.save(update_fields=["discount_percentage"])


class Migration(migrations.Migration):

    dependencies = [
        ("courses", "0017_deprecate_course_discount_percentage"),
        ("fees", "0006_fee_discount_percentage"),
    ]

    operations = [
        migrations.RunPython(forwards, backwards),
    ]
