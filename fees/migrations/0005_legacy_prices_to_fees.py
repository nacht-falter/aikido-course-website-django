"""Turn every (course_type, fee_category) combination of the old price table
into a fee with its items.

Amounts and surcharges are copied unchanged. The old key columns stay on the
items, so that the migration can be reversed.
"""
from django.db import migrations

# Frozen copy of fees.legacy_pricing at the time of this migration
ITEM_TYPES = {
    "single_session": "unit",
    "single_day": "unit",
    "single_session_dan_preparation": "unit_special",
    "single_day_with_dan_seminar": "unit_special",
    "entire_course": "entire",
    "entire_course_dan_preparation": "entire_special",
    "entire_course_with_dan_seminar": "entire_special",
}

FEES = {
    ("sensei_emmerson", "regular"): ("Sensei Emmerson", "session", True),
    ("sensei_emmerson", "dan_seminar"): ("Sensei Emmerson Dan-Seminar", "day", True),
    ("external_teacher", "regular"): ("Gastlehrer", "session", True),
    ("external_teacher", "dan_seminar"): ("Gastlehrer Dan-Seminar", "session", False),
    ("hombu_dojo", "regular"): ("Hombu Dojo", "day", True),
    ("dan_bw_teacher", "regular"): ("D.A.N. BW Lehrer", "session", False),
    ("dan_bw_teacher", "dan_seminar"): ("D.A.N. BW Lehrer Dan-Seminar", "session", False),
    ("children", "regular"): ("Kinder", "course", False),
    ("family_reunion", "family_reunion"): ("Family Reunion", "day", False),
    ("other", "other"): ("Sonstiger Kurs", "session", False),
}


def forwards(apps, schema_editor):
    FeeItem = apps.get_model("fees", "FeeItem")
    Fee = apps.get_model("fees", "Fee")

    for item in FeeItem.objects.filter(fee__isnull=True).order_by("pk"):
        key = (item.course_type, item.fee_category)
        name, billing_unit, cap = FEES.get(
            key, (f"{item.course_type} / {item.fee_category}", "session", False)
        )
        fee, _ = Fee.objects.get_or_create(
            name=name,
            defaults={"billing_unit": billing_unit, "cap_at_entire_course": cap},
        )
        item.fee = fee
        item.item_type = ITEM_TYPES[item.item_type]
        item.save(update_fields=["fee", "item_type"])


def backwards(apps, schema_editor):
    FeeItem = apps.get_model("fees", "FeeItem")

    # Items of fees created after the migration have no place in the old table
    FeeItem.objects.filter(course_type__isnull=True).delete()

    for item in FeeItem.objects.select_related("fee"):
        per_day = item.fee.billing_unit == "day"
        item.item_type = {
            "unit": "single_day" if per_day else "single_session",
            "unit_special": "single_day_with_dan_seminar" if per_day else "single_session_dan_preparation",
            "entire": "entire_course",
            "entire_special": "entire_course_with_dan_seminar" if item.course_type == "family_reunion"
            else "entire_course_dan_preparation",
        }[item.item_type]
        item.fee = None
        item.save(update_fields=["fee", "item_type"])


class Migration(migrations.Migration):

    dependencies = [
        ("fees", "0004_fee_items"),
    ]

    operations = [
        migrations.RunPython(forwards, backwards),
    ]
