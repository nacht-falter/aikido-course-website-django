from datetime import date, time, timedelta
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from courses.models import AccommodationOption, CourseSession, InternalCourse
from danbw_website import constants
from fees import pricing
from fees.models import Fee, FeeItem
from users.models import User, UserProfile

from .models import CourseRegistration


def create_course(fee, slug="course", days=3, start=None, **kwargs):
    start = start or date.today() + timedelta(days=30)
    course = InternalCourse.objects.create(
        title=slug,
        slug=slug,
        start_date=start,
        end_date=start + timedelta(days=days - 1),
        registration_status=1,
        course_type="other",
        fee_category="other",
        discount_percentage=0,
        fee=fee,
        **kwargs,
    )
    sessions = [
        CourseSession.objects.create(
            title=f"Session {day}",
            course=course,
            date=start + timedelta(days=day),
            start_time=time(10),
            end_time=time(12),
        )
        for day in range(days)
    ]
    return course, sessions


class FeeTestCase(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="member", password="testpassword", email="member@example.com",
            first_name="Test", last_name="Member",
        )
        UserProfile.objects.create(user=self.user, dojo="AAR", grade=constants.SHODAN)
        self.client.force_login(self.user)

        # Black Belt Retreat: 80 EUR course fee, only as a whole, plus accommodation
        self.retreat_fee = Fee.objects.create(name="Retreat", billing_unit=pricing.COURSE)
        FeeItem.objects.create(fee=self.retreat_fee, item_type=pricing.ENTIRE, amount=80)
        self.retreat, self.retreat_sessions = create_course(self.retreat_fee, slug="retreat")
        self.full_board = AccommodationOption.objects.create(
            course=self.retreat, name="Accommodation & full board", fee=160)

        # Per session with member discount and a cap at the entire course price
        self.session_fee = Fee.objects.create(
            name="Per session", billing_unit=pricing.SESSION, cap_at_entire_course=True)
        FeeItem.objects.create(fee=self.session_fee, item_type=pricing.UNIT,
                               amount=10, extra_fee_cash=5, extra_fee_external=5)
        FeeItem.objects.create(fee=self.session_fee, item_type=pricing.ENTIRE,
                               amount=25, extra_fee_cash=15, extra_fee_external=10)
        self.course, self.sessions = create_course(self.session_fee, slug="per-session")


class TestEntireCourseFee(FeeTestCase):
    def test_sessions_are_fixed_and_accommodation_is_offered(self):
        print("\ntest_sessions_are_fixed_and_accommodation_is_offered")
        response = self.client.get(reverse("register_course", kwargs={"slug": "retreat"}))

        self.assertTrue(response.context["entire_course_only"])
        self.assertTrue(response.context["has_accommodation"])
        self.assertContains(response, 'id="id_accommodation_option"')
        self.assertNotContains(response, 'id="entire-course-without-dan-preparation"')
        for session in self.retreat_sessions:
            self.assertContains(
                response, f'<input type="hidden" name="selected_sessions" value="{session.id}"/>', html=True)

    def test_registration_books_all_sessions_and_adds_accommodation(self):
        print("\ntest_registration_books_all_sessions_and_adds_accommodation")
        self.client.post(reverse("register_course", kwargs={"slug": "retreat"}), {
            "selected_sessions": [self.retreat_sessions[0].id],
            "accommodation_option": self.full_board.id,
            "accept_terms": True,
            "payment_method": constants.BANK,
        })

        registration = CourseRegistration.objects.get(course=self.retreat, user=self.user)
        self.assertEqual(registration.final_fee, 240)
        self.assertEqual(registration.selected_sessions.count(), 3)

    def test_accommodation_is_required_when_offered(self):
        print("\ntest_accommodation_is_required_when_offered")
        response = self.client.post(reverse("register_course", kwargs={"slug": "retreat"}), {
            "selected_sessions": [s.id for s in self.retreat_sessions],
            "accept_terms": True,
            "payment_method": constants.BANK,
        })

        self.assertIn("accommodation_option", response.context["form"].errors)
        self.assertFalse(CourseRegistration.objects.filter(course=self.retreat).exists())

    def test_no_member_checkbox_without_surcharge_for_non_members(self):
        print("\ntest_no_member_checkbox_without_surcharge_for_non_members")
        response = self.client.get(reverse("register_course", kwargs={"slug": "retreat"}))
        self.assertFalse(response.context["has_member_discount"])
        self.assertNotContains(response, 'id="id_dan_member"')


class TestMemberDiscount(FeeTestCase):
    def test_member_checkbox_shown_when_fee_has_non_member_surcharge(self):
        print("\ntest_member_checkbox_shown_when_fee_has_non_member_surcharge")
        response = self.client.get(reverse("register_course", kwargs={"slug": "per-session"}))
        self.assertTrue(response.context["has_member_discount"])
        self.assertContains(response, 'id="id_dan_member"')

    def test_member_pays_member_price(self):
        print("\ntest_member_pays_member_price")
        self.client.post(reverse("register_course", kwargs={"slug": "per-session"}), {
            "selected_sessions": [self.sessions[0].id],
            "dan_member": True,
            "accept_terms": True,
            "payment_method": constants.BANK,
        })
        registration = CourseRegistration.objects.get(course=self.course, user=self.user)
        self.assertEqual(registration.final_fee, 10)



class TestDiscountFromFee(FeeTestCase):
    def test_discount_offered_with_percentage_of_fee(self):
        print("\ntest_discount_offered_with_percentage_of_fee")
        response = self.client.get(reverse("register_course", kwargs={"slug": "retreat"}))
        self.assertContains(response, 'id="discount-conditions"')
        response = self.client.get(reverse("course_price", kwargs={"slug": "retreat"}), {
            "selected_sessions": [self.retreat_sessions[0].id],
            "accommodation_option": self.full_board.id,
            "discount": "on",
        })
        # 50% (default) of the course fee only, accommodation is not discounted
        self.assertEqual(response.json()["total"], 200)

    def test_no_discount_when_fee_has_none(self):
        print("\ntest_no_discount_when_fee_has_none")
        self.retreat_fee.discount_percentage = 0
        self.retreat_fee.save()
        response = self.client.get(reverse("register_course", kwargs={"slug": "retreat"}))
        self.assertNotContains(response, 'id="discount-conditions"')
        response = self.client.get(reverse("course_price", kwargs={"slug": "retreat"}), {
            "selected_sessions": [self.retreat_sessions[0].id],
            "accommodation_option": self.full_board.id,
            "discount": "on",
        })
        self.assertEqual(response.json()["total"], 240)

class TestCoursePrice(FeeTestCase):
    def price(self, slug, **params):
        return self.client.get(reverse("course_price", kwargs={"slug": slug}), params)

    def test_price_of_single_sessions(self):
        print("\ntest_price_of_single_sessions")
        response = self.price("per-session", selected_sessions=[self.sessions[0].id, self.sessions[1].id],
                              payment_method=constants.BANK, dan_member="on")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["total"], 20)
        self.assertEqual(response.json()["label"], "2× Einzelne Einheit")

    def test_price_is_capped_at_entire_course(self):
        print("\ntest_price_is_capped_at_entire_course")
        # 2 sessions for non-members, cash: 2 * 20 = 40, entire course: 25 + 15 + 10 = 50
        response = self.price("per-session", selected_sessions=[self.sessions[0].id, self.sessions[1].id],
                              payment_method=constants.CASH)
        self.assertEqual(response.json()["total"], 40)
        # All sessions: entire course price
        response = self.price("per-session", selected_sessions=[s.id for s in self.sessions],
                              payment_method=constants.CASH)
        self.assertEqual(response.json()["total"], 50)

    def test_price_includes_accommodation(self):
        print("\ntest_price_includes_accommodation")
        response = self.price("retreat", selected_sessions=[self.retreat_sessions[0].id],
                              accommodation_option=self.full_board.id)
        self.assertEqual(response.json(), {
            "total": 240.0, "course_fee": 80.0, "accommodation_fee": 160.0, "label": "Ganzer Lehrgang"})

    def test_price_matches_stored_fee(self):
        print("\ntest_price_matches_stored_fee")
        selected = [self.sessions[0].id, self.sessions[2].id]
        shown = self.price("per-session", selected_sessions=selected, payment_method=constants.CASH).json()
        self.client.post(reverse("register_course", kwargs={"slug": "per-session"}), {
            "selected_sessions": selected,
            "accept_terms": True,
            "payment_method": constants.CASH,
        })
        registration = CourseRegistration.objects.get(course=self.course, user=self.user)
        self.assertEqual(Decimal(str(shown["total"])), registration.final_fee)

    def test_sessions_of_other_courses_are_ignored(self):
        print("\ntest_sessions_of_other_courses_are_ignored")
        response = self.price("per-session", selected_sessions=[self.retreat_sessions[0].id])
        self.assertEqual(response.status_code, 400)

    def test_invalid_parameters(self):
        print("\ntest_invalid_parameters")
        self.assertEqual(self.price("per-session", selected_sessions="x").status_code, 400)
        self.assertEqual(self.price("unknown").status_code, 404)


class TestUpdateKeepsStoredFee(FeeTestCase):
    def setUp(self):
        super().setUp()
        self.registration = CourseRegistration.objects.create(
            user=self.user,
            course=self.course,
            accept_terms=True,
            payment_method=constants.BANK,
            dan_member=True,
            final_fee=Decimal("10.00"),
            comment="old",
        )
        self.registration.selected_sessions.set([self.sessions[0]])
        # The price changes after the registration
        FeeItem.objects.filter(fee=self.session_fee, item_type=pricing.UNIT).update(amount=12)

    def update(self, **data):
        return self.client.post(
            reverse("update_courseregistration", kwargs={"pk": self.registration.pk}),
            {"selected_sessions": [self.sessions[0].id], "accept_terms": True,
             "payment_method": constants.BANK, "dan_member": True, **data},
        )

    def test_fee_kept_if_nothing_price_relevant_changes(self):
        print("\ntest_fee_kept_if_nothing_price_relevant_changes")
        self.update(comment="new")
        self.registration.refresh_from_db()
        self.assertEqual(self.registration.comment, "new")
        self.assertEqual(self.registration.final_fee, Decimal("10.00"))

    def test_fee_recalculated_if_booking_changes(self):
        print("\ntest_fee_recalculated_if_booking_changes")
        self.update(selected_sessions=[self.sessions[0].id, self.sessions[1].id])
        self.registration.refresh_from_db()
        self.assertEqual(self.registration.final_fee, Decimal("24.00"))

    def test_fee_recalculated_if_payment_method_changes(self):
        print("\ntest_fee_recalculated_if_payment_method_changes")
        self.update(payment_method=constants.CASH)
        self.registration.refresh_from_db()
        self.assertEqual(self.registration.final_fee, Decimal("17.00"))


class TestCourseNeedsFee(TestCase):
    def test_upcoming_course_without_fee_is_invalid(self):
        print("\ntest_upcoming_course_without_fee_is_invalid")
        from django.core.exceptions import ValidationError
        course = InternalCourse(title="x", course_type="other", fee_category="other",
                                start_date=date.today(), end_date=date.today() + timedelta(days=1))
        with self.assertRaises(ValidationError):
            course.clean()

    def test_past_course_without_fee_is_valid(self):
        print("\ntest_past_course_without_fee_is_valid")
        course = InternalCourse(title="x", course_type="other", fee_category="other",
                                start_date=date(2024, 1, 1), end_date=date(2024, 1, 2))
        course.clean()
