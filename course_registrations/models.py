from datetime import date

from django.core import signing
from django.db import models
from django.shortcuts import get_object_or_404
from django.utils.html import format_html
from django.utils.translation import gettext_lazy as _

from courses.models import AccommodationOption, CourseSession, InternalCourse
from danbw_website import constants
from fees.models import Fee
from users.models import User, UserProfile

MANAGE_TOKEN_SALT = "course_registrations.manage"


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

    def get_fee_type(self, course, selected_sessions):
        """Determine the fee type based on course type and selected sessions."""
        entire_course_selected = len(
            selected_sessions) == len(course.sessions.all())
        # All regular sessions, but none of the dan preparation sessions
        entire_course_without_dan_prep_selected = (
            course.has_dan_preparation
            and not selected_sessions.filter(is_dan_preparation=True).exists()
            and selected_sessions.count() == course.sessions.filter(is_dan_preparation=False).count()
        )
        single_day = len({session.date for session in selected_sessions}) == 1

        fee_type = ""

        if course.course_type == "sensei_emmerson":
            if course.fee_category == "dan_seminar":
                fee_type = "single_day" if single_day else "entire_course_dan_preparation" if course.has_dan_preparation else "entire_course"
            elif entire_course_selected:
                fee_type = "entire_course_dan_preparation" if course.has_dan_preparation else "entire_course"
            elif entire_course_without_dan_prep_selected:
                fee_type = "entire_course"
            else:
                fee_type = "single_session"

        elif course.course_type == "hombu_dojo":
            if entire_course_selected:
                fee_type = "entire_course"
            else:
                fee_type = "single_day" if single_day else "entire_course"

        elif course.course_type == "external_teacher":
            if course.fee_category == "dan_seminar":
                fee_type = "single_session"
            elif entire_course_selected:
                fee_type = "entire_course_dan_preparation" if course.has_dan_preparation else "entire_course"
            elif entire_course_without_dan_prep_selected:
                fee_type = "entire_course"
            else:
                fee_type = "single_session"

        elif course.course_type == "dan_bw_teacher":
            fee_type = "single_session"

        elif course.course_type == "children":
            fee_type = "entire_course"

        elif course.course_type == "family_reunion":
            # For family reunion: entire course = at least one session selected on each unique day
            all_course_days = set(course.sessions.values_list('date', flat=True))
            selected_days = set(selected_sessions.values_list('date', flat=True))
            entire_course_selected = all_course_days == selected_days

            has_dan_sessions = selected_sessions.filter(is_dan_preparation=True).exists()
            if entire_course_selected:
                fee_type = "entire_course_with_dan_seminar" if has_dan_sessions else "entire_course"
            else:
                fee_type = "single_day_with_dan_seminar" if has_dan_sessions else "single_day"

        elif course.course_type == "other":
            fee_type = "entire_course" if entire_course_selected else "single_session"

        return fee_type

    def calculate_fees(self, course, selected_sessions):
        """Calculate the final fee for a course registration"""
        final_fee = 0
        fee_type = self.get_fee_type(course, selected_sessions)

        if "single_session" in fee_type:
            # Charge per session (e.g., for sensei_emmerson, external_teacher, dan_bw_teacher)
            for session in selected_sessions:
                if session.price_override is not None:
                    session_fee = session.price_override
                    fee_type_for_session = "single_session_dan_preparation" if session.is_dan_preparation else "single_session"
                    try:
                        fee_obj = Fee.objects.get(
                            course_type=course.course_type,
                            fee_category=course.fee_category,
                            fee_type=fee_type_for_session,
                        )
                        if self.payment_method == constants.CASH:
                            session_fee += fee_obj.extra_fee_cash
                        if not self.dan_member:
                            session_fee += fee_obj.extra_fee_external
                    except Fee.DoesNotExist:
                        pass
                    final_fee += session_fee
                else:
                    fee_type = "single_session_dan_preparation" if session.is_dan_preparation else "single_session"
                    # Check if fee exists (use None as default to distinguish from 0)
                    fee = Fee.get_fee(
                        course.course_type,
                        course.fee_category,
                        fee_type,
                        self.payment_method,
                        self.dan_member,
                        default=None
                    )
                    if fee is None:
                        raise ValueError(
                            _(f"No fee found for {course.course_type}, {course.fee_category}, {fee_type}, payment method: {self.payment_method}, dan member: {self.dan_member}"))

                    final_fee += fee

        elif course.course_type == "family_reunion" and "single_day" in fee_type:
            # Charge per unique day for family_reunion
            # Group sessions by date
            from collections import defaultdict
            sessions_by_date = defaultdict(list)
            for session in selected_sessions:
                sessions_by_date[session.date].append(session)

            # Charge for each day
            for date, day_sessions in sessions_by_date.items():
                has_dan_session = any(s.is_dan_preparation for s in day_sessions)
                day_fee_type = "single_day_with_dan_seminar" if has_dan_session else "single_day"
                # Check if fee exists (use None as default to distinguish from 0)
                fee = Fee.get_fee(
                    course.course_type,
                    course.fee_category,
                    day_fee_type,
                    self.payment_method,
                    self.dan_member,
                    default=None
                )
                if fee is None:
                    raise ValueError(
                        _(f"No fee found for {course.course_type}, {course.fee_category}, {day_fee_type}, payment method: {self.payment_method}, dan member: {self.dan_member}"))

                final_fee += fee

        else:
            # Charge once for entire course or other fixed fee types
            # Check if fee exists (use None as default to distinguish from 0)
            final_fee = Fee.get_fee(
                course.course_type,
                course.fee_category,
                fee_type,
                self.payment_method,
                self.dan_member,
                default=None
            )
            if final_fee is None:
                raise ValueError(
                    _(f"No fee found for {course.course_type}, {course.fee_category}, {fee_type}, payment method: {self.payment_method}, dan member: {self.dan_member}"))

        # Apply discount to course fee
        final_fee = float(final_fee) * (1 - course.discount_percentage / 100) if self.discount else float(final_fee)

        # Add accommodation fee (not subject to discount)
        if self.accommodation_option:
            final_fee += float(self.accommodation_option.fee)

        return final_fee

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
