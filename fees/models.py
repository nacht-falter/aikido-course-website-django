from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils.translation import gettext_lazy as _

from danbw_website import constants

from . import pricing


class Fee(models.Model):
    """Fee of a course: how bookings are billed and what they cost.

    Before fees became objects a course chose, "Fee" was the name of a single
    price row, which is now FeeItem.
    """

    BILLING_UNITS = [
        (pricing.SESSION, _("Per session")),
        (pricing.DAY, _("Per day")),
        (pricing.COURSE, _("Entire course only")),
    ]

    name = models.CharField(
        _("Name"),
        max_length=100,
        unique=True,
    )
    billing_unit = models.CharField(
        _("Billing Unit"),
        max_length=20,
        choices=BILLING_UNITS,
        default=pricing.SESSION,
        help_text=_(
            "Per session: participants book single sessions. "
            "Per day: every booked day is charged once. "
            "Entire course only: all sessions are booked automatically."
        ),
    )
    cap_at_entire_course = models.BooleanField(
        _("Cap at entire course price"),
        default=False,
        help_text=_("Single sessions or days never cost more than the entire course."),
    )
    discount_percentage = models.IntegerField(
        _("Discount Percentage"),
        default=50,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
        help_text=_("Discount for economically disadvantaged groups"),
    )

    class Meta:
        ordering = ["name"]
        verbose_name = _("Fee")
        verbose_name_plural = _("Fees")

    def __str__(self):
        return self.name

    def as_pricing_rules(self):
        return pricing.FeeRules(
            billing_unit=self.billing_unit,
            cap_at_entire_course=self.cap_at_entire_course,
            prices={
                item.item_type: pricing.Price(item.amount, item.extra_fee_cash, item.extra_fee_external)
                for item in self.items.all()
            },
        )

    def is_free(self):
        return all(
            item.amount == 0 and item.extra_fee_cash == 0 and item.extra_fee_external == 0
            for item in self.items.all()
        )

    @property
    def has_member_discount(self):
        """D.A.N. members pay less if any item has a surcharge for non-members"""
        return any(item.extra_fee_external > 0 for item in self.items.all())

    def item_type_label(self, item_type):
        """Label of an item type as shown to participants"""
        per_day = self.billing_unit == pricing.DAY
        return {
            pricing.UNIT: _("Single Day") if per_day else _("Single Session"),
            pricing.UNIT_SPECIAL: _("Single Day with Dan Seminar") if per_day else _("Dan Preparation Session"),
            pricing.ENTIRE: _("Entire Course"),
            pricing.ENTIRE_SPECIAL: _("Entire Course with Dan Seminar") if per_day
            else _("Entire Course with Dan Preparation"),
        }.get(item_type, item_type)


class FeeItem(models.Model):
    """One price row of a fee: amount and surcharges for a single session or
    day, or for the entire course"""

    ITEM_TYPES = [
        (pricing.UNIT, _("Single session or day")),
        (pricing.UNIT_SPECIAL, _("Single session or day with dan preparation / dan seminar")),
        (pricing.ENTIRE, _("Entire Course")),
        (pricing.ENTIRE_SPECIAL, _("Entire course with dan preparation / dan seminar")),
    ]

    fee = models.ForeignKey(
        Fee,
        on_delete=models.CASCADE,
        related_name="items",
        verbose_name=_("Fee"),
        null=True,
    )
    item_type = models.CharField(
        _("Type"),
        max_length=50,
        choices=ITEM_TYPES,
    )
    amount = models.DecimalField(
        _("Amount"),
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(0)],
    )
    extra_fee_external = models.DecimalField(
        _("Extra Fee External"),
        max_digits=10,
        decimal_places=2,
        default=0,
        validators=[MinValueValidator(0)],
    )
    extra_fee_cash = models.DecimalField(
        _("Extra Fee Cash"),
        max_digits=10,
        decimal_places=2,
        default=0,
        validators=[MinValueValidator(0)],
    )

    # Key of the price table before fees became objects a course chose. Kept
    # so that the migration can be reversed; remove in a later release.
    course_type = models.CharField(
        max_length=50,
        choices=constants.COURSE_TYPES,
        null=True,
        blank=True,
        editable=False,
    )
    fee_category = models.CharField(
        max_length=50,
        choices=constants.FEE_CATEGORIES,
        null=True,
        blank=True,
        editable=False,
    )

    class Meta:
        verbose_name = _("Fee item")
        verbose_name_plural = _("Fee items")
        constraints = [
            models.UniqueConstraint(fields=["fee", "item_type"], name="unique_item_type_per_fee"),
        ]

    def __str__(self):
        return f"{self.fee}: {self.get_item_type_display()} ({self.amount}€)"
