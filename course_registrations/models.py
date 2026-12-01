from datetime import date

from django.core import signing
from django.db import models
from django.shortcuts import get_object_or_404
from django.utils.html import format_html
from django.utils.translation import gettext_lazy as _

from courses.models import AccommodationOption, CourseSession, InternalCourse
from danbw_website import constants
from fees import pricing
from users.models import User, UserProfile

MANAGE_TOKEN_SALT = "course_registrations.manage"


def calculate_price(course, selected_session_ids, payment_method, dan_member,
                    discount=False, accommodation_option=None):
    """Price of a booking according to the course's fee.

    Raises ValueError if the course has no fee or the fee has no price for the
    booking.
    """
    if course.fee is None:
        raise ValueError(_("No fee has been set for this course."))

    sessions = [
        pricing.Session(
            id=session.pk,
            date=session.date,
            special=session.is_dan_preparation,
            price_override=session.price_override,
        )
        for session in course.sessions.all()
    ]
    try:
        return pricing.calculate(
            course.fee.as_pricing_rules(),
            sessions,
            selected_session_ids,
            payment_method=payment_method,
            dan_member=dan_member,
            discount=discount,
            discount_percentage=course.fee.discount_percentage,
            accommodation_fee=accommodation_option.fee if accommodation_option else None,
        )
    except pricing.PriceMissing:
        raise ValueError(_("The fee of this course has no price for this booking."))


class CourseRegistration(models.Model):
    """Represents a registration for a course by a user or guest"""

    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="registrations",
        verbose_name=_("Participant"),
        null=True,
        blank=True
    )
    email = models.EmailField(
        _("Email"),
        null=True,
        blank=True
    )
    first_name = models.CharField(
        _("First Name"),
        max_length=100,
        null=True,
        blank=True
    )
    last_name = models.CharField(
        _("Last Name"),
        max_length=100,
        null=True,
        blank=True
    )
    course = models.ForeignKey(
        InternalCourse,
        on_delete=models.CASCADE,
        verbose_name=_("Course"),
    )
    selected_sessions = models.ManyToManyField(
        CourseSession,
        blank=False,
        verbose_name=_("Selected sessions"),
    )
    registration_date = models.DateTimeField(
        _("Registration date"),
        auto_now_add=True,
    )
    dojo = models.CharField(
        _("Dojo"),
        max_length=100,
        blank=True,
        null=True,
    )
    grade = models.IntegerField(
        _("Grade"),
        choices=constants.GRADE_CHOICES,
        default=constants.RED_BELT,
        blank=True,
        null=True,
    )
    exam = models.BooleanField(
        _("Exam"),
        default=False,
        null=True,
    )
    exam_grade = models.IntegerField(
        _("Exam Grade"),
        choices=constants.EXAM_GRADE_CHOICES,
        blank=True,
        null=True,
    )
    exam_passed = models.BooleanField(
        _("Exam Passed"),
        null=True,
    )
    grade_updated = models.BooleanField(
        _("Grade Updated"),
        default=False,
    )
    accept_terms = models.BooleanField(
        _("Accept terms"),
        default=False,
    )
    discount = models.BooleanField(
        _("Discount"),
        default=False,
    )
    dan_member = models.BooleanField(
        _("D.A.N. Member"),
        default=False,
    )
    final_fee = models.DecimalField(
        _("Final Fee"),
        default=0,
        decimal_places=2,
        max_digits=10,
    )
    payment_status = models.IntegerField(
        _("Payment status"),
        choices=constants.PAYMENT_STATUS,
        default=0,
    )
    payment_method = models.IntegerField(
        _("Payment method"),
        choices=constants.PAYMENT_METHODS,
        default=0,
    )
    comment = models.TextField(
        _("Comment"),
        blank=True,
    )
    dinner = models.BooleanField(
        _("Dinner"),
        blank=True,
        null=True,
    )
    overnight_stay = models.BooleanField(
        _("Overnight stay"),
        blank=True,
        null=True,
    )
    accommodation_option = models.ForeignKey(
        AccommodationOption,
        on_delete=models.SET_NULL,
        verbose_name=_("Accommodation Option"),
        null=True,
        blank=True,
    )
    attended = models.BooleanField(
        _("Attended"),
        null=True,
        default=True,
    )
    deposit_paid = models.DecimalField(
        _("Deposit Paid"),
        default=0,
        decimal_places=2,
        max_digits=10,
        blank=True,
        null=True,
        help_text=_("Amount of deposit received from the participant. See 'Remaining Balance' below."),
    )
    anonymized_on = models.DateField(
        _("Anonymized on"),
        null=True,
        blank=True,
        editable=False,
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "course"],
                name="unique_user_registration",
                condition=models.Q(user__isnull=False)
            ),
            models.UniqueConstraint(
                fields=["email", "first_name", "last_name", "course"],
                name="unique_guest_registration",
                condition=models.Q(email__isnull=False)
            )
        ]
        verbose_name = _("Course Registration")
        verbose_name_plural = _("Course Registrations")

    def calculate_price(self, course, selected_sessions):
        """Price of the registration as fees.pricing.Result"""
        return calculate_price(
            course,
            [session.pk for session in selected_sessions],
            payment_method=self.payment_method,
            dan_member=self.dan_member,
            discount=self.discount,
            accommodation_option=self.accommodation_option,
        )

    def calculate_fees(self, course, selected_sessions):
        """Calculate the final fee for a course registration"""
        return self.calculate_price(course, selected_sessions).total

    def set_exam(self, user=None):
        if self.exam:
            if self.user:
                user_profile = get_object_or_404(UserProfile, user=user)
                if user_profile.grade < 6:
                    self.exam_grade = user_profile.grade + 1
                else:
                    self.exam = False
            else:
                if self.grade < 6:
                    self.exam_grade = self.grade + 1
                else:
                    self.exam = False

    def save(self, *args, **kwargs):
        if not self.course.has_dinner:
            self.dinner = None
            self.overnight_stay = None

        if self.user:
            self.email = self.user.email
            self.first_name = self.user.first_name
            self.last_name = self.user.last_name
            user_profile = get_object_or_404(UserProfile, user=self.user)
            self.dojo = user_profile.dojo
            self.grade = user_profile.grade
        super().save(*args, **kwargs)

    def __str__(self):
        if self.anonymized_on:
            return str(_("Anonymized"))
        return f"{self.first_name} {self.last_name}"

    def can_be_changed(self):
        """Registrations can be updated or cancelled until the course starts"""
        return self.anonymized_on is None and date.today() < self.course.start_date

    def get_manage_token(self):
        """Signed token for the personal link that lets guests manage their registration"""
        return signing.dumps(self.pk, salt=MANAGE_TOKEN_SALT)

    @classmethod
    def from_manage_token(cls, token):
        """Returns the guest registration for a personal link token, or None"""
        try:
            pk = signing.loads(token, salt=MANAGE_TOKEN_SALT)
        except signing.BadSignature:
            return None
        return cls.objects.filter(
            pk=pk, user__isnull=True, anonymized_on__isnull=True
        ).first()

    @classmethod
    def due_for_anonymization(cls, today=None):
        """Registrations to anonymize: guests and deactivated accounts, for
        courses that ended two or more calendar years ago. The time in
        between covers settling payments and closing the club's accounts."""
        today = today or date.today()
        return cls.objects.filter(
            models.Q(user__isnull=True) | models.Q(user__is_active=False),
            anonymized_on__isnull=True,
            course__end_date__year__lte=today.year - 2,
        )

    def anonymize(self, today=None):
        """Removes all personal data, keeping course, sessions and fees"""
        self.user = None
        self.first_name = None
        self.last_name = None
        self.email = None
        self.comment = ""
        self.grade = None
        self.exam = False
        self.exam_grade = None
        self.exam_passed = None
        self.discount = False
        self.dan_member = False
        self.anonymized_on = today or date.today()
        self.save()

    def truncated_session_display(self):
        all_sessions = self.course.sessions.all()
        if len(self.selected_sessions.all()) == len(all_sessions):
            return _("Entire Course")
        else:
            sessions = "\n".join([str(session)
                                 for session in self.selected_sessions.all()])
            truncated = sessions[:30] + \
                "..." if len(sessions) > 30 else sessions
            return format_html('<span title="{}">{}</span>', sessions, truncated)
    truncated_session_display.short_description = _("Selected Sessions")

    def truncated_comment(self):
        if self.comment:
            truncated = self.comment[:30] + \
                "..." if len(self.comment) > 30 else self.comment
            return format_html('<span title="{}">{}</span>', self.comment, truncated)
        return ""
    truncated_comment.short_description = _("Comment")

    def remaining_balance(self):
        """Calculate the remaining balance after deposit"""
        deposit = self.deposit_paid if self.deposit_paid else 0
        return self.final_fee - deposit
    remaining_balance.short_description = _("Remaining Balance")
