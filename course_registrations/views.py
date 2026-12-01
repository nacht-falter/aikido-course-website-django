import csv
import logging
import os
import random
from datetime import date
from smtplib import SMTPException

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.contrib.auth import get_user_model
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError
from django.http import Http404, HttpResponse, HttpResponseRedirect, JsonResponse
from django.shortcuts import (HttpResponseRedirect, get_object_or_404,
                              redirect, render, reverse)
from django.urls import reverse
from django.utils.text import slugify
from django.utils.translation import gettext as _
from django.views import View

from courses.models import InternalCourse
from danbw_website import constants, utils
from fees import pricing

from . import forms
from .models import CourseRegistration, UserProfile, calculate_price

User = get_user_model()

logger = logging.getLogger(__name__)

CAPTCHA_TARGETS = {
    "1": "Ai",
    "2": "Ki",
    "3": "Do",
}

def generate_captcha(request):
    """Generate a new captcha challenge and store answer in session."""
    target = random.choice(['1', '2', '3'])
    request.session['captcha_target'] = target
    request.session['captcha_target_display'] = CAPTCHA_TARGETS[target]
    return target, CAPTCHA_TARGETS[target]

def validate_captcha(request, response):
    """Validate captcha response against session. Returns True if valid."""
    target = request.session.get('captcha_target')
    return target and response == target

def prepare_context(course, form):
    """Prepares data to be passed to the template"""
    if course.fee is None:
        raise ValueError(_("No fee has been set for this course."))

    fee = course.fee
    has_accommodation = course.accommodation_options.exists()

    course_data = {
        "price_url": reverse("course_price", kwargs={"slug": course.slug}),
        "course_has_dan_preparation": course.has_dan_preparation,
    }

    context = {
        "course": course,
        "form": form,
        "course_data": course_data,
        "dan_preparation_courses": constants.DAN_PREPARATION_COURSES,
        "is_free_course": fee.is_free(),
        "has_member_discount": fee.has_member_discount,
        "entire_course_only": fee.billing_unit == pricing.COURSE,
        "has_accommodation": has_accommodation,
    }
    return context


def price_label(fee, result):
    """Short description of what the price is based on, e.g. '3x Single Session'"""
    label = str(fee.item_type_label(result.item_type))
    if result.units > 1:
        label = f"{result.units}× {label}"
    return label


class CoursePrice(View):
    """Returns the price of a booking as JSON, so that the registration form
    shows exactly the price that is calculated when registering"""

    def get(self, request, slug):
        course = get_object_or_404(InternalCourse, slug=slug)
        session_ids = set(course.sessions.values_list("pk", flat=True))
        try:
            selected = [int(pk) for pk in request.GET.getlist("selected_sessions")]
            payment_method = int(request.GET.get("payment_method") or constants.BANK)
        except ValueError:
            return JsonResponse({"error": "invalid parameters"}, status=400)
        selected = [pk for pk in selected if pk in session_ids]
        if not selected:
            return JsonResponse({"error": "no sessions selected"}, status=400)

        accommodation_option = None
        accommodation_id = request.GET.get("accommodation_option")
        if accommodation_id:
            accommodation_option = course.accommodation_options.filter(pk=accommodation_id).first() \
                if accommodation_id.isdigit() else None

        def flag(name):
            return request.GET.get(name) in ("on", "true", "1")

        try:
            result = calculate_price(
                course,
                selected,
                payment_method=payment_method,
                dan_member=flag("dan_member"),
                discount=flag("discount"),
                accommodation_option=accommodation_option,
            )
        except ValueError as e:
            return JsonResponse({"error": str(e)}, status=400)

        return JsonResponse({
            "total": round(result.total, 2),
            "course_fee": round(result.course_fee, 2),
            "accommodation_fee": round(result.accommodation_fee, 2),
            "label": price_label(course.fee, result),
        })


class RegisterCourse(View):
    """Creates a course registration"""

    def closed_registration_redirect(self, request):
        """Sends old links to a closed course back to the course list"""
        messages.info(request, _("Registration is closed for this course"))
        return HttpResponseRedirect(reverse("course_list"))

    def get(self, request, slug):
        course = get_object_or_404(InternalCourse, slug=slug)
        if course.registration_status != 1:
            return self.closed_registration_redirect(request)

        # Update dan preparation flag if needed
        if course.course_type in constants.DAN_PREPARATION_COURSES:
            course.update_has_dan_preparation()

        course.save()

        if not request.user.is_authenticated and not request.GET.get("allow_guest"):
            messages.info(
                request,
                _("Please log in to your account or continue as a guest.")
            )
            return redirect('/accounts/login/?next=' + request.path + '&allow_guest=True')

        if request.user.is_authenticated:
            user_profile = UserProfile.objects.filter(user=request.user)
            if not user_profile:
                messages.warning(
                    request,
                    _("Please create a user profile to contine.")
                )
                return redirect(reverse('userprofile') + '?next=' + request.path)

            user_registered = CourseRegistration.objects.filter(
                user=request.user, course=course
            )

            if user_registered:
                messages.warning(
                    request,
                    _("You are already registered for this course.")
                )
                return HttpResponseRedirect(reverse("course_list"))

            # Authenticated users don't need CAPTCHA
            registration_form = forms.CourseRegistrationForm(
                course=course, user_profile=request.user.profile,
            )
        else:
            # Generate new captcha for guest users only
            dummy, captcha_display = generate_captcha(request)

            registration_form = forms.CourseRegistrationForm(
                course=course,
                captcha_target_display=captcha_display,
            )

        try:
            context = prepare_context(course, registration_form)
        except ValueError as e:
            messages.error(
                request,
                str(e)
            )
            return HttpResponseRedirect(reverse("course_list"))

        return render(
            request,
            "register_course.html",
            context,
        )

    def post(self, request, slug):
        course = get_object_or_404(InternalCourse, slug=slug)
        if course.registration_status != 1:
            return self.closed_registration_redirect(request)

        # Only validate CAPTCHA for guest users
        if request.user.is_authenticated:
            captcha_valid = True  # Skip CAPTCHA for authenticated users
            registration_form = forms.CourseRegistrationForm(
                data=request.POST, course=course, user_profile=request.user.profile
            )
        else:
            # Validate captcha against session for guest users
            captcha_response = request.POST.get("captcha_response")
            captcha_valid = validate_captcha(request, captcha_response)

            # Get captcha display from session for form
            captcha_display = request.session.get("captcha_target_display", "AI")

            registration_form = forms.CourseRegistrationForm(
                data=request.POST, course=course,
                captcha_target_display=captcha_display
            )

        # If captcha failed (only for guests), add error and re-render with fresh captcha
        if not captcha_valid:
            logger.warning(
                "Invalid captcha attempt for course %s from IP %s",
                slug, request.META.get('REMOTE_ADDR', 'unknown')
            )
            # Generate new captcha for next render
            dummy, new_captcha_display = generate_captcha(request)
            # Create new form with fresh captcha display
            if request.user.is_authenticated:
                registration_form = forms.CourseRegistrationForm(
                    data=request.POST, course=course, user_profile=request.user.profile,
                    captcha_target_display=new_captcha_display
                )
            else:
                registration_form = forms.CourseRegistrationForm(
                    data=request.POST, course=course,
                    captcha_target_display=new_captcha_display
                )
            # Validate form and then add captcha error as non-field error
            registration_form.is_valid()
            registration_form.add_error(None, _("Incorrect captcha verification. Please try again."))
            try:
                context = prepare_context(course, registration_form)
            except ValueError as e:
                messages.error(request, str(e))
                return HttpResponseRedirect(reverse("course_list"))
            return render(request, "register_course.html", context)

        if request.POST.get("website"):
            return HttpResponseRedirect(reverse("course_list"))

        if registration_form.is_valid():

            email = registration_form.cleaned_data.get("email")
            first_name = registration_form.cleaned_data.get("first_name")
            last_name = registration_form.cleaned_data.get("last_name")

            if not request.user.is_authenticated:
                if CourseRegistration.objects.filter(
                    email=email,
                    first_name=first_name,
                    last_name=last_name,
                    course=course
                ).exists():
                    registration_form.add_error(
                        None, _("A registration with this name and email already exists for this course.")
                    )
                    try:
                        context = prepare_context(course, registration_form)
                    except ValueError as e:
                        messages.error(request, str(e))
                        return HttpResponseRedirect(reverse("course_list"))
                    return render(
                        request,
                        "register_course.html",
                        context,
                    )
            elif CourseRegistration.objects.filter(
                    user=request.user,
                    course=course
                ).exists():
                    registration_form.add_error(
                        None, _("You have already registered for this course.")
                    )
                    try:
                        context = prepare_context(course, registration_form)
                    except ValueError as e:
                        messages.error(request, str(e))
                        return HttpResponseRedirect(reverse("course_list"))
                    return render(
                        request,
                        "register_course.html",
                        context,
                    )

            registration = registration_form.save(commit=False)
            registration.course = course

            selected_sessions = registration_form.cleaned_data.get("selected_sessions")

            # If payment method is not provided, set default to bank transfer
            if not registration.payment_method:
                registration.payment_method = constants.BANK

            registration.final_fee = registration.calculate_fees(course, selected_sessions)
            registration.dinner = registration_form.cleaned_data.get("dinner")

            if request.user.is_authenticated:
                registration.user = request.user
                registration.set_exam(request.user)
            else:
                user_match = User.objects.filter(email=email, first_name=first_name, last_name=last_name).first()
                if user_match:
                    registration.user = user_match
                    registration.set_exam(user_match)
                    request.session["show_linked_modal"] = True
                else:
                    registration.set_exam()
                    registration.email = email
                    registration.first_name = first_name
                    registration.last_name = last_name

            try:
                registration.save()
            except IntegrityError:
                registration_form.add_error(
                    None, _("A registration with this email/name already exists for this course.")
                )
                try:
                    context = prepare_context(course, registration_form)
                except ValueError as e:
                    messages.error(request, str(e))
                    return HttpResponseRedirect(reverse("course_list"))
                return render(
                    request,
                    "register_course.html",
                    context,
                )

            registration.selected_sessions.set(selected_sessions)

            try:
                utils.send_registration_confirmation(request, registration)
                utils.send_registration_notification(request, registration)
            except SMTPException as e:
                registration_form.add_error("email", e)
                registration.delete()
                try:
                    context = prepare_context(course, registration_form)
                except ValueError as e:
                    messages.error(request, str(e))
                    return HttpResponseRedirect(reverse("course_list"))
                return render(
                    request,
                    "register_course.html",
                    context,
                )

            print(f"Registration successful for {email if not request.user.is_authenticated else request.user.email}")
            messages.info(request, _("You have successfully signed up for ") + course.title)

            # Clear CAPTCHA data from session after successful registration
            if 'captcha_target' in request.session:
                del request.session['captcha_target']
            if 'captcha_target_display' in request.session:
                del request.session['captcha_target_display']

            if request.user.is_authenticated:
                return HttpResponseRedirect(reverse("courseregistration_list"))

            return HttpResponseRedirect(reverse("course_list"))

        else:
            try:
                context = prepare_context(course, registration_form)
            except ValueError as e:
                messages.error(request, str(e))
                return HttpResponseRedirect(reverse("course_list"))
            return render(
                request,
                "register_course.html",
                context,
            )


class CourseRegistrationList(LoginRequiredMixin, View):
    """Displays a list of a users course registrations"""

    def get(self, request):
        user_registrations = CourseRegistration.objects.filter(
            user=request.user
        )
        past_registrations = [
            registration
            for registration in user_registrations
            if registration.course.end_date < date.today()
            and registration.attended or registration.attended == None
        ]
        upcoming_registrations = [
            registration
            for registration in user_registrations
            if registration.course.end_date >= date.today()
        ]
        unattended_registrations = [
            registration
            for registration in user_registrations
            if registration.course.end_date < date.today()
            and registration.attended == False
        ]

        return render(
            request,
            "courseregistration_list.html",
            {
                "past_registrations": past_registrations,
                "upcoming_registrations": upcoming_registrations,
                "unattended_registrations": unattended_registrations,
                "bank_account": os.environ.get("BANK_ACCOUNT"),
            },
        )


class ManageRegistrationMixin:
    """Gives access to a registration either by personal link (guests) or by
    primary key for the logged-in owner, until the course starts"""

    def dispatch(self, request, *args, **kwargs):
        if "token" not in kwargs and not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path())
        return super().dispatch(request, *args, **kwargs)

    def get_registration(self):
        if "token" in self.kwargs:
            registration = CourseRegistration.from_manage_token(self.kwargs["token"])
            if registration is None:
                raise Http404
            return registration

        registration = get_object_or_404(CourseRegistration, pk=self.kwargs["pk"])
        if registration.user != self.request.user:
            raise PermissionDenied
        return registration

    def get_overview_url(self, registration):
        """Where to go after viewing, updating or being refused a change"""
        if "token" in self.kwargs:
            return reverse("guest_registration", kwargs={"token": self.kwargs["token"]})
        return reverse("courseregistration_list")

    def refuse_if_started(self, registration):
        """Returns a redirect if the registration can no longer be changed"""
        if registration.can_be_changed():
            return None
        messages.warning(
            self.request,
            _("The course has started. Please contact the course team to change or cancel your registration.")
        )
        return HttpResponseRedirect(self.get_overview_url(registration))


class GuestRegistrationDetail(ManageRegistrationMixin, View):
    """Shows a guest's registration via their personal link"""

    def get(self, request, token):
        registration = self.get_registration()
        return render(
            request,
            "guest_registration.html",
            {
                "registration": registration,
                "update_url": reverse("guest_update_courseregistration", kwargs={"token": token}),
                "cancel_url": reverse("guest_cancel_courseregistration", kwargs={"token": token}),
                "bank_account": os.environ.get("BANK_ACCOUNT"),
            },
        )


class CancelCourseRegistration(ManageRegistrationMixin, View):
    """Deletes a course registration instance"""

    def get(self, request, **kwargs):
        registration = self.get_registration()
        if "token" in kwargs:
            message = _("Please cancel your registration by clicking the button on your registration page.")
        else:
            message = _("Please cancel registrations by clicking the button from the 'My Registrations' page.")
        messages.warning(request, message)

        return HttpResponseRedirect(self.get_overview_url(registration))

    def post(self, request, **kwargs):
        registration = self.get_registration()
        refused = self.refuse_if_started(registration)
        if refused:
            return refused

        try:
            utils.send_cancellation_notification(request, registration)
        except SMTPException as e:
            messages.error(request, e)
            return HttpResponseRedirect(self.get_overview_url(registration))

        registration.delete()

        messages.success(
            request,
            _("Your registration for ") +
            registration.course.title + _(" has been cancelled.")
        )

        try:
            utils.send_cancellation_confirmation(request, registration)
        except SMTPException:
            messages.warning(
                request,
                _("The confirmation email for your cancellation could not be sent.")
            )

        if "token" in kwargs:
            return HttpResponseRedirect(reverse("course_list"))
        return HttpResponseRedirect(reverse("courseregistration_list"))


class UpdateCourseRegistration(ManageRegistrationMixin, View):
    """Updates a course registration"""

    @staticmethod
    def price_inputs(registration, selected_sessions):
        """Everything the fee of a registration depends on"""
        return (
            frozenset(session.pk for session in selected_sessions),
            registration.payment_method or constants.BANK,
            registration.dan_member,
            registration.discount,
            registration.accommodation_option_id,
        )

    def get_form_kwargs(self, registration):
        user_profile = registration.user.profile if registration.user else None
        return {
            "instance": registration,
            "course": registration.course,
            "user_profile": user_profile,
        }

    def get_guest_initial(self, registration):
        """Guest registrations store the dojo's display name; map it back to
        the form's choice, or to 'other' for free-text dojos"""
        if registration.user:
            return {}
        dojo_key = utils.get_tuple_key(constants.DOJO_CHOICES, registration.dojo)
        if dojo_key:
            return {"dojo": dojo_key}
        return {"dojo": "other", "other_dojo": registration.dojo}

    def render_form(self, request, registration, registration_form):
        try:
            context = prepare_context(registration.course, registration_form)
        except ValueError as e:
            messages.error(request, str(e))
            return HttpResponseRedirect(self.get_overview_url(registration))
        context["overview_url"] = self.get_overview_url(registration)
        return render(request, "update_courseregistration.html", context)

    def get(self, request, **kwargs):
        registration = self.get_registration()
        refused = self.refuse_if_started(registration)
        if refused:
            return refused

        course = registration.course

        # Update dan preparation flag if needed
        if course.course_type in constants.DAN_PREPARATION_COURSES:
            course.update_has_dan_preparation()
            course.save()

        registration_form = forms.CourseRegistrationForm(
            **self.get_form_kwargs(registration),
            initial={
                "selected_sessions": registration.selected_sessions.all(),
                **self.get_guest_initial(registration),
            },
        )
        return self.render_form(request, registration, registration_form)

    def post(self, request, **kwargs):
        registration = self.get_registration()
        refused = self.refuse_if_started(registration)
        if refused:
            return refused

        course = registration.course
        # Before the form is bound: validating it updates the instance
        price_inputs_before = self.price_inputs(registration, registration.selected_sessions.all())

        registration_form = forms.CourseRegistrationForm(
            data=request.POST,
            **self.get_form_kwargs(registration),
        )

        if registration_form.is_valid():
            registration = registration_form.save(commit=False)
            selected_sessions = registration_form.cleaned_data.get(
                "selected_sessions")

            # If payment method is not provided, set default to bank transfer
            if not registration.payment_method:
                registration.payment_method = constants.BANK

            # Keep the stored fee unless something that affects the price changed,
            # so that later changes of prices or price rules don't alter it
            if self.price_inputs(registration, selected_sessions) != price_inputs_before:
                try:
                    registration.final_fee = registration.calculate_fees(
                        course, selected_sessions)
                except ValueError as e:
                    messages.error(request, str(e))
                    return self.render_form(request, registration, registration_form)
            registration.set_exam(registration.user)
            registration.save()

            registration.selected_sessions.set(selected_sessions)

            messages.info(
                request,
                _("You have successfully updated your registration for ") +
                f"{course.title}",
            )

            try:
                utils.send_registration_confirmation(request, registration, updated=True)
                utils.send_registration_notification(request, registration, updated=True)
            except SMTPException:
                messages.warning(
                    request,
                    _("The confirmation email for your updated registration could not be sent.")
                )

            return HttpResponseRedirect(self.get_overview_url(registration))

        if not registration_form.cleaned_data.get("selected_sessions"):
            messages.warning(
                request,
                _("Registration not submitted. Please select at least one session.")
            )

        return self.render_form(request, registration, registration_form)


class ExportCourseRegistrations(LoginRequiredMixin, UserPassesTestMixin, View):
    """Exports course registrations as a CSV file"""

    def test_func(self):
        return self.request.user.is_staff and self.request.user.groups.filter(name='Course Team').exists()

    def get(self, request, slug):
        queryset = CourseRegistration.objects.filter(course__slug=slug)
        if not queryset.exists():
            messages.warning(request, _(
                "No registrations found for this course."))
            return HttpResponseRedirect(reverse("home"))

        messages.success(request, _("Download started"))

        return render(request, 'export_redirect.html', {'slug': slug})

    def post(self, request, slug):
        queryset = CourseRegistration.objects.filter(course__slug=slug)
        if not queryset.exists():
            messages.warning(request, _(
                "No registrations found for this course."))
            return HttpResponseRedirect(reverse("home"))

        filename = f"csv_export_{slugify(slug)}_{date.today()}.csv"
        response = HttpResponse(content_type='text/csv')
        response['Content-Disposition'] = f'attachment; filename={filename}'

        writer = csv.writer(response)
        utils.write_registrations_csv(writer, queryset)

        return response


class SetRegistrationAttendenceStatus(LoginRequiredMixin, View):
    """Marks a Course Registrations as attended or not attended"""

    def get(self, request, pk):
        registration = get_object_or_404(CourseRegistration, pk=pk)
        if registration.user != request.user:
            raise PermissionDenied
        messages.warning(
            request,
            _("Please set the attendence status of registrations by clicking the button from the 'My Registrations' page.")
        )

        return HttpResponseRedirect(reverse("courseregistration_list"))

    def post(self, request, pk):
        registration = get_object_or_404(CourseRegistration, pk=pk)
        if registration.user != request.user:
            raise PermissionDenied

        if registration.attended != None:
            registration.attended = not registration.attended
        else:
            registration.attended = False

        registration.save()

        messages.success(
            request,
            _("Your registration for ") +
            registration.course.title + _(" has been updated.")
        )
        return HttpResponseRedirect(reverse("courseregistration_list"))
