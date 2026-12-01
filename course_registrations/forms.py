import random
from django import forms
from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _

from courses.models import AccommodationOption, CourseSession
from danbw_website import constants, utils
from fees import pricing

from .models import CourseRegistration


class CourseRegistrationForm(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        course = kwargs.pop("course", None)
        user_profile = kwargs.pop("user_profile", None)
        captcha_target_display = kwargs.pop("captcha_target_display", None)
        super().__init__(*args, **kwargs)

        self.course = course
        self.user_profile = user_profile

        # Set captcha display value (passed from view via session)
        if captcha_target_display:
            self.captcha_target_display = captcha_target_display
        elif hasattr(self, "captcha_target_display"):
            pass  # Keep existing value
        else:
            self.captcha_target_display = _("AI")

        if course:
            self.fields["selected_sessions"].queryset = CourseSession.objects.filter(
                course=course
            )

            self.fields["dinner"] = forms.BooleanField(
                required=False, label=_("I would like to join the dinner on Saturday evening."))
            self.fields["overnight_stay"] = forms.BooleanField(
                required=False, label=_("I need a place to stay overnight."))

        if user_profile:
            self.fields["email"].widget = forms.HiddenInput()
            self.fields["first_name"].widget = forms.HiddenInput()
            self.fields["last_name"].widget = forms.HiddenInput()
            self.fields["dojo"].widget = forms.HiddenInput()
            self.fields["grade"].widget = forms.HiddenInput()
            self.fields["other_dojo"].widget = forms.HiddenInput()
        else:
            self.fields["email"].required = True
            self.fields["first_name"].required = True
            self.fields["last_name"].required = True
            self.fields["dojo"].required = True
            self.fields["grade"].required = True
            self.fields["other_dojo"].initial = _("Other Dojo")

        if not course.has_exam:
            self.fields["exam"].widget = forms.HiddenInput()
            self.fields["exam"].disabled = True

        if user_profile and user_profile.grade >= 6:
            self.fields["exam"].disabled = True

        # Disable payment method for family reunion (always bank transfer)
        if course.course_type == "family_reunion":
            self.fields["payment_method"].disabled = True
            self.fields["payment_method"].initial = constants.BANK

        # Offer accommodation for every course that has accommodation options
        accommodation_options = AccommodationOption.objects.filter(
            course=course
        ).order_by("order")
        if accommodation_options.exists():
            self.fields["accommodation_option"].queryset = accommodation_options
            self.fields["accommodation_option"].required = True
            self.fields["accommodation_option"].label = _("Accommodation")
            self.fields["accommodation_option"].empty_label = _("Select accommodation option")
        else:
            self.fields["accommodation_option"].widget = forms.HiddenInput()

        # Hide discount field if course has no discount
        if not course.fee or course.fee.discount_percentage == 0:
            self.fields["discount"].widget = forms.HiddenInput()

        # Hide payment method for completely free courses
        if course.fee and course.fee.is_free():
            self.fields["payment_method"].widget = forms.HiddenInput()

        # Make payment method not required (will be handled dynamically on frontend)
        self.fields["payment_method"].required = False

    accept_terms = forms.BooleanField(
        required=True, label=_("I accept the terms and conditions below.")
    )
    selected_sessions = forms.ModelMultipleChoiceField(
        label=_("I will attend the following sessions:"),
        queryset=None,
        widget=forms.CheckboxSelectMultiple,
        required=True,
    )
    exam = forms.BooleanField(
        required=False, label=_("I want to apply for an exam.")
    )
    discount = forms.BooleanField(
        required=False, label=_("I am eligible for a discount.")
    )
    dan_member = forms.BooleanField(
        required=False, label=_("I am a D.A.N. International member.")
    )
    dojo = forms.ChoiceField(
        required=False,
        choices=constants.DOJO_CHOICES,
    )
    other_dojo = forms.CharField(
        required=False,
        label=_("Other Dojo"),
        widget=forms.TextInput(
            attrs={"placeholder": _("Enter the name of your Dojo")}),
    )
    # Honeypot field to catch bots
    website = forms.CharField(
        required=False,
        label=_("Your website"),
        max_length=100
    )

    captcha_response = forms.ChoiceField(
        label=_("Select the correct kanji"),
        widget=forms.RadioSelect(),
        required=False,
        choices=[
            ("1", "合"),  # AI
            ("2", "氣"),  # KI
            ("3", "道"),  # DO
        ],
        error_messages={
            "invalid_choice": _("Incorrect Captcha verification. Please try again."),
        }
    )

    class Meta:
        model = CourseRegistration
        fields = [
            "email",
            "first_name",
            "last_name",
            "selected_sessions",
            "dojo",
            "grade",
            "exam",
            "payment_method",
            "discount",
            "dan_member",
            "comment",
            "accept_terms",
            "dinner",
            "overnight_stay",
            "accommodation_option",
        ]

    def clean(self):
        cleaned_data = super().clean()

        grade = cleaned_data.get("grade")
        selected_sessions = cleaned_data.get("selected_sessions")
        dojo = cleaned_data.get("dojo")
        other_dojo = cleaned_data.get("other_dojo")

        user_profile_grade = self.user_profile.grade if self.user_profile else None

        # Courses billed as a whole always include all sessions
        if self.course.fee and self.course.fee.billing_unit == pricing.COURSE:
            selected_sessions = self.fields["selected_sessions"].queryset
            cleaned_data["selected_sessions"] = selected_sessions

        if self.course.fee_category == "dan_seminar":
            if (
                (user_profile_grade is not None and user_profile_grade <= 5) or
                (grade is not None and grade <= 5)
            ):
                raise ValidationError(
                    _("You need to be 1st Kyu or higher to register for this course.")
                )

        if not selected_sessions:
            raise ValidationError(_("Please select at least one session."))

        if dojo == "other":
            if not other_dojo:
                self.add_error("other_dojo", _(
                    "Please specify a dojo if you select 'Other'."))
            cleaned_data["dojo"] = other_dojo
        else:
            dojo_display_value = utils.get_tuple_value(
                constants.DOJO_CHOICES, dojo)
            cleaned_data["dojo"] = dojo_display_value

        return cleaned_data


class ParticipantEmailForm(forms.Form):
    """Form for staff to write an email to course participants"""

    subject = forms.CharField(
        label=_("Subject"),
        max_length=200,
        initial="[Dynamic Aikido Nocquet BW] ",
    )
    message = forms.CharField(
        label=_("Message"),
        widget=forms.Textarea(attrs={"rows": 15, "cols": 80}),
    )
