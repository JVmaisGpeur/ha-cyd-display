import datetime as _dt

NOW = [_dt.datetime(2026, 1, 12, 9, 58, tzinfo=_dt.timezone(_dt.timedelta(hours=1)))]


def now():
    return NOW[0]
