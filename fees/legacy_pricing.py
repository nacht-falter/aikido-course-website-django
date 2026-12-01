"""Reference copy of the fee calculation before fees became objects a course chose.

Pure function version of CourseRegistration.get_fee_type() and
CourseRegistration.calculate_fees() as of commit 819d979. It is only used by
tests to prove that the new calculation charges the same prices.
Do not change it to match new behaviour.
"""
from collections import defaultdict

CASH = 1


class LegacyFeeMissing(ValueError):
    pass


def _fee(fees, course, fee_type, payment_method, dan_member):
    row = fees.get((course["course_type"], course["fee_category"], fee_type))
    if row is None:
        return None
    amount, cash, external = row
    return amount + (cash if payment_method == CASH else 0) + (external if not dan_member else 0)


def legacy_fee_type(course, sessions, selected):
    """sessions: list of dicts with id, date, special; selected: list of those dicts"""
    entire_course_selected = len(selected) == len(sessions)
    entire_course_without_dan_prep_selected = (
        course["has_dan_preparation"]
        and not any(s["special"] for s in selected)
        and len(selected) == len([s for s in sessions if not s["special"]])
    )
    single_day = len({s["date"] for s in selected}) == 1
    course_type = course["course_type"]
    fee_category = course["fee_category"]
    has_dan_preparation = course["has_dan_preparation"]

    if course_type == "sensei_emmerson":
        if fee_category == "dan_seminar":
            if single_day:
                return "single_day"
            return "entire_course_dan_preparation" if has_dan_preparation else "entire_course"
        if entire_course_selected:
            return "entire_course_dan_preparation" if has_dan_preparation else "entire_course"
        if entire_course_without_dan_prep_selected:
            return "entire_course"
        return "single_session"

    if course_type == "hombu_dojo":
        if entire_course_selected:
            return "entire_course"
        return "single_day" if single_day else "entire_course"

    if course_type == "external_teacher":
        if fee_category == "dan_seminar":
            return "single_session"
        if entire_course_selected:
            return "entire_course_dan_preparation" if has_dan_preparation else "entire_course"
        if entire_course_without_dan_prep_selected:
            return "entire_course"
        return "single_session"

    if course_type == "dan_bw_teacher":
        return "single_session"

    if course_type == "children":
        return "entire_course"

    if course_type == "family_reunion":
        all_days = {s["date"] for s in sessions}
        selected_days = {s["date"] for s in selected}
        has_dan_sessions = any(s["special"] for s in selected)
        if all_days == selected_days:
            return "entire_course_with_dan_seminar" if has_dan_sessions else "entire_course"
        return "single_day_with_dan_seminar" if has_dan_sessions else "single_day"

    if course_type == "other":
        return "entire_course" if entire_course_selected else "single_session"

    return ""


def legacy_calculate_fee(course, sessions, selected, fees, payment_method,
                         dan_member, discount, accommodation_fee=None):
    """Returns the fee as float, raises LegacyFeeMissing like the old code"""
    fee_type = legacy_fee_type(course, sessions, selected)
    final_fee = 0

    if "single_session" in fee_type:
        for session in selected:
            session_type = "single_session_dan_preparation" if session["special"] else "single_session"
            if session["price_override"] is not None:
                session_fee = session["price_override"]
                row = fees.get((course["course_type"], course["fee_category"], session_type))
                if row is not None:
                    if payment_method == CASH:
                        session_fee += row[1]
                    if not dan_member:
                        session_fee += row[2]
                final_fee += session_fee
            else:
                fee = _fee(fees, course, session_type, payment_method, dan_member)
                if fee is None:
                    raise LegacyFeeMissing(session_type)
                final_fee += fee

    elif course["course_type"] == "family_reunion" and "single_day" in fee_type:
        by_date = defaultdict(list)
        for session in selected:
            by_date[session["date"]].append(session)
        for day_sessions in by_date.values():
            day_type = "single_day_with_dan_seminar" if any(s["special"] for s in day_sessions) else "single_day"
            fee = _fee(fees, course, day_type, payment_method, dan_member)
            if fee is None:
                raise LegacyFeeMissing(day_type)
            final_fee += fee

    else:
        final_fee = _fee(fees, course, fee_type, payment_method, dan_member)
        if final_fee is None:
            raise LegacyFeeMissing(fee_type)

    if discount:
        final_fee = float(final_fee) * (1 - course["discount_percentage"] / 100)
    else:
        final_fee = float(final_fee)

    if accommodation_fee is not None:
        final_fee += float(accommodation_fee)

    return final_fee


# How the old (course_type, fee_category) combinations translate into fees.
# The data migration uses a frozen copy of these tables.
# Old fee type -> item type
LEGACY_ITEM_TYPES = {
    "single_session": "unit",
    "single_day": "unit",
    "single_session_dan_preparation": "unit_special",
    "single_day_with_dan_seminar": "unit_special",
    "entire_course": "entire",
    "entire_course_dan_preparation": "entire_special",
    "entire_course_with_dan_seminar": "entire_special",
}

# (course_type, fee_category): (fee name, billing unit, cap at entire course price)
LEGACY_FEES = {
    ("sensei_emmerson", "regular"): ("Sensei Emmerson", "session", True),
    ("sensei_emmerson", "dan_seminar"): ("Sensei Emmerson Dan-Seminar", "day", True),
    ("external_teacher", "regular"): ("Gastlehrer", "session", True),
    ("external_teacher", "dan_seminar"): ("Gastlehrer Dan-Seminar", "session", False),
    ("hombu_dojo", "regular"): ("Hombu Dojo", "day", True),
    ("dan_bw_teacher", "regular"): ("D.A.N. BW Lehrer", "session", False),
    ("dan_bw_teacher", "dan_seminar"): ("D.A.N. BW Lehrer Dan-Seminar", "session", False),
    ("children", "regular"): ("Kinder", "course", False),
    ("family_reunion", "family_reunion"): ("Family Reunion", "day", False),
    ("other", "other"): ("Sonstiger Kurs", "session", False),
}
