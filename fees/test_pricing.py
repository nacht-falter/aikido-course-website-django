import itertools
from datetime import date, timedelta
from decimal import Decimal

from django.test import SimpleTestCase

from . import pricing
from .legacy_pricing import (
    LEGACY_ITEM_TYPES,
    LEGACY_FEES,
    LegacyFeeMissing,
    legacy_calculate_fee,
)

D = Decimal

# Price table of the live site before fees became objects a course chose:
# (course_type, fee_category, fee_type): (amount, extra_fee_cash, extra_fee_external)
LIVE_FEES = {
    ("children", "regular", "entire_course"): (D(5), D(0), D(0)),
    ("dan_bw_teacher", "dan_seminar", "single_session"): (D(10), D(5), D(0)),
    ("dan_bw_teacher", "regular", "single_session"): (D(8), D(2), D(0)),
    ("external_teacher", "dan_seminar", "single_session"): (D(15), D(5), D(0)),
    ("external_teacher", "regular", "entire_course"): (D(35), D(15), D(10)),
    ("external_teacher", "regular", "entire_course_dan_preparation"): (D(45), D(15), D(0)),
    ("external_teacher", "regular", "single_session"): (D(10), D(5), D(5)),
    ("external_teacher", "regular", "single_session_dan_preparation"): (D(15), D(5), D(0)),
    ("family_reunion", "family_reunion", "entire_course"): (D(120), D(0), D(0)),
    ("family_reunion", "family_reunion", "entire_course_with_dan_seminar"): (D(150), D(0), D(0)),
    ("family_reunion", "family_reunion", "single_day"): (D(30), D(0), D(0)),
    ("family_reunion", "family_reunion", "single_day_with_dan_seminar"): (D(40), D(0), D(0)),
    ("hombu_dojo", "regular", "entire_course"): (D(75), D(10), D(10)),
    ("hombu_dojo", "regular", "single_day"): (D(45), D(10), D(5)),
    ("other", "other", "entire_course"): (D(50), D(10), D(0)),
    ("other", "other", "single_session"): (D(0), D(5), D(0)),
    ("sensei_emmerson", "dan_seminar", "entire_course"): (D(60), D(10), D(0)),
    ("sensei_emmerson", "dan_seminar", "single_day"): (D(40), D(10), D(0)),
    ("sensei_emmerson", "regular", "entire_course"): (D(50), D(20), D(10)),
    ("sensei_emmerson", "regular", "entire_course_dan_preparation"): (D(60), D(20), D(0)),
    ("sensei_emmerson", "regular", "single_session"): (D(10), D(5), D(5)),
    ("sensei_emmerson", "regular", "single_session_dan_preparation"): (D(20), D(5), D(0)),
}

# Course types that can have special (dan preparation / dan seminar) sessions
SPECIAL_TYPES = {"sensei_emmerson", "external_teacher", "family_reunion"}


def rules_for(course_type, fee_category, fees=LIVE_FEES, cap=None):
    _, billing_unit, default_cap = LEGACY_FEES[(course_type, fee_category)]
    prices = {
        LEGACY_ITEM_TYPES[fee_type]: pricing.Price(*row)
        for (ct, fc, fee_type), row in fees.items()
        if (ct, fc) == (course_type, fee_category)
    }
    return pricing.FeeRules(billing_unit, prices, default_cap if cap is None else cap)


def course_shapes(course_type):
    """Courses with 1-4 days, 1-3 sessions per day, different special session patterns
    and an optional price override"""
    for days, per_day in itertools.product((1, 2, 3, 4), (1, 2, 3)):
        n = days * per_day
        if n > 8:
            continue
        patterns = [()]
        if course_type in SPECIAL_TYPES:
            patterns += [(n - 1,), tuple(range(n - per_day, n))]
            if n > 2:
                patterns += [(0, n - 1), (0,)]
        for special in patterns:
            for override in (None, 0):
                yield [
                    pricing.Session(
                        id=i,
                        date=date(2030, 1, 1) + timedelta(days=i // per_day),
                        special=i in special,
                        price_override=D("12.50") if override == i else None,
                    )
                    for i in range(n)
                ]


def registrations(sessions):
    for r in range(1, len(sessions) + 1):
        for subset in itertools.combinations(sessions, r):
            for payment_method, dan_member, discount, accommodation in itertools.product(
                (0, 1), (True, False), (False, True), (None, D(160))
            ):
                yield subset, payment_method, dan_member, discount, accommodation


def legacy(course_type, fee_category, sessions, subset, payment_method, dan_member,
           discount, accommodation):
    # InternalCourse.update_has_dan_preparation() keeps the flag in sync for these course types
    has_dan_preparation = course_type in SPECIAL_TYPES and any(s.special for s in sessions)
    course = dict(course_type=course_type, fee_category=fee_category,
                  has_dan_preparation=has_dan_preparation, discount_percentage=50)
    as_dict = lambda s: dict(id=s.id, date=s.date, special=s.special, price_override=s.price_override)
    try:
        return legacy_calculate_fee(course, [as_dict(s) for s in sessions], [as_dict(s) for s in subset],
                                    LIVE_FEES, payment_method, dan_member, discount, accommodation)
    except LegacyFeeMissing:
        return None


def new(rules, sessions, subset, payment_method, dan_member, discount, accommodation):
    try:
        result = pricing.calculate(rules, sessions, [s.id for s in subset], payment_method,
                                   dan_member, discount, 50, accommodation)
    except pricing.PriceMissing:
        return None
    return result


def compare(course_type, fee_category, cap=None):
    """Returns (number of compared cases, list of differences)"""
    rules = rules_for(course_type, fee_category, cap=cap)
    count, differences = 0, []
    for sessions in course_shapes(course_type):
        for case in registrations(sessions):
            old = legacy(course_type, fee_category, sessions, *case)
            if old is None:
                # The old code raised an error (missing fee), nobody could register like this
                continue
            count += 1
            result = new(rules, sessions, *case)
            if result is None:
                differences.append((sessions, case, old, None))
            elif abs(result.total - old) > 1e-9:
                # Capping may only lower a price, down to the entire course price
                if not (result.capped and result.total < old):
                    differences.append((sessions, case, old, result.total))
    return count, differences


def single_day_course(sessions):
    return len({s.date for s in sessions}) == 1


# Intended differences: on one-day courses booking the only day books the entire
# course. The old code charged the day price for some of them. No such course
# existed on the live site when this was introduced.
INTENDED_DIFFERENCES = {
    ("sensei_emmerson", "dan_seminar"): single_day_course,
    ("hombu_dojo", "regular"): single_day_course,
}


class TestFeesMatchLegacyPrices(SimpleTestCase):
    """Every course type charges exactly the same as before"""

    def test_same_prices_for_all_course_types(self):
        print("\ntest_same_prices_for_all_course_types")
        total = 0
        for combo in LEGACY_FEES:
            with self.subTest(course_type=combo[0], fee_category=combo[1]):
                count, differences = compare(*combo)
                intended = INTENDED_DIFFERENCES.get(combo, lambda sessions: False)
                unexpected = [d for d in differences if not intended(d[0])]
                total += count
                self.assertGreater(count, 0)
                self.assertEqual(unexpected[:3], [], f"{len(unexpected)} of {count} cases differ")
        self.assertGreater(total, 100000)


class TestPricing(SimpleTestCase):
    """Behaviour of the fee calculation that is not covered by the legacy comparison"""

    def setUp(self):
        self.sessions = [
            pricing.Session(id=i, date=date(2030, 1, 1) + timedelta(days=i // 2)) for i in range(6)
        ]

    def test_course_billing_charges_entire_course_for_any_selection(self):
        print("\ntest_course_billing_charges_entire_course_for_any_selection")
        rules = pricing.FeeRules(pricing.COURSE, {pricing.ENTIRE: pricing.Price(D(80))})
        result = pricing.calculate(rules, self.sessions, [0], 0, True, accommodation_fee=D(160))
        self.assertEqual(result.course_fee, 80)
        self.assertEqual(result.total, 240)

    def test_cap_limits_sum_of_units_to_entire_course_price(self):
        print("\ntest_cap_limits_sum_of_units_to_entire_course_price")
        prices = {pricing.UNIT: pricing.Price(D(10), D(5)), pricing.ENTIRE: pricing.Price(D(35), D(15))}
        capped = pricing.FeeRules(pricing.SESSION, prices, cap_at_entire_course=True)
        uncapped = pricing.FeeRules(pricing.SESSION, prices)
        five = [0, 1, 2, 3, 4]

        self.assertEqual(pricing.calculate(uncapped, self.sessions, five, 0, True).course_fee, 50)
        result = pricing.calculate(capped, self.sessions, five, 0, True)
        self.assertEqual(result.course_fee, 35)
        self.assertTrue(result.capped)
        # Cash surcharges are compared as a whole: 5 * 15 = 75 vs. 35 + 15 = 50
        self.assertEqual(pricing.calculate(capped, self.sessions, five, pricing.CASH, True).course_fee, 50)
        self.assertEqual(pricing.calculate(capped, self.sessions, [0, 1], 0, True).course_fee, 20)

    def test_discount_does_not_apply_to_accommodation(self):
        print("\ntest_discount_does_not_apply_to_accommodation")
        rules = pricing.FeeRules(pricing.COURSE, {pricing.ENTIRE: pricing.Price(D(80))})
        result = pricing.calculate(rules, self.sessions, [0], 0, True, discount=True,
                                   discount_percentage=50, accommodation_fee=D(160))
        self.assertEqual(result.total, 200)

    def test_missing_unit_price_raises(self):
        print("\ntest_missing_unit_price_raises")
        rules = pricing.FeeRules(pricing.SESSION, {pricing.ENTIRE: pricing.Price(D(80))})
        with self.assertRaises(pricing.PriceMissing):
            pricing.calculate(rules, self.sessions, [0], 0, True)
        self.assertEqual(pricing.calculate(rules, self.sessions, range(6), 0, True).course_fee, 80)
