"""Buyruqlar qatori.

    python -m app.cli sync            # HEMIS'dan hozir sinxronlash
    python -m app.cli set-webhook     # Telegram webhookni o'rnatish
    python -m app.cli make-admin LOGIN  # mavjud foydalanuvchini admin qilish
"""
import sys

from sqlalchemy import select

from app.config import get_settings
from app.db import SessionLocal, init_db
from app.models import User


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__)
        return 1
    init_db()
    cmd = argv[0]
    if cmd == "sync":
        from app.sync import run_sync

        with SessionLocal() as db:
            entry = run_sync(db)
        print("OK" if entry.ok else "XATO", entry.stats or entry.error)
        return 0 if entry.ok else 2
    if cmd == "set-webhook":
        from app.telegram import set_webhook

        print(set_webhook(get_settings()))
        return 0
    if cmd == "make-admin" and len(argv) > 1:
        with SessionLocal() as db:
            u = db.scalar(select(User).where(User.login.in_([argv[1], f"e:{argv[1]}", f"s:{argv[1]}"])))
            if not u:
                print("Foydalanuvchi topilmadi (avval saytga bir marta kirsin)")
                return 1
            u.role = "admin"
            db.commit()
            print(f"{u.full_name} endi admin")
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
