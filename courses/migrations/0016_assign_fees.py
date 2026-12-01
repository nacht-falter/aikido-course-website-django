"""Give every internal course the fee created from its old price table key"""
from django.db import migrations


def forwards(apps, schema_editor):
    InternalCourse = apps.get_model("courses", "InternalCourse")
    FeeItem = apps.get_model("fees", "FeeItem")

    for course in InternalCourse.objects.filter(fee__isnull=True):
        item = FeeItem.objects.filter(
            course_type=course.course_type,
            fee_category=course.fee_category,
            fee__isnull=False,
        ).first()
        # Courses with course types that no longer exist keep no fee
        if item:
            course.fee_id = item.fee_id
            course.save(update_fields=["fee"])


class Migration(migrations.Migration):

    dependencies = [
        ("courses", "0015_course_fee"),
        ("fees", "0005_legacy_prices_to_fees"),
    ]

    operations = [
        migrations.RunPython(forwards, migrations.RunPython.noop),
    ]
