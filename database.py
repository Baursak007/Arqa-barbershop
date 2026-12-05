"""Shared booking database for the website and messaging channels."""

import hashlib
import json
import os
import re
import secrets
import sqlite3
from contextlib import closing
from datetime import date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
SHOP_ZONE = ZoneInfo("Asia/Almaty")
BOOKING_DAYS = 30
CANCEL_NOTICE = timedelta(hours=2)

CATALOG_FIELDS = {
    "branches": ("id", "name", "district", "address", "phone", "hours", "map_url"),
    "services": ("id", "name", "category", "duration_min", "price_junior", "price_barber", "price_top", "description"),
    "barbers": ("id", "branch_id", "name", "tier", "experience", "rating", "avatar_url", "bio"),
}


class BookingError(ValueError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def now():
    return datetime.now(SHOP_ZONE)


def get_db_path():
    return Path(os.environ.get("ARQA_DB_PATH", ROOT / "bookings.db")).resolve()


def get_connection():
    connection = sqlite3.connect(get_db_path(), timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def init_db():
    db_path = get_db_path()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    # The database contains contact details. Keep newly created files owner-only.
    fd = os.open(db_path, os.O_CREAT | os.O_WRONLY, 0o600)
    os.close(fd)
    with closing(get_connection()) as db:
        db.execute("PRAGMA journal_mode = WAL")
        with db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("""CREATE TABLE IF NOT EXISTS branches (
                id TEXT PRIMARY KEY, name TEXT NOT NULL, district TEXT NOT NULL,
                address TEXT NOT NULL, phone TEXT NOT NULL, hours TEXT NOT NULL, map_url TEXT
            )""")
            db.execute("""CREATE TABLE IF NOT EXISTS services (
                id TEXT PRIMARY KEY, name TEXT NOT NULL, category TEXT NOT NULL,
                duration_min INTEGER NOT NULL, price_junior INTEGER NOT NULL,
                price_barber INTEGER NOT NULL, price_top INTEGER NOT NULL, description TEXT
            )""")
            db.execute("""CREATE TABLE IF NOT EXISTS barbers (
                id TEXT PRIMARY KEY, branch_id TEXT NOT NULL REFERENCES branches(id),
                name TEXT NOT NULL, tier TEXT NOT NULL, experience TEXT NOT NULL,
                rating REAL, avatar_url TEXT, bio TEXT
            )""")
            db.execute("""CREATE TABLE IF NOT EXISTS bookings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                client_name TEXT NOT NULL, client_phone TEXT NOT NULL,
                branch_id TEXT NOT NULL REFERENCES branches(id),
                service_id TEXT NOT NULL REFERENCES services(id),
                barber_id TEXT NOT NULL REFERENCES barbers(id),
                booking_date TEXT NOT NULL, time_slot TEXT NOT NULL, source TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'confirmed', notes TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                duration_min INTEGER, manage_hash TEXT, consent_at TEXT
            )""")
            fields = {r["name"] for r in db.execute("PRAGMA table_info(bookings)")}
            for field, data_type in (("duration_min", "INTEGER"), ("manage_hash", "TEXT"), ("consent_at", "TEXT")):
                if field not in fields:
                    db.execute(f"ALTER TABLE bookings ADD COLUMN {field} {data_type}")
            db.execute("""CREATE UNIQUE INDEX IF NOT EXISTS idx_unique_active_booking
                ON bookings (barber_id, booking_date, time_slot) WHERE status != 'cancelled'""")
            db.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_booking_code ON bookings (manage_hash) WHERE manage_hash IS NOT NULL")
            dataset = json.loads((ROOT / "assets/catalog.json").read_text(encoding="utf-8"))
            for table, columns in CATALOG_FIELDS.items():
                db.executemany(
                    f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({', '.join('?' for _ in columns)}) "
                    "ON CONFLICT(id) DO NOTHING",
                    [tuple(row[key] for key in columns) for row in dataset[table]],
                )
            db.execute("""UPDATE bookings SET duration_min =
                (SELECT duration_min FROM services WHERE services.id = bookings.service_id)
                WHERE duration_min IS NULL""")


def get_branches(district=None):
    return read_catalog("branches", "district", district, "name")


def get_services(category=None):
    return read_catalog("services", "category", category, "category, price_barber")


def get_barbers(branch_id=None):
    return read_catalog("barbers", "branch_id", branch_id, "rating DESC, name")


def read_catalog(table, filter_column, value, order):
    where = f"WHERE {filter_column} = ?" if value and value != "Все" else ""
    with closing(get_connection()) as db:
        return [dict(r) for r in db.execute(f"SELECT * FROM {table} {where} ORDER BY {order}", (value,) if where else ())]


def phone_number(value):
    if not isinstance(value, str) or not re.fullmatch(r"[+0-9 ()-]{10,22}", value.strip()):
        return None
    digits = re.sub(r"[^0-9]", "", value)
    if len(digits) == 10:
        digits = "7" + digits
    if len(digits) == 11 and digits[0] in "78":
        return "+7" + digits[1:]
    return None


def visit_day(value, current):
    try:
        day = date.fromisoformat(value)
    except (TypeError, ValueError):
        day = None
    if day is None or value != day.isoformat() or not current.date() <= day < current.date() + timedelta(days=BOOKING_DAYS):
        raise BookingError("INVALID_DATE", "Выберите дату в ближайшие 30 дней.")
    return day


def visit_start(day, slot):
    return datetime.combine(day, time.fromisoformat(slot), tzinfo=SHOP_ZONE)


def minutes(slot):
    hour, minute = map(int, slot.split(":"))
    return hour * 60 + minute


def scheduling_context(db, barber_id, service_id):
    barber = db.execute("""SELECT b.*, br.hours FROM barbers b
        JOIN branches br ON br.id = b.branch_id WHERE b.id = ?""", (barber_id,)).fetchone()
    service = db.execute("SELECT * FROM services WHERE id = ?", (service_id,)).fetchone()
    if barber is None or service is None:
        raise BookingError("INVALID_SELECTION", "Выберите мастера и услугу из каталога.")
    if service_id == "srv-father-son":
        raise BookingError("CONTACT_REQUIRED", "Для этой услуги нужны два кресла. Напишите в WhatsApp.")
    return barber, service


def slots_for(db, barber, service, day, current):
    opening, closing = map(minutes, re.split(r"\s*[-–—]\s*", barber["hours"]))
    if service["id"] == "srv-student":
        if day.weekday() >= 5:
            return []
        opening = max(opening, 10 * 60)
        closing = min(closing, 15 * 60)
    occupied = []
    for row in db.execute("""SELECT time_slot, duration_min FROM bookings
        WHERE barber_id = ? AND booking_date = ? AND status != 'cancelled'""", (barber["id"], day.isoformat())):
        start = minutes(row["time_slot"])
        occupied.append((start, start + row["duration_min"]))
    duration = service["duration_min"]
    slots = []
    for start in range(opening, closing - duration + 1, 30):
        slot = f"{start // 60:02d}:{start % 60:02d}"
        available = visit_start(day, slot) > current and not any(
            start < end and reserved < start + duration for reserved, end in occupied
        )
        slots.append({"slot": slot, "is_available": available})
    return slots


def get_available_slots(barber_id, booking_date, service_id="srv-haircut"):
    current = now()
    day = visit_day(booking_date, current)
    with closing(get_connection()) as db:
        barber, service = scheduling_context(db, barber_id, service_id)
        return slots_for(db, barber, service, day, current)


def code_hash(code):
    if not isinstance(code, str) or not re.fullmatch(r"[0-9a-fA-F]{32}", code.strip()):
        return None
    return hashlib.sha256(code.strip().lower().encode()).hexdigest()


def create_booking(client_name, client_phone, branch_id, service_id, barber_id, booking_date,
                   time_slot, source="website", notes="", consent_at=None):
    try:
        if not isinstance(client_name, str) or not 2 <= len(client_name.strip()) <= 80:
            raise BookingError("INVALID_NAME", "Укажите имя от 2 до 80 символов.")
        phone = phone_number(client_phone)
        if phone is None:
            raise BookingError("INVALID_PHONE", "Укажите номер в формате +7 700 000 00 00.")
        if not isinstance(notes, str) or len(notes) > 300:
            raise BookingError("INVALID_NOTES", "Комментарий должен быть короче 301 символа.")
        if not all(isinstance(v, str) for v in (branch_id, service_id, barber_id, booking_date, time_slot)):
            raise BookingError("INVALID_SELECTION", "Проверьте параметры записи.")
        code = secrets.token_hex(16)
        with closing(get_connection()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            current = now()
            day = visit_day(booking_date, current)
            barber, service = scheduling_context(db, barber_id, service_id)
            if barber["branch_id"] != branch_id:
                raise BookingError("INVALID_BRANCH", "Этот мастер работает в другом филиале.")
            slots = {s["slot"]: s["is_available"] for s in slots_for(db, barber, service, day, current)}
            if time_slot not in slots:
                raise BookingError("INVALID_SLOT", "Это время не подходит по графику филиала.")
            if not slots[time_slot]:
                raise BookingError("SLOT_OCCUPIED", "Это время уже недоступно. Выберите другое окно.")
            booking_id = db.execute("""INSERT INTO bookings
                (client_name, client_phone, branch_id, service_id, barber_id, booking_date,
                 time_slot, source, notes, duration_min, manage_hash, consent_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (client_name.strip(), phone, branch_id, service_id, barber_id, booking_date, time_slot,
                 source, notes.strip(), service["duration_min"], code_hash(code), consent_at)).lastrowid
            receipt = dict(db.execute(RECEIPT + " WHERE b.id = ?", (booking_id,)).fetchone())
        return {"success": True, "booking_id": booking_id, "receipt": receipt, "booking_code": code}
    except BookingError as error:
        return {"success": False, "error": error.code, "message": str(error)}


RECEIPT = """SELECT b.id AS booking_id, b.booking_date, b.time_slot, b.status,
    br.name AS branch_name, br.address AS branch_address, s.name AS service_name,
    b.duration_min, bar.name AS barber_name, bar.tier AS barber_tier,
    CASE bar.tier WHEN 'Топ-барбер' THEN s.price_top WHEN 'Старший барбер' THEN s.price_barber
        ELSE s.price_junior END AS final_price
    FROM bookings b JOIN branches br ON br.id = b.branch_id JOIN services s ON s.id = b.service_id
    JOIN barbers bar ON bar.id = b.barber_id"""


def find_booking(code):
    with closing(get_connection()) as db:
        row = db.execute(RECEIPT + " WHERE b.manage_hash = ?", (code_hash(code),)).fetchone()
    if row is None:
        return None
    result = dict(row)
    result["can_cancel"] = can_cancel(result)
    return result


def get_client_bookings(client_phone):
    """For authenticated WhatsApp senders only."""
    phone = phone_number(client_phone)
    if phone is None:
        return []
    with closing(get_connection()) as db:
        db.create_function("arqa_phone", 1, phone_number, deterministic=True)
        rows = db.execute(RECEIPT + """ WHERE arqa_phone(b.client_phone) = ?
            AND b.booking_date >= ? ORDER BY b.booking_date, b.time_slot""", (phone, now().date().isoformat()))
        return [dict(row, id=row["booking_id"]) for row in rows]


def can_cancel(booking):
    return booking["status"] == "confirmed" and visit_start(
        date.fromisoformat(booking["booking_date"]), booking["time_slot"]
    ) - now() >= CANCEL_NOTICE


def cancel_booking(booking_id=None, client_phone=None, *, code=None):
    if code is not None:
        match, params = "b.manage_hash = ?", (code_hash(code),)
    elif phone_number(client_phone) and type(booking_id) is int:
        match, params = "b.id = ? AND arqa_phone(b.client_phone) = ?", (booking_id, phone_number(client_phone))
    else:
        match, params = "0", ()
    with closing(get_connection()) as db, db:
        db.create_function("arqa_phone", 1, phone_number, deterministic=True)
        db.execute("BEGIN IMMEDIATE")
        row = db.execute(RECEIPT + " WHERE " + match, params).fetchone()
        if row is None:
            return {"success": False, "error": "NOT_FOUND", "message": "Запись не найдена."}
        if row["status"] == "cancelled":
            return {"success": True, "message": "Запись отменена."}
        if not can_cancel(row):
            return {"success": False, "error": "TOO_LATE", "message": "Для отмены свяжитесь с администратором."}
        db.execute("UPDATE bookings SET status = 'cancelled' WHERE id = ?", (row["booking_id"],))
    return {"success": True, "message": "Запись отменена."}


if __name__ == "__main__":
    init_db()
    print("ARQA database ready")
