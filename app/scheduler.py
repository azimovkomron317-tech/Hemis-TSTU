"""Fon rejimida davriy sinxronlash (APScheduler)."""
import logging
from datetime import datetime, timedelta

from apscheduler.schedulers.background import BackgroundScheduler

from app.config import get_settings
from app.db import SessionLocal

log = logging.getLogger(__name__)
_scheduler: BackgroundScheduler | None = None


def _job():
    from app.sync import run_sync

    with SessionLocal() as db:
        try:
            run_sync(db)
        except RuntimeError as e:
            log.info("%s", e)


def _weekly():
    from app.reports import send_weekly

    with SessionLocal() as db:
        try:
            send_weekly(db, get_settings())
        except Exception:  # noqa: BLE001
            log.exception("Haftalik hisobotda xato")


def start() -> None:
    global _scheduler
    s = get_settings()
    if _scheduler or s.sync_interval_minutes <= 0:
        return
    _scheduler = BackgroundScheduler(timezone=s.timezone)
    first = datetime.now() + timedelta(seconds=3) if s.sync_on_startup else None
    _scheduler.add_job(_job, "interval", minutes=s.sync_interval_minutes, next_run_time=first,
                       id="hemis-sync", max_instances=1, coalesce=True)
    if 0 <= s.weekly_report_weekday <= 6:
        days = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
        _scheduler.add_job(_weekly, "cron", day_of_week=days[s.weekly_report_weekday], hour=s.weekly_report_hour,
                           id="weekly-report", coalesce=True, misfire_grace_time=6 * 3600)
    _scheduler.start()
    log.info("Sinxronlash har %s daqiqada", s.sync_interval_minutes)


def stop() -> None:
    global _scheduler
    if _scheduler:
        _scheduler.shutdown(wait=False)
        _scheduler = None
