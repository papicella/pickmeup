"""Free trial: a shop can have a trial_ends date (YYYY-MM-DD, last free day).

* Until that day the cafe has every Plus feature, whatever its real plan is.
* The 14 days after it are a grace period: still fully working, staff are told the trial has ended.
* After the grace period customers see "ordering is paused" (staff can still sign in and order); the cafe's data is kept.
* Extending a trial = change the date and redeploy. No trial_ends = not a trial shop; nothing here applies.
"""
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

GRACE_DAYS = 14
WARN_DAYS = 7             # staff see the countdown from this many days before the end
OVER_MESSAGE = "Ordering is paused for now. Please check back soon."


def parse(value, where="trial_ends"):
    """'2027-02-12' -> that date. Blank/None -> None. Anything else is refused at start-up."""
    text = str(value or "").strip()
    if not text:
        return None
    try:
        return datetime.strptime(text, "%Y-%m-%d").date().isoformat()
    except ValueError:
        raise SystemExit(f"{where} must be a date like 2027-02-12, not {text!r}")


def status(shop_settings, today=None):
    """None for a shop with no trial, else {'state': 'active'|'grace'|'over', 'ends', 'days_left', 'grace_ends'}.
    days_left counts to the last free day (0 = today is the last day) and is negative once it has passed."""
    ends = shop_settings.get("trial_ends")
    if not ends:
        return None
    today = today or datetime.now(ZoneInfo(shop_settings.get("timezone") or "Australia/Melbourne")).date()      # the cafe's day, not the server's
    end = date.fromisoformat(ends)
    grace_end = end + timedelta(days=GRACE_DAYS)
    state = "active" if today <= end else ("grace" if today <= grace_end else "over")
    return {"state": state, "ends": end, "days_left": (end - today).days, "grace_ends": grace_end}


def has_plus_features(shop_settings, today=None):
    st = status(shop_settings, today)
    return bool(st and st["state"] in ("active", "grace"))


def ordering_is_off(shop_settings, today=None):
    st = status(shop_settings, today)
    return bool(st and st["state"] == "over")


def staff_notice(shop_settings, today=None):
    """The line staff see at the top of their screens, or None when there is nothing to say yet."""
    st = status(shop_settings, today)
    if not st:
        return None
    ends = f"{st['ends']:%A} {st['ends'].day} {st['ends']:%B}"
    if st["state"] == "active":
        if st["days_left"] > WARN_DAYS:
            return None
        when = "today" if st["days_left"] == 0 else ("tomorrow" if st["days_left"] == 1 else f"in {st['days_left']} days")
        return ("Your free trial ends " + when, f"Last free day: {ends}. Email hello@pickmeup.cafe to carry on.")
    if st["state"] == "grace":
        return ("Your free trial has ended",
                f"Ordering keeps working until {st['grace_ends']:%A} {st['grace_ends'].day} {st['grace_ends']:%B}. "
                "Email hello@pickmeup.cafe to carry on.")
    return ("Your free trial has ended",
            "Ordering is paused for customers. Email hello@pickmeup.cafe to switch it back on. Your menu and orders are safe.")
