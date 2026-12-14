import datetime as dt

from agencija import pregled


def test_cron_daily_and_weekly():
    tz = pregled.TZ
    start = dt.datetime(2026, 12, 14, 8, 0, tzinfo=tz)   # ponedjeljak
    end = start + dt.timedelta(days=7)
    daily = pregled.cron_next("30 7 * * *", start, end)
    assert daily[0] == dt.datetime(2026, 12, 15, 7, 30, tzinfo=tz) and len(daily) == 7
    sunday = pregled.cron_next("40 20 * * 0", start, end)
    assert sunday == [dt.datetime(2026, 12, 20, 20, 40, tzinfo=tz)]
    tue = pregled.cron_next("20 9 * * 2", start, end)
    assert tue == [dt.datetime(2026, 12, 15, 9, 20, tzinfo=tz)]


def test_jobs_schedule_reads_n8n():
    jobs = pregled.jobs_schedule()
    titles = {j["title"] for j in jobs}
    assert "Jutarnji izvještaj" in titles and "Vibiz katalog osvježen" in titles
    assert all("Zakazane" not in j["title"] for j in jobs)


def test_cached_survives_errors():
    pregled._cache.clear()
    out = pregled._cached("x", 60, lambda: 1 / 0)
    assert "ZeroDivisionError" in out["error"]
