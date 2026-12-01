"""Fee calculation.

Pure functions without database access, so that the calculation can be
tested exhaustively. Models and views pass plain values in.

Fee items of a fee (item types):
    unit            price per unit (session or day, see billing unit)
    unit_special    price per unit that contains a special session
                    (dan preparation / dan seminar)
    entire          price for the entire course
    entire_special  price for the entire course including the special sessions

Billing units:
    session  units are sessions. The entire course price applies when all
             regular sessions are booked and either none or all special
             sessions.
    day      units are course days; a day counts as special when a special
             session is booked on it. The entire course price applies when
             every course day is booked; the special variant when any special
             session is booked.
    course   the course can only be booked as a whole.

With cap_at_entire_course the sum of unit prices never exceeds the entire
course price. Special units are charged with the normal unit price if the
fee has no special unit price.
"""
from dataclasses import dataclass
from decimal import Decimal

SESSION = "session"
DAY = "day"
COURSE = "course"

UNIT = "unit"
UNIT_SPECIAL = "unit_special"
ENTIRE = "entire"
ENTIRE_SPECIAL = "entire_special"

CASH = 1


class PriceMissing(ValueError):
    """The fee has no price row for the booked combination"""


@dataclass(frozen=True)
class Price:
    amount: Decimal
    extra_fee_cash: Decimal = Decimal(0)
    extra_fee_external: Decimal = Decimal(0)

    def total(self, payment_method, dan_member):
        return (
            self.amount
            + (self.extra_fee_cash if payment_method == CASH else 0)
            + (self.extra_fee_external if not dan_member else 0)
        )


@dataclass(frozen=True)
class FeeRules:
    billing_unit: str
    prices: dict  # fee type -> Price
    cap_at_entire_course: bool = False


@dataclass(frozen=True)
class Session:
    id: int
    date: object
    special: bool = False
    price_override: Decimal | None = None


@dataclass
class Result:
    course_fee: float
    item_type: str  # item type the course fee is based on
    units: int = 0  # number of charged units, 0 for an entire course price
    capped: bool = False
    accommodation_fee: float = 0

    @property
    def total(self):
        return self.course_fee + self.accommodation_fee


def _price(rules, item_type):
    price = rules.prices.get(item_type)
    if price is None:
        raise PriceMissing(item_type)
    return price


def _unit_price(rules, special):
    """Special units fall back to the normal unit price if the rules has no special price"""
    if special and UNIT_SPECIAL in rules.prices:
        return rules.prices[UNIT_SPECIAL]
    return _price(rules, UNIT)


def _entire_type(rules, any_special):
    if any_special and ENTIRE_SPECIAL in rules.prices:
        return ENTIRE_SPECIAL
    return ENTIRE if ENTIRE in rules.prices else None


def _units_sum(rules, sessions, selected, payment_method, dan_member):
    if rules.billing_unit == DAY:
        days = {}
        for session in selected:
            days[session.date] = days.get(session.date, False) or session.special
        total = Decimal(0)
        for special in days.values():
            total += _unit_price(rules, special).total(payment_method, dan_member)
        return total, len(days)

    total = Decimal(0)
    for session in selected:
        item_type = UNIT_SPECIAL if session.special else UNIT
        if session.price_override is not None:
            # Surcharges of the matching price row still apply, if there is one
            price = rules.prices.get(item_type)
            surcharges = price.total(payment_method, dan_member) - price.amount if price else 0
            total += session.price_override + surcharges
        else:
            total += _unit_price(rules, session.special).total(payment_method, dan_member)
    return total, len(selected)


def _entire_applies(rules, sessions, selected):
    """Fee type of the entire course price, if the selection books the entire course"""
    selected_ids = {s.id for s in selected}
    any_special = any(s.special for s in selected)

    if rules.billing_unit == COURSE:
        return _entire_type(rules, any_special)

    if rules.billing_unit == DAY:
        if {s.date for s in sessions} == {s.date for s in selected}:
            return _entire_type(rules, any_special)
        return None

    regular = {s.id for s in sessions if not s.special}
    special = {s.id for s in sessions if s.special}
    if not regular <= selected_ids:
        return None
    if not selected_ids & special:
        return ENTIRE if ENTIRE in rules.prices else None
    if special <= selected_ids and ENTIRE_SPECIAL in rules.prices:
        return ENTIRE_SPECIAL
    return None


def calculate(rules, sessions, selected_ids, payment_method, dan_member,
              discount=False, discount_percentage=0, accommodation_fee=None):
    """Calculate the fee of a registration.

    sessions: all sessions of the course (Session objects)
    selected_ids: ids of the booked sessions
    """
    selected_ids = set(selected_ids)
    selected = [s for s in sessions if s.id in selected_ids]
    if not selected:
        raise ValueError("No sessions selected")

    entire_type = _entire_applies(rules, sessions, selected)
    capped = False

    if entire_type:
        fee = _price(rules, entire_type).total(payment_method, dan_member)
        item_type, units = entire_type, 0
    elif rules.billing_unit == COURSE:
        raise PriceMissing(ENTIRE)
    else:
        fee, units = _units_sum(rules, sessions, selected, payment_method, dan_member)
        item_type = UNIT_SPECIAL if all(s.special for s in selected) else UNIT
        cap_type = _entire_type(rules, any(s.special for s in selected))
        if rules.cap_at_entire_course and cap_type:
            cap = _price(rules, cap_type).total(payment_method, dan_member)
            if cap < fee:
                fee, item_type, units, capped = cap, cap_type, 0, True

    course_fee = float(fee)
    if discount:
        course_fee = course_fee * (1 - discount_percentage / 100)

    return Result(
        course_fee=course_fee,
        item_type=item_type,
        units=units,
        capped=capped,
        accommodation_fee=float(accommodation_fee) if accommodation_fee is not None else 0,
    )
