from django.contrib import admin
from django.utils.translation import gettext_lazy as _

from fees.models import Fee, FeeItem


class FeeItemInline(admin.TabularInline):
    model = FeeItem
    fields = ["item_type", "amount", "extra_fee_cash", "extra_fee_external"]
    extra = 0


@admin.register(Fee)
class FeeAdmin(admin.ModelAdmin):
    list_display = ["name", "billing_unit", "cap_at_entire_course", "discount_percentage", "course_count"]
    fields = ["name", "billing_unit", "cap_at_entire_course", "discount_percentage"]
    inlines = [FeeItemInline]

    @admin.display(description=_("Courses"))
    def course_count(self, obj):
        return obj.courses.count()
