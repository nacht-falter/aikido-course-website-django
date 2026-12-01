"""Test helpers: create prices the way they were keyed before fees became
objects a course chose.

Many tests describe prices by course type, fee category and the old fee
types. These helpers translate them into the fee a course would have got from
the data migration, so the tests keep checking their original expectations.
"""
from django.db.models.signals import pre_save

from courses.models import InternalCourse

from .legacy_pricing import LEGACY_FEES, LEGACY_ITEM_TYPES
from .models import Fee, FeeItem


def legacy_fee_for(course_type, fee_category):
    name, billing_unit, cap = LEGACY_FEES.get(
        (course_type, fee_category), (f"{course_type} / {fee_category}", "session", False)
    )
    fee, _ = Fee.objects.get_or_create(
        name=name,
        defaults={"billing_unit": billing_unit, "cap_at_entire_course": cap},
    )
    return fee


def legacy_fee_item(course_type, fee_category, fee_type, amount, extra_fee_cash=0,
                    extra_fee_external=0, course=None):
    """Create a price row like Fee.objects.create() did before fees became
    objects a course chose.

    The fee is assigned to `course` and to every stored course with the same
    course type and fee category that has no fee yet.
    """
    fee = legacy_fee_for(course_type, fee_category)
    item = FeeItem.objects.create(
        fee=fee,
        item_type=LEGACY_ITEM_TYPES.get(fee_type, fee_type),
        amount=amount,
        extra_fee_cash=extra_fee_cash,
        extra_fee_external=extra_fee_external,
        course_type=course_type,
        fee_category=fee_category,
    )
    InternalCourse.objects.filter(
        course_type=course_type, fee_category=fee_category, fee__isnull=True
    ).update(fee=fee)
    if course is not None and course.fee_id is None:
        course.fee = fee
    return item


def legacy_fee_amount(course_type, fee_category, fee_type, payment_method, dan_member):
    """What Fee.get_fee() returned before, for expected values in tests"""
    item = FeeItem.objects.get(
        course_type=course_type,
        fee_category=fee_category,
        item_type=LEGACY_ITEM_TYPES.get(fee_type, fee_type),
    )
    return (
        item.amount
        + (item.extra_fee_cash if payment_method == 1 else 0)
        + (item.extra_fee_external if not dan_member else 0)
    )


def _assign_legacy_fee(sender, instance, **kwargs):
    if instance.fee_id is None:
        item = FeeItem.objects.filter(
            course_type=instance.course_type,
            fee_category=instance.fee_category,
            fee__isnull=False,
        ).first()
        if item:
            instance.fee_id = item.fee_id


class LegacyFeeMixin:
    """Courses created without a fee get the fee of their course type and fee
    category, if fee items for it exist (e.g. from the fees.json fixture)"""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        pre_save.connect(_assign_legacy_fee, sender=InternalCourse,
                         dispatch_uid="legacy_fee_for_tests")

    @classmethod
    def tearDownClass(cls):
        pre_save.disconnect(sender=InternalCourse, dispatch_uid="legacy_fee_for_tests")
        super().tearDownClass()
