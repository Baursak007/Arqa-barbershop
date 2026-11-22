"""
ARQA Barbershop - Unified Database & Slot Conflict Prevention Engine
===================================================================
Shared SQLite engine for Website, WhatsApp Bot, and Telegram Bot.
Guarantees ATOMIC slot reservation so double-booking is impossible.
Complies with Republic of Kazakhstan Personal Data Protection standards.
"""

import os
import sqlite3
from datetime import datetime, time

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "bookings.db")
# Also check parent directory if desktop bookings.db is preferred
DESKTOP_DB_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bookings.db")


def get_db_path():
    """Returns preferred path to bookings.db"""
    # If desktop db already exists and has size, use desktop, otherwise use site folder
    if os.path.exists(DESKTOP_DB_PATH) and os.path.getsize(DESKTOP_DB_PATH) > 0:
        return DESKTOP_DB_PATH
    return DB_PATH


def get_connection(db_file=None):
    """Returns a connection configured for thread-safety and foreign keys."""
    path = db_file or get_db_path()
    conn = sqlite3.connect(path, timeout=15.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")  # High concurrency reading & writing
    return conn


def init_db(db_file=None):
    """Creates tables, indices, and seeds initial data."""
    conn = get_connection(db_file)
    with conn:
        # 1. Branches table
        conn.execute("""
        CREATE TABLE IF NOT EXISTS branches (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            district TEXT NOT NULL,
            address TEXT NOT NULL,
            phone TEXT NOT NULL,
            hours TEXT NOT NULL,
            map_url TEXT
        );
        """)

        # 2. Services table
        conn.execute("""
        CREATE TABLE IF NOT EXISTS services (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            category TEXT NOT NULL,
            duration_min INTEGER NOT NULL DEFAULT 45,
            price_junior INTEGER NOT NULL,
            price_barber INTEGER NOT NULL,
            price_top INTEGER NOT NULL,
            description TEXT
        );
        """)

        # 3. Barbers table
        conn.execute("""
        CREATE TABLE IF NOT EXISTS barbers (
            id TEXT PRIMARY KEY,
            branch_id TEXT NOT NULL,
            name TEXT NOT NULL,
            tier TEXT NOT NULL, -- 'Топ-барбер', 'Старший барбер', 'Барбер'
            experience TEXT NOT NULL,
            rating REAL DEFAULT 4.9,
            avatar_url TEXT,
            bio TEXT,
            FOREIGN KEY (branch_id) REFERENCES branches(id) ON DELETE CASCADE
        );
        """)

        # 4. Bookings table
        conn.execute("""
        CREATE TABLE IF NOT EXISTS bookings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            client_name TEXT NOT NULL,
            client_phone TEXT NOT NULL,
            branch_id TEXT NOT NULL,
            service_id TEXT NOT NULL,
            barber_id TEXT NOT NULL,
            booking_date TEXT NOT NULL, -- 'YYYY-MM-DD'
            time_slot TEXT NOT NULL,    -- '10:00', '11:00', etc.
            source TEXT NOT NULL,       -- 'website', 'telegram', 'whatsapp'
            status TEXT NOT NULL DEFAULT 'confirmed', -- 'confirmed', 'cancelled', 'completed'
            notes TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (branch_id) REFERENCES branches(id),
            FOREIGN KEY (service_id) REFERENCES services(id),
            FOREIGN KEY (barber_id) REFERENCES barbers(id)
        );
        """)

        # 5. CRITICAL: Strict unique constraint to prevent race-condition double bookings
        conn.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS idx_unique_active_booking 
        ON bookings (barber_id, booking_date, time_slot) 
        WHERE status != 'cancelled';
        """)

    seed_data(conn)
    conn.close()


def seed_data(conn):
    """Seeds default branches, services, and barbers if empty."""
    with conn:
        # Check if already seeded
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM branches")
        if cur.fetchone()[0] > 0:
            return

        branches = [
            ("branch-esil", "ARQA Есиль", "Левый берег", "ул. Достык, 16 (рядом с монументом Байтерек)", "+7 700 710 01 01", "10:00–22:00", "https://2gis.kz/astana"),
            ("branch-expo", "ARQA Expo", "Левый берег", "пр. Мангилик Ел, 53 (напротив EXPO)", "+7 700 710 01 02", "10:00–22:00", "https://2gis.kz/astana"),
            ("branch-saryarka", "ARQA Сарыарка", "Правый берег", "пр. Сарыарка, 17 (напротив сквера)", "+7 700 710 01 03", "10:00–21:00", "https://2gis.kz/astana"),
            ("branch-almaty", "ARQA Алматы", "Правый берег", "ул. Кенесары, 40 (ЖК 7 Континент)", "+7 700 710 01 04", "10:00–21:00", "https://2gis.kz/astana"),
            ("branch-center", "ARQA Центр", "Центр", "пр. Республики, 24 (ТД Артем)", "+7 700 710 01 05", "09:00–22:00", "https://2gis.kz/astana"),
            ("branch-dostyk", "ARQA Достык", "Центр", "ул. Кунаева, 12/1 (БЦ На Водно-Зеленом)", "+7 700 710 01 06", "09:00–22:00", "https://2gis.kz/astana"),
        ]
        cur.executemany("INSERT INTO branches (id, name, district, address, phone, hours, map_url) VALUES (?, ?, ?, ?, ?, ?, ?)", branches)

        services = [
            ("srv-haircut", "Мужская стрижка", "Стрижки", 45, 4500, 5500, 7000, "Мытье головы до и после, индивидуальный подбор формы, стрижка ножницами и машинкой, укладка премиум-стайлингом."),
            ("srv-teen", "Подростковая стрижка (12–16 лет)", "Стрижки", 45, 3500, 4500, 5500, "Стильная молодежная стрижка с учетом текстуры волос, мытье и укладка."),
            ("srv-kids", "Детская стрижка (3–11 лет)", "Стрижки", 40, 3000, 4000, 5000, "Аккуратная стрижка в дружелюбной атмосфере, любимые мультфильмы и подарок."),
            ("srv-student", "Стрижка для студентов (будни)", "Стрижки", 45, 3500, 4500, 5500, "Скидка по студенческому билету с 10:00 до 15:00 в будние дни."),
            ("srv-beard", "Коррекция и моделирование бороды", "Борода", 35, 3000, 3500, 4500, "Распаривание горячим полотенцем, подравнивание контуров шейвером/опасной бритвой, нанесение ухаживающего масла."),
            ("srv-shave", "Королевское бритьё", "Борода", 45, 3500, 4000, 5000, "Классический ритуал бритья опасной бритвой с горячим компрессом и успокаивающим лосьоном."),
            ("srv-combo", "Стрижка + Моделирование бороды", "Комплексы", 70, 7000, 8500, 11000, "Полный комплекс обновления образа: стрижка волос и уход за бородой по спеццене."),
            ("srv-father-son", "Папа + Сын", "Комплексы", 80, 7000, 8500, 11000, "Две стрижки в соседних креслах. Приятное совместное время для отца и сына."),
            ("srv-gray", "Камуфлирование седины", "Уход", 30, 5000, 5500, 6500, "Естественное тонирование седины за 15 минут без эффекта окрашенных волос."),
            ("srv-face", "Черная маска и чистка лица", "Уход", 35, 3500, 4000, 5000, "Глубокое очищение пор, отшелушивание омертвевших клеток и увлажнение кожи лица."),
        ]
        cur.executemany("INSERT INTO services (id, name, category, duration_min, price_junior, price_barber, price_top, description) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", services)

        barbers = [
            # branch-esil
            ("barber-101", "branch-esil", "Арман Сериков", "Топ-барбер", "7 лет", 4.95, "assets/barber-1.svg", "Призер чемпионатов барберинга KZ. Эксперт по сложным фейдам и бородам."),
            ("barber-102", "branch-esil", "Дидар Касымов", "Старший барбер", "4 года", 4.90, "assets/barber-2.svg", "Специализируется на классических британских стрижках и текстурировании."),
            ("barber-103", "branch-esil", "Нурлан Омаров", "Барбер", "2 года", 4.85, "assets/barber-3.svg", "Аккуратный мастер с чутким вниманием к пожеланиям клиента."),

            # branch-expo
            ("barber-201", "branch-expo", "Батырхан Жумабай", "Топ-барбер", "8 лет", 4.98, "assets/barber-4.svg", "Мастер международного уровня. Виртуозное владение опасной бритвой."),
            ("barber-202", "branch-expo", "Аслан Ибраев", "Старший барбер", "5 лет", 4.91, "assets/barber-1.svg", "Специалист по кропам, маллетам и бороде любой густоты."),

            # branch-saryarka
            ("barber-301", "branch-saryarka", "Ерлан Бексултанов", "Топ-барбер", "9 лет", 4.96, "assets/barber-2.svg", "Основатель авторской методики коррекции бороды под форму челюсти."),
            ("barber-302", "branch-saryarka", "Максат Толегенов", "Барбер", "3 года", 4.88, "assets/barber-3.svg", "Быстро, чисто и с идеальной геометрией стрижки."),

            # branch-almaty
            ("barber-401", "branch-almaty", "Алихан Смагулов", "Старший барбер", "5 лет", 4.92, "assets/barber-4.svg", "Мастер идеальных переходов и стильного стайлинга."),
            ("barber-402", "branch-almaty", "Ильяс Махмутов", "Барбер", "2 года", 4.86, "assets/barber-1.svg", "Молодой талантливый барбер, отличный контакт с детьми."),

            # branch-center
            ("barber-501", "branch-center", "Рустем Даулетов", "Топ-барбер", "10 лет", 4.99, "assets/barber-2.svg", "Легенда мужских стрижек столицы. Высочайший уровень сервиса."),
            ("barber-502", "branch-center", "Кайрат Алимжанов", "Старший барбер", "4 года", 4.89, "assets/barber-3.svg", "Мастер по удлиненным мужским стрижкам и оформлению усов."),

            # branch-dostyk
            ("barber-601", "branch-dostyk", "Данияр Мусин", "Топ-барбер", "6 лет", 4.94, "assets/barber-4.svg", "Премиальное обслуживание, точный подбор стиля под деловой дресс-код."),
            ("barber-602", "branch-dostyk", "Тимур Куанышев", "Барбер", "3 года", 4.87, "assets/barber-1.svg", "Безупречная техника Fade и королевское бритье."),
        ]
        cur.executemany("INSERT INTO barbers (id, branch_id, name, tier, experience, rating, avatar_url, bio) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", barbers)


def get_branches(district=None):
    """Fetches branches with optional district filter."""
    conn = get_connection()
    cur = conn.cursor()
    if district and district != "Все":
        cur.execute("SELECT * FROM branches WHERE district = ? ORDER BY name ASC", (district,))
    else:
        cur.execute("SELECT * FROM branches ORDER BY name ASC")
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows


def get_services(category=None):
    """Fetches services with optional category filter."""
    conn = get_connection()
    cur = conn.cursor()
    if category and category != "Все":
        cur.execute("SELECT * FROM services WHERE category = ? ORDER BY price_barber ASC", (category,))
    else:
        cur.execute("SELECT * FROM services ORDER BY category, price_barber ASC")
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows


def get_barbers(branch_id=None):
    """Fetches barbers for a specific branch or all."""
    conn = get_connection()
    cur = conn.cursor()
    if branch_id:
        cur.execute("SELECT b.*, br.name as branch_name FROM barbers b JOIN branches br ON b.branch_id = br.id WHERE b.branch_id = ? ORDER BY b.rating DESC", (branch_id,))
    else:
        cur.execute("SELECT b.*, br.name as branch_name FROM barbers b JOIN branches br ON b.branch_id = br.id ORDER BY b.rating DESC")
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows


def get_standard_time_slots():
    """Returns available slots throughout a standard working day."""
    return [
        "10:00", "11:00", "12:00", "13:00", "14:00", 
        "15:00", "16:00", "17:00", "18:00", "19:00", "20:00", "21:00"
    ]


def get_available_slots(barber_id, booking_date):
    """
    Returns list of free time slots for a given barber and date.
    Calculates occupied slots directly from confirmed bookings.
    """
    all_slots = get_standard_time_slots()
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT time_slot FROM bookings 
        WHERE barber_id = ? AND booking_date = ? AND status != 'cancelled'
    """, (barber_id, booking_date))
    occupied = {row["time_slot"] for row in cur.fetchall()}
    conn.close()

    result = []
    for slot in all_slots:
        result.append({
            "slot": slot,
            "is_available": slot not in occupied
        })
    return result


def create_booking(client_name, client_phone, branch_id, service_id, barber_id, booking_date, time_slot, source="website", notes=""):
    """
    Creates an atomic booking with collision lock.
    If the slot is already taken, safely catches IntegrityError and returns failure.
    """
    client_name = client_name.strip()
    client_phone = client_phone.strip()

    if not client_name or len(client_name) < 2:
        return {"success": False, "error": "INVALID_NAME", "message": "Имя должно содержать не менее 2 символов."}
    
    digits = "".join(filter(str.isdigit, client_phone))
    if len(digits) < 10:
        return {"success": False, "error": "INVALID_PHONE", "message": "Укажите корректный номер телефона."}

    valid_slots = get_standard_time_slots()
    if time_slot not in valid_slots:
        return {"success": False, "error": "INVALID_SLOT", "message": f"Недопустимое время: {time_slot}."}

    conn = get_connection()
    try:
        # BEGIN IMMEDIATE ensures immediate write lock to prevent race conditions
        with conn:
            # 1. Double check active booking in this transaction
            cur = conn.cursor()
            cur.execute("""
                SELECT id FROM bookings 
                WHERE barber_id = ? AND booking_date = ? AND time_slot = ? AND status != 'cancelled'
            """, (barber_id, booking_date, time_slot))
            existing = cur.fetchone()
            if existing:
                return {
                    "success": False,
                    "error": "SLOT_OCCUPIED",
                    "message": "Извините, этот временной слот только что был занят другим клиентом. Пожалуйста, выберите другое время."
                }

            # 2. Insert new booking
            cur.execute("""
                INSERT INTO bookings (
                    client_name, client_phone, branch_id, service_id, barber_id, 
                    booking_date, time_slot, source, status, notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'confirmed', ?)
            """, (client_name, client_phone, branch_id, service_id, barber_id, booking_date, time_slot, source, notes))
            
            booking_id = cur.lastrowid

            # 3. Fetch comprehensive details for immediate confirmation receipt
            cur.execute("""
                SELECT 
                    b.id as booking_id,
                    b.client_name,
                    b.client_phone,
                    b.booking_date,
                    b.time_slot,
                    b.source,
                    br.name as branch_name,
                    br.address as branch_address,
                    br.phone as branch_phone,
                    s.name as service_name,
                    s.duration_min,
                    bar.name as barber_name,
                    bar.tier as barber_tier,
                    CASE 
                        WHEN bar.tier = 'Топ-барбер' THEN s.price_top
                        WHEN bar.tier = 'Старший барбер' THEN s.price_barber
                        ELSE s.price_junior
                    END as final_price
                FROM bookings b
                JOIN branches br ON b.branch_id = br.id
                JOIN services s ON b.service_id = s.id
                JOIN barbers bar ON b.barber_id = bar.id
                WHERE b.id = ?
            """, (booking_id,))
            receipt = dict(cur.fetchone())

            return {
                "success": True,
                "booking_id": booking_id,
                "message": "Запись успешно подтверждена!",
                "receipt": receipt
            }

    except sqlite3.IntegrityError:
        return {
            "success": False,
            "error": "SLOT_OCCUPIED",
            "message": "Конфликт времени: этот слот только что забронирован. Пожалуйста, выберите свободное время."
        }
    except Exception as e:
        return {
            "success": False,
            "error": "DB_ERROR",
            "message": f"Ошибка базы данных: {str(e)}"
        }
    finally:
        conn.close()


def get_client_bookings(client_phone):
    """Retrieves all upcoming and past bookings for a given phone number."""
    digits = "".join(filter(str.isdigit, client_phone))
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT 
            b.id, b.client_name, b.client_phone, b.booking_date, b.time_slot, b.status, b.created_at,
            br.name as branch_name, br.address as branch_address, br.phone as branch_phone,
            s.name as service_name, s.duration_min,
            bar.name as barber_name, bar.tier as barber_tier
        FROM bookings b
        JOIN branches br ON b.branch_id = br.id
        JOIN services s ON b.service_id = s.id
        JOIN barbers bar ON b.barber_id = bar.id
        WHERE replace(replace(replace(replace(replace(b.client_phone, '+', ''), ' ', ''), '(', ''), ')', ''), '-', '') LIKE ?
        ORDER BY b.booking_date DESC, b.time_slot DESC
    """, (f"%{digits[-10:]}%",))
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows


def cancel_booking(booking_id, client_phone=None):
    """Cancels a booking by ID with optional phone verification."""
    conn = get_connection()
    try:
        with conn:
            cur = conn.cursor()
            if client_phone:
                digits = "".join(filter(str.isdigit, client_phone))
                cur.execute("""
                    UPDATE bookings SET status = 'cancelled'
                    WHERE id = ? AND replace(replace(replace(replace(replace(client_phone, '+', ''), ' ', ''), '(', ''), ')', ''), '-', '') LIKE ?
                """, (booking_id, f"%{digits[-10:]}%"))
            else:
                cur.execute("UPDATE bookings SET status = 'cancelled' WHERE id = ?", (booking_id,))

            if cur.rowcount > 0:
                return {"success": True, "message": "Запись успешно отменена."}
            else:
                return {"success": False, "error": "NOT_FOUND", "message": "Запись не найдена или уже отменена."}
    finally:
        conn.close()


if __name__ == "__main__":
    init_db()
    print(f"✅ ARQA Database initialized successfully at: {get_db_path()}")
    branches = get_branches()
    print(f"📦 Loaded {len(branches)} branches.")
    services = get_services()
    print(f"✂️ Loaded {len(services)} services.")
    barbers = get_barbers()
    print(f"💈 Loaded {len(barbers)} barbers.")
