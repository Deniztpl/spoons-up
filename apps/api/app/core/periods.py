from datetime import date, datetime, time, timedelta


def get_week_start(target_date: date, *, week_start_day: int) -> date:
    if not 1 <= week_start_day <= 7:
        raise ValueError("week_start_day must be between 1 and 7")

    days_since_week_start = (target_date.isoweekday() - week_start_day) % 7
    return target_date - timedelta(days=days_since_week_start)


def get_week_end(target_date: date, *, week_start_day: int) -> date:
    return get_week_start(target_date, week_start_day=week_start_day) + timedelta(days=6)


def get_routine_date(local_now: datetime, *, day_start: time) -> date:
    """Return the routine date at a local wall-clock moment.

    The routine day turns at day_start instead of midnight, so with 02:00 a moment at
    00:30 still belongs to the previous date. Routines only; everything else keeps midnight.
    """
    offset = timedelta(hours=day_start.hour, minutes=day_start.minute)
    return (local_now.replace(tzinfo=None) - offset).date()
