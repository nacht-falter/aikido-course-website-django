from datetime import date, time, timedelta
from decimal import Decimal

from django.test import TestCase
from fees.testing import LegacyFeeMixin, legacy_fee_item

from courses.models import AccommodationOption, CourseSession, InternalCourse
from fees.models import Fee
from users.models import User, UserProfile

from .models import CourseRegistration


class TestCourseRegistrationFeeCalculation(LegacyFeeMixin, TestCase):
    """Tests for CourseRegistration fee calculation logic"""

    def setUp(self):
        """Set up common test data"""
        # Create test user
        self.user = User.objects.create_user(
            username="testuser",
            password="testpassword",
            email="test@example.com",
            first_name="Test",
            last_name="User",
        )
        self.user_profile = UserProfile.objects.create(
            user=self.user, dojo="Test Dojo", grade=3
        )

    def test_sensei_emmerson_dan_seminar_single_day(self):
        print("\ntest_sensei_emmerson_dan_seminar_single_day")
        # Create sensei_emmerson course with dan_seminar fee category
        course = InternalCourse.objects.create(
            title="Sensei Emmerson Dan Seminar",
            start_date=date.today(),
            end_date=date.today() + timedelta(days=2),
            course_type="sensei_emmerson",
            fee_category="dan_seminar",
        )

        # Create sessions on same day
        session1 = CourseSession.objects.create(
            title="Session 1",
            course=course,
            date=date.today(),
            start_time=time(10, 0),
            end_time=time(12, 0),
        )
        session2 = CourseSession.objects.create(
            title="Session 2",
            course=course,
            date=date.today(),
            start_time=time(14, 0),
            end_time=time(16, 0),
        )

        # Create fee
        legacy_fee_item(course=course, 
            course_type="sensei_emmerson",
            fee_category="dan_seminar",
            fee_type="single_day",
            amount=80.00,
        )

        # Create registration with single day selection
        registration = CourseRegistration.objects.create(
            user=self.user,
            course=course,
            payment_method=0,
            dan_member=False,
            accept_terms=True,
        )

        # Calculate fees
        selected_sessions = course.sessions.filter(id__in=[session1.id, session2.id])
        final_fee = registration.calculate_fees(course, selected_sessions)

        self.assertEqual(final_fee, 80.00)

    def test_sensei_emmerson_entire_course_with_dan_prep(self):
        print("\ntest_sensei_emmerson_entire_course_with_dan_prep")
        course = InternalCourse.objects.create(
            title="Sensei Emmerson Course",
            start_date=date.today(),
            end_date=date.today() + timedelta(days=2),
            course_type="sensei_emmerson",
            fee_category="regular",
            has_dan_preparation=True,
        )

        # Create sessions
        session1 = CourseSession.objects.create(
            title="Session 1",
            course=course,
            date=date.today(),
            start_time=time(10, 0),
            end_time=time(12, 0),
        )
        session2 = CourseSession.objects.create(
            title="DAN Session",
            course=course,
            date=date.today() + timedelta(days=1),
            start_time=time(10, 0),
            end_time=time(12, 0),
            is_dan_preparation=True,
        )

        # Create fee
        legacy_fee_item(course=course, 
            course_type="sensei_emmerson",
            fee_category="regular",
            fee_type="entire_course_dan_preparation",
            amount=150.00,
        )

        registration = CourseRegistration.objects.create(
            user=self.user,
            course=course,
            payment_method=0,
            dan_member=False,
            accept_terms=True,
        )

        # Select all sessions
        selected_sessions = course.sessions.all()
        final_fee = registration.calculate_fees(course, selected_sessions)

        self.assertEqual(final_fee, 150.00)

    def test_sensei_emmerson_entire_course_without_dan_prep(self):
        print("\ntest_sensei_emmerson_entire_course_without_dan_prep")
        course = InternalCourse.objects.create(
            title="Sensei Emmerson Course",
            start_date=date.today(),
            end_date=date.today() + timedelta(days=2),
            course_type="sensei_emmerson",
            fee_category="regular",
            has_dan_preparation=True,
        )

        session1 = CourseSession.objects.create(
            title="Session 1",
            course=course,
            date=date.today(),
            start_time=time(10, 0),
            end_time=time(12, 0),
        )
        session2 = CourseSession.objects.create(
            title="DAN Session",
            course=course,
            date=date.today() + timedelta(days=1),
            start_time=time(10, 0),
            end_time=time(12, 0),
            is_dan_preparation=True,
        )

        # Create fee for entire course without DAN prep
        legacy_fee_item(course=course, 
            course_type="sensei_emmerson",
            fee_category="regular",
            fee_type="entire_course",
            amount=120.00,
        )

        registration = CourseRegistration.objects.create(
            user=self.user,
            course=course,
            payment_method=0,
            dan_member=False,
            accept_terms=True,
        )

        # Select only non-DAN sessions
        selected_sessions = course.sessions.filter(is_dan_preparation=False)
        final_fee = registration.calculate_fees(course, selected_sessions)

        self.assertEqual(final_fee, 120.00)

    def test_partial_regular_sessions_in_dan_prep_course_charged_per_session(self):
        print("\ntest_partial_regular_sessions_in_dan_prep_course_charged_per_session")
        for course_type in ("sensei_emmerson", "external_teacher"):
            with self.subTest(course_type=course_type):
                course = InternalCourse.objects.create(
                    title=f"{course_type} course",
                    start_date=date.today(),
                    end_date=date.today() + timedelta(days=1),
                    course_type=course_type,
                    fee_category="regular",
                )
                regular = [
                    CourseSession.objects.create(
                        title=f"Session {i}",
                        course=course,
                        date=date.today(),
                        start_time=time(10 + i, 0),
                        end_time=time(11 + i, 0),
                    )
                    for i in range(3)
                ]
                CourseSession.objects.create(
                    title="DAN Session",
                    course=course,
                    date=date.today() + timedelta(days=1),
                    start_time=time(10, 0),
                    end_time=time(12, 0),
                    is_dan_preparation=True,
                )
                course.refresh_from_db()
                self.assertTrue(course.has_dan_preparation)

                legacy_fee_item(course=course, course_type=course_type, fee_category="regular",
                                   fee_type="single_session", amount=10)
                legacy_fee_item(course=course, course_type=course_type, fee_category="regular",
                                   fee_type="entire_course", amount=50)

                registration = CourseRegistration(
                    course=course, payment_method=0, dan_member=True)

                one = course.sessions.filter(pk=regular[0].pk)
                two = course.sessions.filter(pk__in=[regular[0].pk, regular[1].pk])
                all_regular = course.sessions.filter(is_dan_preparation=False)

                self.assertEqual(registration.calculate_price(course, one).item_type, "unit")
                self.assertEqual(registration.calculate_fees(course, one), 10.00)
                self.assertEqual(registration.calculate_fees(course, two), 20.00)
                self.assertEqual(registration.calculate_price(course, all_regular).item_type, "entire")
                self.assertEqual(registration.calculate_fees(course, all_regular), 50.00)

    def test_sensei_emmerson_single_session(self):
        print("\ntest_sensei_emmerson_single_session")
        course = InternalCourse.objects.create(
            title="Sensei Emmerson Course",
            start_date=date.today(),
            end_date=date.today() + timedelta(days=2),
            course_type="sensei_emmerson",
            fee_category="regular",
        )

        session1 = CourseSession.objects.create(
            title="Session 1",
            course=course,
            date=date.today(),
            start_time=time(10, 0),
            end_time=time(12, 0),
        )
        session2 = CourseSession.objects.create(
            title="Session 2",
            course=course,
            date=date.today() + timedelta(days=1),
            start_time=time(10, 0),
            end_time=time(12, 0),
        )

        # Create fee for single session
        legacy_fee_item(course=course, 
            course_type="sensei_emmerson",
            fee_category="regular",
            fee_type="single_session",
            amount=40.00,
        )

        registration = CourseRegistration.objects.create(
            user=self.user,
            course=course,
            payment_method=0,
            dan_member=False,
            accept_terms=True,
        )

        # Select only one session
        selected_sessions = course.sessions.filter(id=session1.id)
        final_fee = registration.calculate_fees(course, selected_sessions)

        self.assertEqual(final_fee, 40.00)

    def test_hombu_dojo_single_day(self):
        print("\ntest_hombu_dojo_single_day")
        course = InternalCourse.objects.create(
            title="Hombu Dojo Course",
            start_date=date.today(),
            end_date=date.today() + timedelta(days=2),
            course_type="hombu_dojo",
            fee_category="regular",
        )

        session1 = CourseSession.objects.create(
            title="Session 1",
            course=course,
            date=date.today(),
            start_time=time(10, 0),
            end_time=time(12, 0),
        )
        session2 = CourseSession.objects.create(
            title="Session 2",
            course=course,
            date=date.today() + timedelta(days=1),
            start_time=time(10, 0),
            end_time=time(12, 0),
        )

        # Create fee for single day (hombu_dojo uses single_day fee_type when single_day=True)
        legacy_fee_item(course=course, 
            course_type="hombu_dojo",
            fee_category="regular",
            fee_type="single_day",
            amount=100.00,
        )

        registration = CourseRegistration.objects.create(
            user=self.user,
            course=course,
            payment_method=0,
            dan_member=False,
            accept_terms=True,
        )

        # Select only one session (single day)
        selected_sessions = course.sessions.filter(id=session1.id)
        final_fee = registration.calculate_fees(course, selected_sessions)

        self.assertEqual(final_fee, 100.00)

    def test_hombu_dojo_entire_course(self):
        print("\ntest_hombu_dojo_entire_course")
        course = InternalCourse.objects.create(
            title="Hombu Dojo Entire Course",
            start_date=date.today(),
            end_date=date.today() + timedelta(days=2),
            course_type="hombu_dojo",
            fee_category="regular",
        )

        session1 = CourseSession.objects.create(
            title="Session 1",
            course=course,
            date=date.today(),
            start_time=time(10, 0),
            end_time=time(12, 0),
        )
        session2 = CourseSession.objects.create(
            title="Session 2",
            course=course,
            date=date.today() + timedelta(days=1),
            start_time=time(10, 0),
            end_time=time(12, 0),
        )

        # Create fee for entire course
        legacy_fee_item(course=course, 
            course_type="hombu_dojo",
            fee_category="regular",
            fee_type="entire_course",
            amount=150.00,
        )

        registration = CourseRegistration.objects.create(
            user=self.user,
            course=course,
            payment_method=0,
            dan_member=False,
            accept_terms=True,
        )

        # Select all sessions (entire course)
        selected_sessions = course.sessions.all()
        final_fee = registration.calculate_fees(course, selected_sessions)

        self.assertEqual(final_fee, 150.00)

    def test_external_teacher_dan_seminar(self):
        print("\ntest_external_teacher_dan_seminar")
        course = InternalCourse.objects.create(
            title="External Teacher Dan Seminar",
            start_date=date.today(),
            end_date=date.today() + timedelta(days=1),
            course_type="external_teacher",
            fee_category="dan_seminar",
        )

        session = CourseSession.objects.create(
            title="Session",
            course=course,
            date=date.today(),
            start_time=time(10, 0),
            end_time=time(12, 0),
        )

        # Create fee for single session
        legacy_fee_item(course=course, 
            course_type="external_teacher",
            fee_category="dan_seminar",
            fee_type="single_session",
            amount=30.00,
        )

        registration = CourseRegistration.objects.create(
            user=self.user,
            course=course,
            payment_method=0,
            dan_member=False,
            accept_terms=True,
        )

        selected_sessions = course.sessions.all()
        final_fee = registration.calculate_fees(course, selected_sessions)

        self.assertEqual(final_fee, 30.00)

    def test_external_teacher_entire_course_without_dan_prep(self):
        print("\ntest_external_teacher_entire_course_without_dan_prep")
        course = InternalCourse.objects.create(
            title="External Teacher Course",
            start_date=date.today(),
            end_date=date.today() + timedelta(days=2),
            course_type="external_teacher",
            fee_category="regular",
            has_dan_preparation=True,
        )

        session1 = CourseSession.objects.create(
            title="Session 1",
            course=course,
            date=date.today(),
            start_time=time(10, 0),
            end_time=time(12, 0),
        )
        session2 = CourseSession.objects.create(
            title="DAN Session",
            course=course,
            date=date.today() + timedelta(days=1),
            start_time=time(10, 0),
            end_time=time(12, 0),
            is_dan_preparation=True,
        )

        # Create fee for entire course without DAN prep
        legacy_fee_item(course=course, 
            course_type="external_teacher",
            fee_category="regular",
            fee_type="entire_course",
            amount=120.00,
        )

        registration = CourseRegistration.objects.create(
            user=self.user,
            course=course,
            payment_method=0,
            dan_member=False,
            accept_terms=True,
        )

        # Select only non-DAN sessions (entire course without DAN prep)
        selected_sessions = course.sessions.filter(is_dan_preparation=False)
        final_fee = registration.calculate_fees(course, selected_sessions)

        self.assertEqual(final_fee, 120.00)

    def test_external_teacher_single_session(self):
        print("\ntest_external_teacher_single_session")
        course = InternalCourse.objects.create(
            title="External Teacher Course",
            start_date=date.today(),
            end_date=date.today() + timedelta(days=2),
            course_type="external_teacher",
            fee_category="regular",
        )

        session1 = CourseSession.objects.create(
            title="Session 1",
            course=course,
            date=date.today(),
            start_time=time(10, 0),
            end_time=time(12, 0),
        )
        session2 = CourseSession.objects.create(
            title="Session 2",
            course=course,
            date=date.today() + timedelta(days=1),
            start_time=time(10, 0),
            end_time=time(12, 0),
        )

        # Create fee for single session
        legacy_fee_item(course=course, 
            course_type="external_teacher",
            fee_category="regular",
            fee_type="single_session",
            amount=35.00,
        )

        registration = CourseRegistration.objects.create(
            user=self.user,
            course=course,
            payment_method=0,
            dan_member=False,
            accept_terms=True,
        )

        # Select only one session
        selected_sessions = course.sessions.filter(id=session1.id)
        final_fee = registration.calculate_fees(course, selected_sessions)

        self.assertEqual(final_fee, 35.00)

    def test_dan_bw_teacher_single_session(self):
        print("\ntest_dan_bw_teacher_single_session")
        course = InternalCourse.objects.create(
            title="DAN BW Teacher Course",
            start_date=date.today(),
            end_date=date.today(),
            course_type="dan_bw_teacher",
            fee_category="regular",
        )

        session = CourseSession.objects.create(
            title="Session",
            course=course,
            date=date.today(),
            start_time=time(10, 0),
            end_time=time(12, 0),
        )

        # Create fee for single session
        legacy_fee_item(course=course, 
            course_type="dan_bw_teacher",
            fee_category="regular",
            fee_type="single_session",
            amount=25.00,
        )

        registration = CourseRegistration.objects.create(
            user=self.user,
            course=course,
            payment_method=0,
            dan_member=False,
            accept_terms=True,
        )

        selected_sessions = course.sessions.all()
        final_fee = registration.calculate_fees(course, selected_sessions)

        self.assertEqual(final_fee, 25.00)

    def test_other_course_single_session(self):
        print("\ntest_other_course_single_session")
        course = InternalCourse.objects.create(
            title="Other Course",
            start_date=date.today(),
            end_date=date.today() + timedelta(days=1),
            course_type="other",
            fee_category="other",
        )

        session1 = CourseSession.objects.create(
            title="Session 1",
            course=course,
            date=date.today(),
            start_time=time(10, 0),
            end_time=time(12, 0),
        )
        session2 = CourseSession.objects.create(
            title="Session 2",
            course=course,
            date=date.today() + timedelta(days=1),
            start_time=time(10, 0),
            end_time=time(12, 0),
        )

        legacy_fee_item(course=course, 
            course_type="other",
            fee_category="other",
            fee_type="single_session",
            amount=Decimal("20.00"),
        )
        legacy_fee_item(course=course, 
            course_type="other",
            fee_category="other",
            fee_type="entire_course",
            amount=Decimal("35.00"),
        )

        registration = CourseRegistration.objects.create(
            user=self.user,
            course=course,
            payment_method=0,
            dan_member=True,
            accept_terms=True,
        )

        # One session selected: charged per session
        selected_sessions = course.sessions.filter(id=session1.id)
        self.assertEqual(registration.calculate_fees(course, selected_sessions), 20.00)

        # All sessions selected: flat entire_course fee
        selected_sessions = course.sessions.all()
        self.assertEqual(registration.calculate_fees(course, selected_sessions), 35.00)

    def test_other_course_price_override(self):
        print("\ntest_other_course_price_override")
        course = InternalCourse.objects.create(
            title="Other Course with Override",
            start_date=date.today(),
            end_date=date.today() + timedelta(days=2),
            course_type="other",
            fee_category="other",
        )

        legacy_fee_item(course=course, 
            course_type="other",
            fee_category="other",
            fee_type="single_session",
            amount=Decimal("20.00"),
        )
        legacy_fee_item(course=course, 
            course_type="other",
            fee_category="other",
            fee_type="entire_course",
            amount=Decimal("50.00"),
        )

        standard_session = CourseSession.objects.create(
            title="Standard Session",
            course=course,
            date=date.today(),
            start_time=time(10, 0),
            end_time=time(12, 0),
        )
        overridden_session = CourseSession.objects.create(
            title="Overridden Session",
            course=course,
            date=date.today() + timedelta(days=1),
            start_time=time(10, 0),
            end_time=time(12, 0),
            price_override=Decimal("5.00"),
        )
        # Third session ensures selecting the first two doesn't trigger entire_course
        CourseSession.objects.create(
            title="Third Session",
            course=course,
            date=date.today() + timedelta(days=2),
            start_time=time(10, 0),
            end_time=time(12, 0),
        )

        registration = CourseRegistration.objects.create(
            user=self.user,
            course=course,
            payment_method=0,
            dan_member=True,
            accept_terms=True,
        )

        selected_sessions = course.sessions.filter(
            id__in=[standard_session.id, overridden_session.id]
        )
        # 20.00 (standard) + 5.00 (override) = 25.00
        self.assertEqual(registration.calculate_fees(course, selected_sessions), 25.00)

    def test_children_entire_course(self):
        print("\ntest_children_entire_course")
        course = InternalCourse.objects.create(
            title="Children Course",
            start_date=date.today(),
            end_date=date.today() + timedelta(days=1),
            course_type="children",
            fee_category="regular",
        )

        session = CourseSession.objects.create(
            title="Session",
            course=course,
            date=date.today(),
            start_time=time(10, 0),
            end_time=time(12, 0),
        )

        # Create fee for entire course
        legacy_fee_item(course=course, 
            course_type="children",
            fee_category="regular",
            fee_type="entire_course",
            amount=25.00,
        )

        registration = CourseRegistration.objects.create(
            user=self.user,
            course=course,
            payment_method=0,
            dan_member=False,
            accept_terms=True,
        )

        selected_sessions = course.sessions.all()
        final_fee = registration.calculate_fees(course, selected_sessions)

        self.assertEqual(final_fee, 25.00)

    def test_family_reunion_entire_course_with_dan(self):
        print("\ntest_family_reunion_entire_course_with_dan")
        course = InternalCourse.objects.create(
            title="Family Reunion",
            start_date=date.today(),
            end_date=date.today() + timedelta(days=2),
            course_type="family_reunion",
            fee_category="family_reunion",
        )

        # Create sessions on different days
        session1 = CourseSession.objects.create(
            title="Session Day 1",
            course=course,
            date=date.today(),
            start_time=time(10, 0),
            end_time=time(12, 0),
        )
        session2 = CourseSession.objects.create(
            title="DAN Session Day 2",
            course=course,
            date=date.today() + timedelta(days=1),
            start_time=time(10, 0),
            end_time=time(12, 0),
            is_dan_preparation=True,
        )

        # Create fee
        legacy_fee_item(course=course, 
            course_type="family_reunion",
            fee_category="family_reunion",
            fee_type="entire_course_with_dan_seminar",
            amount=200.00,
        )

        registration = CourseRegistration.objects.create(
            user=self.user,
            course=course,
            payment_method=0,
            dan_member=False,
            accept_terms=True,
        )

        # Select all sessions (covering all days)
        selected_sessions = course.sessions.all()
        final_fee = registration.calculate_fees(course, selected_sessions)

        self.assertEqual(final_fee, 200.00)

    def test_family_reunion_single_day_with_dan(self):
        print("\ntest_family_reunion_single_day_with_dan")
        course = InternalCourse.objects.create(
            title="Family Reunion",
            start_date=date.today(),
            end_date=date.today() + timedelta(days=2),
            course_type="family_reunion",
            fee_category="family_reunion",
        )

        # Create sessions on different days
        session1 = CourseSession.objects.create(
            title="Session Day 1",
            course=course,
            date=date.today(),
            start_time=time(10, 0),
            end_time=time(12, 0),
        )
        session2 = CourseSession.objects.create(
            title="DAN Session Day 2",
            course=course,
            date=date.today() + timedelta(days=1),
            start_time=time(10, 0),
            end_time=time(12, 0),
            is_dan_preparation=True,
        )
        session3 = CourseSession.objects.create(
            title="Session Day 3",
            course=course,
            date=date.today() + timedelta(days=2),
            start_time=time(10, 0),
            end_time=time(12, 0),
        )

        # Create fee for single day with DAN
        legacy_fee_item(course=course, 
            course_type="family_reunion",
            fee_category="family_reunion",
            fee_type="single_day_with_dan_seminar",
            amount=80.00,
        )

        registration = CourseRegistration.objects.create(
            user=self.user,
            course=course,
            payment_method=0,
            dan_member=False,
            accept_terms=True,
        )

        # Select only DAN session (one day)
        selected_sessions = course.sessions.filter(id=session2.id)
        final_fee = registration.calculate_fees(course, selected_sessions)

        self.assertEqual(final_fee, 80.00)

    def test_accommodation_fee_addition(self):
        print("\ntest_accommodation_fee_addition")
        course = InternalCourse.objects.create(
            title="Course with Accommodation",
            start_date=date.today(),
            end_date=date.today() + timedelta(days=1),
            course_type="external_teacher",
            fee_category="regular",
        )

        session = CourseSession.objects.create(
            title="Session",
            course=course,
            date=date.today(),
            start_time=time(10, 0),
            end_time=time(12, 0),
        )

        # Create accommodation option
        accommodation = AccommodationOption.objects.create(
            course=course, name="2 Nights", fee=50.00
        )

        # Create course fee (entire course since all sessions selected)
        legacy_fee_item(course=course, 
            course_type="external_teacher",
            fee_category="regular",
            fee_type="entire_course",
            amount=30.00,
        )

        registration = CourseRegistration.objects.create(
            user=self.user,
            course=course,
            payment_method=0,
            dan_member=False,
            accept_terms=True,
            accommodation_option=accommodation,
        )

        selected_sessions = course.sessions.all()
        final_fee = registration.calculate_fees(course, selected_sessions)

        # Should be course fee (30) + accommodation (50) = 80
        self.assertEqual(final_fee, 80.00)

    def test_cash_payment_extra_fee(self):
        print("\ntest_cash_payment_extra_fee")
        course = InternalCourse.objects.create(
            title="Cash Payment Course",
            start_date=date.today(),
            end_date=date.today() + timedelta(days=1),
            course_type="external_teacher",
            fee_category="regular",
        )

        session = CourseSession.objects.create(
            title="Session",
            course=course,
            date=date.today(),
            start_time=time(10, 0),
            end_time=time(12, 0),
        )

        # Create fee with cash extra
        legacy_fee_item(course=course, 
            course_type="external_teacher",
            fee_category="regular",
            fee_type="entire_course",
            amount=100.00,
            extra_fee_cash=5.00,
        )

        # Registration with cash payment (payment_method=1)
        registration = CourseRegistration.objects.create(
            user=self.user,
            course=course,
            payment_method=1,  # Cash
            dan_member=True,  # To avoid external fee
            accept_terms=True,
        )

        selected_sessions = course.sessions.all()
        final_fee = registration.calculate_fees(course, selected_sessions)

        # Should be base (100) + cash extra (5) = 105
        self.assertEqual(final_fee, 105.00)

    def test_non_dan_member_external_fee(self):
        print("\ntest_non_dan_member_external_fee")
        course = InternalCourse.objects.create(
            title="External Fee Course",
            start_date=date.today(),
            end_date=date.today() + timedelta(days=1),
            course_type="external_teacher",
            fee_category="regular",
        )

        session = CourseSession.objects.create(
            title="Session",
            course=course,
            date=date.today(),
            start_time=time(10, 0),
            end_time=time(12, 0),
        )

        # Create fee with external extra
        legacy_fee_item(course=course, 
            course_type="external_teacher",
            fee_category="regular",
            fee_type="entire_course",
            amount=100.00,
            extra_fee_external=10.00,
        )

        # Registration with non-DAN-member (dan_member=False)
        registration = CourseRegistration.objects.create(
            user=self.user,
            course=course,
            payment_method=0,  # Bank to avoid cash fee
            dan_member=False,  # Not a DAN member
            accept_terms=True,
        )

        selected_sessions = course.sessions.all()
        final_fee = registration.calculate_fees(course, selected_sessions)

        # Should be base (100) + external (10) = 110
        self.assertEqual(final_fee, 110.00)

    def test_dan_member_no_external_fee(self):
        print("\ntest_dan_member_no_external_fee")
        course = InternalCourse.objects.create(
            title="DAN Member Course",
            start_date=date.today(),
            end_date=date.today() + timedelta(days=1),
            course_type="external_teacher",
            fee_category="regular",
        )

        session = CourseSession.objects.create(
            title="Session",
            course=course,
            date=date.today(),
            start_time=time(10, 0),
            end_time=time(12, 0),
        )

        # Create fee with external extra
        legacy_fee_item(course=course, 
            course_type="external_teacher",
            fee_category="regular",
            fee_type="entire_course",
            amount=100.00,
            extra_fee_external=10.00,
        )

        # Registration with DAN member (dan_member=True)
        registration = CourseRegistration.objects.create(
            user=self.user,
            course=course,
            payment_method=0,
            dan_member=True,  # Is a DAN member
            accept_terms=True,
        )

        selected_sessions = course.sessions.all()
        final_fee = registration.calculate_fees(course, selected_sessions)

        # Should be base (100) only, no external fee
        self.assertEqual(final_fee, 100.00)

    def test_cash_and_non_dan_member_combined(self):
        print("\ntest_cash_and_non_dan_member_combined")
        course = InternalCourse.objects.create(
            title="Combined Extras Course",
            start_date=date.today(),
            end_date=date.today() + timedelta(days=1),
            course_type="external_teacher",
            fee_category="regular",
        )

        session = CourseSession.objects.create(
            title="Session",
            course=course,
            date=date.today(),
            start_time=time(10, 0),
            end_time=time(12, 0),
        )

        # Create fee with both extras
        legacy_fee_item(course=course, 
            course_type="external_teacher",
            fee_category="regular",
            fee_type="entire_course",
            amount=100.00,
            extra_fee_cash=5.00,
            extra_fee_external=10.00,
        )

        # Registration with both cash and non-DAN-member
        registration = CourseRegistration.objects.create(
            user=self.user,
            course=course,
            payment_method=1,  # Cash
            dan_member=False,  # Not a DAN member
            accept_terms=True,
        )

        selected_sessions = course.sessions.all()
        final_fee = registration.calculate_fees(course, selected_sessions)

        # Should be base (100) + cash (5) + external (10) = 115
        self.assertEqual(final_fee, 115.00)

    def test_discount_application(self):
        print("\ntest_discount_application")
        course = InternalCourse.objects.create(
            title="Discount Course",
            start_date=date.today(),
            end_date=date.today() + timedelta(days=1),
            course_type="external_teacher",
            fee_category="regular",
        )

        session = CourseSession.objects.create(
            title="Session",
            course=course,
            date=date.today(),
            start_time=time(10, 0),
            end_time=time(12, 0),
        )

        # Create fee
        legacy_fee_item(course=course, 
            course_type="external_teacher",
            fee_category="regular",
            fee_type="entire_course",
            amount=100.00,
        )
        course.fee.discount_percentage = 20
        course.fee.save()

        # Registration with discount=True
        registration = CourseRegistration.objects.create(
            user=self.user,
            course=course,
            payment_method=0,
            dan_member=True,
            accept_terms=True,
            discount=True,  # Apply discount
        )

        selected_sessions = course.sessions.all()
        final_fee = registration.calculate_fees(course, selected_sessions)

        # Should be base (100) * 0.8 = 80
        self.assertEqual(final_fee, 80.00)

    def test_discount_with_extras(self):
        print("\ntest_discount_with_extras")
        course = InternalCourse.objects.create(
            title="Discount with Extras Course",
            start_date=date.today(),
            end_date=date.today() + timedelta(days=1),
            course_type="external_teacher",
            fee_category="regular",
        )

        session = CourseSession.objects.create(
            title="Session",
            course=course,
            date=date.today(),
            start_time=time(10, 0),
            end_time=time(12, 0),
        )

        # Create fee with extras
        legacy_fee_item(course=course, 
            course_type="external_teacher",
            fee_category="regular",
            fee_type="entire_course",
            amount=100.00,
            extra_fee_cash=5.00,
            extra_fee_external=10.00,
        )
        course.fee.discount_percentage = 20
        course.fee.save()

        # Registration with discount and extras
        registration = CourseRegistration.objects.create(
            user=self.user,
            course=course,
            payment_method=1,  # Cash
            dan_member=False,  # Not DAN member
            accept_terms=True,
            discount=True,  # Apply discount
        )

        selected_sessions = course.sessions.all()
        final_fee = registration.calculate_fees(course, selected_sessions)

        # Discount applies to total including extras: (100 + 5 + 10) * 0.8 = 92
        self.assertEqual(final_fee, 92.00)

    def test_accommodation_not_discounted(self):
        print("\ntest_accommodation_not_discounted")
        course = InternalCourse.objects.create(
            title="Accommodation Discount Course",
            start_date=date.today(),
            end_date=date.today() + timedelta(days=1),
            course_type="external_teacher",
            fee_category="regular",
        )

        session = CourseSession.objects.create(
            title="Session",
            course=course,
            date=date.today(),
            start_time=time(10, 0),
            end_time=time(12, 0),
        )

        # Create accommodation option
        accommodation = AccommodationOption.objects.create(
            course=course, name="2 Nights", fee=50.00
        )

        # Create fee
        legacy_fee_item(course=course, 
            course_type="external_teacher",
            fee_category="regular",
            fee_type="entire_course",
            amount=100.00,
        )
        course.fee.discount_percentage = 20
        course.fee.save()

        # Registration with discount and accommodation
        registration = CourseRegistration.objects.create(
            user=self.user,
            course=course,
            payment_method=0,
            dan_member=True,
            accept_terms=True,
            discount=True,  # Apply discount
            accommodation_option=accommodation,
        )

        selected_sessions = course.sessions.all()
        final_fee = registration.calculate_fees(course, selected_sessions)

        # Discount on course fee only: (100 * 0.8) + 50 = 130
        # Accommodation is NOT discounted
        self.assertEqual(final_fee, 130.00)


class TestCourseRegistrationErrorHandling(LegacyFeeMixin, TestCase):
    """Tests for fee calculation error handling"""

    def setUp(self):
        self.user = User.objects.create_user(
            username="testuser",
            password="testpassword",
            email="test@example.com",
        )
        self.user_profile = UserProfile.objects.create(user=self.user, dojo="Test Dojo")

    def test_calculate_fees_raises_error_when_fee_not_found_single_session(self):
        print("\ntest_calculate_fees_raises_error_when_fee_not_found_single_session")
        course = InternalCourse.objects.create(
            title="Course",
            start_date=date.today(),
            end_date=date.today(),
            course_type="external_teacher",
            fee_category="regular",
        )

        session = CourseSession.objects.create(
            title="Session",
            course=course,
            date=date.today(),
            start_time=time(10, 0),
            end_time=time(12, 0),
        )

        registration = CourseRegistration.objects.create(
            user=self.user,
            course=course,
            payment_method=0,
            dan_member=False,
            accept_terms=True,
        )

        selected_sessions = course.sessions.all()

        # Should raise ValueError because no fee exists
        with self.assertRaises(ValueError):
            registration.calculate_fees(course, selected_sessions)

    def test_calculate_fees_raises_error_when_fee_not_found_family_reunion(self):
        print("\ntest_calculate_fees_raises_error_when_fee_not_found_family_reunion")
        course = InternalCourse.objects.create(
            title="Family Reunion",
            start_date=date.today(),
            end_date=date.today() + timedelta(days=1),
            course_type="family_reunion",
            fee_category="family_reunion",
        )

        session = CourseSession.objects.create(
            title="Session",
            course=course,
            date=date.today(),
            start_time=time(10, 0),
            end_time=time(12, 0),
        )

        registration = CourseRegistration.objects.create(
            user=self.user,
            course=course,
            payment_method=0,
            dan_member=False,
            accept_terms=True,
        )

        selected_sessions = course.sessions.filter(id=session.id)

        # Should raise ValueError because no fee exists
        with self.assertRaises(ValueError):
            registration.calculate_fees(course, selected_sessions)

    def test_calculate_fees_raises_error_when_fee_not_found_entire_course(self):
        print("\ntest_calculate_fees_raises_error_when_fee_not_found_entire_course")
        course = InternalCourse.objects.create(
            title="Children Course",
            start_date=date.today(),
            end_date=date.today(),
            course_type="children",
            fee_category="regular",
        )

        session = CourseSession.objects.create(
            title="Session",
            course=course,
            date=date.today(),
            start_time=time(10, 0),
            end_time=time(12, 0),
        )

        registration = CourseRegistration.objects.create(
            user=self.user,
            course=course,
            payment_method=0,
            dan_member=False,
            accept_terms=True,
        )

        selected_sessions = course.sessions.all()

        # Should raise ValueError because no fee exists
        with self.assertRaises(ValueError):
            registration.calculate_fees(course, selected_sessions)


class TestCourseRegistrationGuestUser(LegacyFeeMixin, TestCase):
    """Tests for guest user registration"""

    def test_set_exam_for_guest_user(self):
        print("\ntest_set_exam_for_guest_user")
        course = InternalCourse.objects.create(
            title="Course",
            start_date=date.today(),
            end_date=date.today(),
            course_type="external_teacher",
            fee_category="regular",
        )

        # Create guest registration (no user)
        registration = CourseRegistration.objects.create(
            course=course,
            first_name="Guest",
            last_name="User",
            email="guest@example.com",
            grade=3,  # Less than 6
            exam=True,
            payment_method=0,
            accept_terms=True,
        )

        # Call set_exam
        registration.set_exam()

        # Should set exam_grade to grade + 1
        self.assertEqual(registration.exam_grade, 4)

    def test_set_exam_for_guest_user_max_grade(self):
        print("\ntest_set_exam_for_guest_user_max_grade")
        course = InternalCourse.objects.create(
            title="Course",
            start_date=date.today(),
            end_date=date.today(),
            course_type="external_teacher",
            fee_category="regular",
        )

        # Create guest registration with grade >= 6
        registration = CourseRegistration.objects.create(
            course=course,
            first_name="Guest",
            last_name="User",
            email="guest@example.com",
            grade=6,  # Max grade
            exam=True,
            payment_method=0,
            accept_terms=True,
        )

        # Call set_exam
        registration.set_exam()

        # Should set exam to False
        self.assertFalse(registration.exam)

    def test_set_exam_for_registered_user(self):
        print("\ntest_set_exam_for_registered_user")
        course = InternalCourse.objects.create(
            title="Course",
            start_date=date.today(),
            end_date=date.today(),
            course_type="external_teacher",
            fee_category="regular",
        )

        # Create user with grade < 6
        user = User.objects.create_user(
            username="examuser",
            password="testpassword",
            email="exam@example.com",
        )
        user_profile = UserProfile.objects.create(user=user, dojo="Test Dojo", grade=4)

        # Create registration for user
        registration = CourseRegistration.objects.create(
            user=user,
            course=course,
            exam=True,
            payment_method=0,
            accept_terms=True,
        )

        # Call set_exam with user parameter
        registration.set_exam(user=user)

        # Should set exam_grade to user's grade + 1
        self.assertEqual(registration.exam_grade, 5)

    def test_set_exam_for_registered_user_max_grade(self):
        print("\ntest_set_exam_for_registered_user_max_grade")
        course = InternalCourse.objects.create(
            title="Course",
            start_date=date.today(),
            end_date=date.today(),
            course_type="external_teacher",
            fee_category="regular",
        )

        # Create user with grade >= 6
        user = User.objects.create_user(
            username="maxgradeuser",
            password="testpassword",
            email="maxgrade@example.com",
        )
        user_profile = UserProfile.objects.create(user=user, dojo="Test Dojo", grade=6)

        # Create registration for user
        registration = CourseRegistration.objects.create(
            user=user,
            course=course,
            exam=True,
            payment_method=0,
            accept_terms=True,
        )

        # Call set_exam with user parameter
        registration.set_exam(user=user)

        # Should set exam to False (can't exam beyond grade 6)
        self.assertFalse(registration.exam)


class TestCourseRegistrationDisplayMethods(LegacyFeeMixin, TestCase):
    """Tests for display methods"""

    def setUp(self):
        self.user = User.objects.create_user(
            username="testuser",
            password="testpassword",
            email="test@example.com",
        )
        self.user_profile = UserProfile.objects.create(user=self.user, dojo="Test Dojo")

    def test_truncated_session_display_entire_course(self):
        print("\ntest_truncated_session_display_entire_course")
        course = InternalCourse.objects.create(
            title="Course",
            start_date=date.today(),
            end_date=date.today(),
            course_type="external_teacher",
            fee_category="regular",
        )

        session1 = CourseSession.objects.create(
            title="Session 1",
            course=course,
            date=date.today(),
            start_time=time(10, 0),
            end_time=time(12, 0),
        )
        session2 = CourseSession.objects.create(
            title="Session 2",
            course=course,
            date=date.today(),
            start_time=time(14, 0),
            end_time=time(16, 0),
        )

        registration = CourseRegistration.objects.create(
            user=self.user,
            course=course,
            payment_method=0,
            accept_terms=True,
        )
        registration.selected_sessions.add(session1, session2)

        display = registration.truncated_session_display()
        # Check for German translation "Ganzer Lehrgang" (Entire Course)
        self.assertIn("Ganzer Lehrgang", display)

    def test_truncated_session_display_truncated(self):
        print("\ntest_truncated_session_display_truncated")
        course = InternalCourse.objects.create(
            title="Course",
            start_date=date.today(),
            end_date=date.today(),
            course_type="external_teacher",
            fee_category="regular",
        )

        session1 = CourseSession.objects.create(
            title="Very Long Session Title That Will Definitely Be Truncated",
            course=course,
            date=date.today(),
            start_time=time(10, 0),
            end_time=time(12, 0),
        )
        session2 = CourseSession.objects.create(
            title="Session 2",
            course=course,
            date=date.today(),
            start_time=time(14, 0),
            end_time=time(16, 0),
        )

        registration = CourseRegistration.objects.create(
            user=self.user,
            course=course,
            payment_method=0,
            accept_terms=True,
        )
        # Only select one session
        registration.selected_sessions.add(session1)

        display = registration.truncated_session_display()
        # Should be truncated and contain "..."
        self.assertIn("...", display)

    def test_truncated_comment(self):
        print("\ntest_truncated_comment")
        course = InternalCourse.objects.create(
            title="Course",
            start_date=date.today(),
            end_date=date.today(),
            course_type="external_teacher",
            fee_category="regular",
        )

        registration = CourseRegistration.objects.create(
            user=self.user,
            course=course,
            payment_method=0,
            accept_terms=True,
            comment="This is a very long comment that should be truncated at 30 characters",
        )

        display = registration.truncated_comment()
        self.assertIn("...", display)

    def test_truncated_comment_short(self):
        print("\ntest_truncated_comment_short")
        course = InternalCourse.objects.create(
            title="Course",
            start_date=date.today(),
            end_date=date.today(),
            course_type="external_teacher",
            fee_category="regular",
        )

        registration = CourseRegistration.objects.create(
            user=self.user,
            course=course,
            payment_method=0,
            accept_terms=True,
            comment="Short comment",
        )

        display = registration.truncated_comment()
        self.assertNotIn("...", display)
        self.assertIn("Short comment", display)

    def test_truncated_comment_empty(self):
        print("\ntest_truncated_comment_empty")
        course = InternalCourse.objects.create(
            title="Course",
            start_date=date.today(),
            end_date=date.today(),
            course_type="external_teacher",
            fee_category="regular",
        )

        registration = CourseRegistration.objects.create(
            user=self.user,
            course=course,
            payment_method=0,
            accept_terms=True,
            comment="",  # Empty comment
        )

        display = registration.truncated_comment()
        self.assertEqual(display, "")

    def test_str_method(self):
        print("\ntest_str_method")
        course = InternalCourse.objects.create(
            title="Course",
            start_date=date.today(),
            end_date=date.today(),
            course_type="external_teacher",
            fee_category="regular",
        )

        registration = CourseRegistration.objects.create(
            user=self.user,
            course=course,
            payment_method=0,
            accept_terms=True,
        )

        # __str__ should return "first_name last_name"
        # The save method populates first_name and last_name from the user
        self.assertEqual(str(registration), f"{self.user.first_name} {self.user.last_name}")


class TestPriceOverride(LegacyFeeMixin, TestCase):
    """Tests for the session-level price override feature.

    Courses with per-session fees (dan_bw_teacher, sensei_emmerson,
    external_teacher) can have a price_override on individual sessions.
    When set, the override replaces the standard Fee lookup entirely.
    Cash and non-member surcharges do NOT apply to overridden sessions.
    The course-level discount still applies.
    """

    def setUp(self):
        self.user = User.objects.create_user(
            username="testuser",
            password="testpassword",
            email="test@example.com",
            first_name="Test",
            last_name="User",
        )
        UserProfile.objects.create(user=self.user, dojo="Test Dojo", grade=3)

        # dan_bw_teacher always uses single_session fee type, simplest to reason about
        self.course = InternalCourse.objects.create(
            title="DAN BW Teacher Course",
            start_date=date.today(),
            end_date=date.today() + timedelta(days=1),
            course_type="dan_bw_teacher",
            fee_category="regular",
        )
        legacy_fee_item(course=self.course, 
            course_type="dan_bw_teacher",
            fee_category="regular",
            fee_type="single_session",
            amount=Decimal("25.00"),
            extra_fee_cash=Decimal("5.00"),
            extra_fee_external=Decimal("10.00"),
        )
        # Registration: cash payment, non-member — so standard fee would be 25+5+10=40
        self.registration = CourseRegistration.objects.create(
            user=self.user,
            course=self.course,
            payment_method=1,  # Cash
            dan_member=False,
            accept_terms=True,
        )

    def _make_session(self, price_override=None, is_dan_preparation=False):
        return CourseSession.objects.create(
            title="Session",
            course=self.course,
            date=date.today(),
            start_time=time(10, 0),
            end_time=time(12, 0),
            price_override=price_override,
            is_dan_preparation=is_dan_preparation,
        )

    def test_override_replaces_standard_fee(self):
        print("\ntest_override_replaces_standard_fee")
        session = self._make_session(price_override=Decimal("15.00"))
        # setUp: cash payment (+5) and non-member (+10) surcharges apply on top
        final_fee = self.registration.calculate_fees(
            self.course, self.course.sessions.filter(id=session.id)
        )
        self.assertEqual(final_fee, 30.00)  # 15 (override) + 5 (cash) + 10 (non-member)

    def test_no_override_uses_standard_fee(self):
        print("\ntest_no_override_uses_standard_fee")
        session = self._make_session(price_override=None)
        final_fee = self.registration.calculate_fees(
            self.course, self.course.sessions.filter(id=session.id)
        )
        # 25 (base) + 5 (cash) + 10 (non-member) = 40
        self.assertEqual(final_fee, 40.00)

    def test_mixed_sessions_override_and_standard(self):
        print("\ntest_mixed_sessions_override_and_standard")
        overridden = self._make_session(price_override=Decimal("15.00"))
        standard = CourseSession.objects.create(
            title="Standard Session",
            course=self.course,
            date=date.today() + timedelta(days=1),
            start_time=time(10, 0),
            end_time=time(12, 0),
            price_override=None,
        )
        final_fee = self.registration.calculate_fees(
            self.course, self.course.sessions.all()
        )
        # 30.00 (override 15 + cash 5 + non-member 10) + 40.00 (standard 25+5+10) = 70.00
        self.assertEqual(final_fee, 70.00)

    def test_cash_surcharge_applied_to_overridden_session(self):
        print("\ntest_cash_surcharge_applied_to_overridden_session")
        # DAN member to isolate cash surcharge only
        self.registration.dan_member = True
        self.registration.save()
        session = self._make_session(price_override=Decimal("15.00"))
        # payment_method=1 (Cash) is set in setUp — extra_fee_cash=5 applies on top
        final_fee = self.registration.calculate_fees(
            self.course, self.course.sessions.filter(id=session.id)
        )
        self.assertEqual(final_fee, 20.00)  # 15 (override) + 5 (cash)

    def test_non_member_surcharge_applied_to_overridden_session(self):
        print("\ntest_non_member_surcharge_applied_to_overridden_session")
        # Switch to bank payment to isolate the non-member surcharge
        self.registration.payment_method = 0
        self.registration.save()
        session = self._make_session(price_override=Decimal("15.00"))
        # dan_member=False is set in setUp — extra_fee_external=10 applies on top
        final_fee = self.registration.calculate_fees(
            self.course, self.course.sessions.filter(id=session.id)
        )
        self.assertEqual(final_fee, 25.00)  # 15 (override) + 10 (non-member)

    def test_discount_applies_to_overridden_fee(self):
        print("\ntest_discount_applies_to_overridden_fee")
        self.course.fee.discount_percentage = 50
        self.course.fee.save()
        self.registration.discount = True
        self.registration.payment_method = 0
        self.registration.dan_member = True
        self.registration.save()

        session = self._make_session(price_override=Decimal("20.00"))
        final_fee = self.registration.calculate_fees(
            self.course, self.course.sessions.filter(id=session.id)
        )
        self.assertEqual(final_fee, 10.00)  # 20.00 * 0.5

    def test_zero_price_override(self):
        print("\ntest_zero_price_override")
        # Bank + DAN member so no surcharges — verifies zero override isn't skipped
        self.registration.payment_method = 0
        self.registration.dan_member = True
        self.registration.save()
        session = self._make_session(price_override=Decimal("0.00"))
        final_fee = self.registration.calculate_fees(
            self.course, self.course.sessions.filter(id=session.id)
        )
        self.assertEqual(final_fee, 0.00)

    def test_dan_preparation_session_with_price_override(self):
        print("\ntest_dan_preparation_session_with_price_override")
        # Use sensei_emmerson which supports dan preparation sessions
        course = InternalCourse.objects.create(
            title="Sensei Emmerson Course",
            start_date=date.today(),
            end_date=date.today() + timedelta(days=1),
            course_type="sensei_emmerson",
            fee_category="regular",
            has_dan_preparation=True,
        )
        legacy_fee_item(course=course, 
            course_type="sensei_emmerson",
            fee_category="regular",
            fee_type="single_session",
            amount=Decimal("30.00"),
        )
        legacy_fee_item(course=course, 
            course_type="sensei_emmerson",
            fee_category="regular",
            fee_type="single_session_dan_preparation",
            amount=Decimal("50.00"),
        )
        # A second regular session is needed so the dan prep session is not
        # treated as the "entire course" by get_fee_type()
        CourseSession.objects.create(
            title="Regular Session",
            course=course,
            date=date.today(),
            start_time=time(10, 0),
            end_time=time(12, 0),
        )
        dan_session = CourseSession.objects.create(
            title="Dan Preparation Session",
            course=course,
            date=date.today() + timedelta(days=1),
            start_time=time(10, 0),
            end_time=time(12, 0),
            is_dan_preparation=True,
            price_override=Decimal("20.00"),
        )
        registration = CourseRegistration.objects.create(
            user=self.user,
            course=course,
            payment_method=0,
            dan_member=True,
            accept_terms=True,
        )
        final_fee = registration.calculate_fees(
            course, course.sessions.filter(id=dan_session.id)
        )
        # Override should replace the single_session_dan_preparation fee (50.00)
        self.assertEqual(final_fee, 20.00)
