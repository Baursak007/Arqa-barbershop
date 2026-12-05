"""Exercise the booking API in an isolated temporary SQLite database."""

import concurrent.futures
import json
import os
import sqlite3
import threading
import unittest
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import database as db
from server import ArqaHandler, ThreadingHTTPServer
import telegram_bot
import whatsapp_bot


class BookingSystem(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(TemporaryDirectory())
        old_path = os.environ.get("ARQA_DB_PATH")
        if old_path is None:
            self.addCleanup(os.environ.pop, "ARQA_DB_PATH", None)
        else:
            self.addCleanup(os.environ.__setitem__, "ARQA_DB_PATH", old_path)
        os.environ["ARQA_DB_PATH"] = str(Path(folder) / "test.sqlite3")
        db.init_db()
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), ArqaHandler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.day = (db.now().date() + timedelta(days=2)).isoformat()
        self.selection = {"name": "Тест ARQA", "phone": "+77000000000", "branch_id": "branch-esil",
                          "service_id": "srv-combo", "barber_id": "barber-101", "date": self.day,
                          "time_slot": "11:00", "consent": True}

    def request(self, path, payload=None, headers=None):
        data = None if payload is None else json.dumps(payload).encode()
        request = Request(f"http://127.0.0.1:{self.server.server_port}{path}", data=data,
                          headers={"Content-Type": "application/json", **(headers or {})})
        try:
            response = urlopen(request, timeout=5)
        except HTTPError as error:
            response = error
        with response:
            body = response.read()
            if response.headers.get_content_type() == "application/json":
                body = json.loads(body)
            return response.code, body

    def available(self):
        path = f"/api/slots?barber_id=barber-101&date={self.day}&service_id=srv-combo"
        status, data = self.request(path)
        self.assertEqual(status, 200)
        return {item["slot"] for item in data["slots"] if item["is_available"]}

    def test_booking_round_trip(self):
        self.assertIn("11:00", self.available())
        status, booked = self.request("/api/book", self.selection)
        self.assertEqual(status, 201)
        self.assertEqual(booked["receipt"]["final_price"], 11000)
        self.assertNotIn("client_phone", booked["receipt"])
        for time in ("10:00", "10:30", "11:00", "11:30", "12:00"):
            self.assertNotIn(time, self.available())
        self.assertIn("12:30", self.available())
        self.assertEqual(self.request("/api/booking", {"code": "0" * 32})[0], 404)
        self.assertEqual(self.request("/api/cancel-booking", {"booking_id": booked["booking_id"]})[0], 404)
        status, lookup = self.request("/api/booking", {"code": booked["booking_code"]})
        self.assertEqual(status, 200)
        self.assertTrue(lookup["booking"]["can_cancel"])
        self.assertEqual(self.request("/api/cancel-booking", {"code": booked["booking_code"]})[0], 200)
        self.assertEqual(self.request("/api/cancel-booking", {"code": booked["booking_code"]})[0], 200)
        self.assertIn("11:00", self.available())
        self.assertEqual(self.request("/api/booking", {"code": booked["booking_code"]})[1]["booking"]["status"], "cancelled")

    def test_parallel_channels_and_duration(self):
        gate = threading.Barrier(2)
        def via_website():
            gate.wait()
            return self.request("/api/book", self.selection)[0]
        def via_telegram():
            gate.wait()
            return db.create_booking("Тест Telegram", "87001112233", "branch-esil", "srv-haircut",
                                     "barber-101", self.day, "11:30", source="telegram")["success"]
        with concurrent.futures.ThreadPoolExecutor() as pool:
            web = pool.submit(via_website)
            bot = pool.submit(via_telegram)
            self.assertIn((web.result(), bot.result()), [(201, False), (409, True)])
        with sqlite3.connect(db.get_db_path()) as connection:
            self.assertEqual(connection.execute("SELECT count(*) FROM bookings").fetchone()[0], 1)

    def test_validation_and_public_files(self):
        for values in ({"consent": False}, {"branch_id": "branch-expo"}, {"time_slot": "09:00"},
                       {"time_slot": "21:30"}, {"date": "2026-02-30"}, {"date": "20260201"},
                       {"date": (db.now().date() - timedelta(days=1)).isoformat()},
                       {"name": []}, {"phone": "123"}, {"service_id": "absent"}):
            with self.subTest(values=values):
                self.assertEqual(self.request("/api/book", self.selection | values)[0], 400)
        self.assertEqual(self.request("/api/book", [1, 2])[0], 400)
        for path in ("/bookings.db", "/.git/config", "/server.py", "/assets/../database.py",
                     "/api/client-bookings?phone=", "/assets/"):
            with self.subTest(path=path):
                self.assertEqual(self.request(path)[0], 404)
        self.assertEqual(self.request("/webhook/telegram", {})[0], 403)
        self.assertEqual(self.request("/webhook/whatsapp", {"from": "77000000000", "text": "Меню"})[0], 403)
        self.assertEqual(self.request("/")[0], 200)
        self.assertEqual(self.request("/assets/catalog.json")[0], 200)
        status, catalog = self.request("/api/catalog")
        self.assertEqual(status, 200)
        self.assertEqual((len(catalog["branches"]), len(catalog["services"]), len(catalog["barbers"])), (6, 10, 13))

    def test_legacy_schema_and_record(self):
        # Model the previous deployment by dropping only the newly introduced columns.
        with sqlite3.connect(db.get_db_path()) as connection:
            connection.execute("DROP INDEX idx_booking_code")
            for field in ("manage_hash", "duration_min", "consent_at"):
                connection.execute(f"ALTER TABLE bookings DROP COLUMN {field}")
            connection.execute("""INSERT INTO bookings
                (client_name, client_phone, branch_id, service_id, barber_id, booking_date, time_slot, source)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                ("Запись прежней версии", "8 (700) 000-00-00", "branch-esil", "srv-combo",
                 "barber-101", self.day, "11:00", "whatsapp"))
        db.init_db()
        db.init_db()
        self.assertNotIn("12:00", self.available())
        legacy = db.get_client_bookings("+77000000000")[0]
        self.assertEqual(legacy["duration_min"], 70)
        self.assertFalse(db.cancel_booking(legacy["id"], "+77000000001")["success"])
        self.assertTrue(db.cancel_booking(legacy["id"], "+77000000000")["success"])
        self.assertIn("12:00", self.available())

    def test_branch_hours_and_service_rules(self):
        day = db.visit_day(self.day, db.now())
        weekend = day + timedelta(days=(5 - day.weekday()) % 7)
        weekday = day + timedelta(days=(0 - day.weekday()) % 7)
        weekend_slots = db.get_available_slots("barber-501", weekend.isoformat(), "srv-student")
        self.assertEqual(weekend_slots, [])
        weekday_slots = db.get_available_slots("barber-501", weekday.isoformat(), "srv-student")
        self.assertEqual(weekday_slots[0]["slot"], "10:00")
        self.assertEqual(weekday_slots[-1]["slot"], "14:00")
        self.assertEqual(self.request("/api/book", self.selection | {"service_id": "srv-father-son"})[1]["error"],
                         "CONTACT_REQUIRED")
        status, booked = self.request("/api/book", self.selection)
        self.assertEqual(status, 201)
        visit = db.visit_start(day, self.selection["time_slot"])
        with patch.object(db, "now", return_value=visit - timedelta(minutes=90)):
            self.assertEqual(self.request("/api/cancel-booking", {"code": booked["booking_code"]})[0], 409)

    def test_bot_menu_with_authenticated_adapter(self):
        with patch.dict(os.environ, {"WHATSAPP_ADAPTER_TOKEN": "local-test-secret"}):
            headers = {"X-ARQA-Adapter-Token": "local-test-secret"}
            status, response = self.request("/webhook/whatsapp", {"from": "77000000000", "text": "меню"}, headers)
            self.assertEqual(status, 200)
            self.assertIn("ARQA", response["reply"])
            status, response = self.request("/webhook/whatsapp", {"from": "77000000000", "text": "1"}, headers)
            self.assertEqual(status, 200)
            self.assertIn("Шаг 1", response["reply"])
        with patch.dict(os.environ, {"TELEGRAM_WEBHOOK_SECRET": "local-telegram-secret"}), \
             patch.object(telegram_bot, "send_message") as send_message:
            message = {"message": {"chat": {"id": 42, "type": "private"}, "text": "/start"}}
            status, _ = self.request("/webhook/telegram", message, {"X-Telegram-Bot-Api-Secret-Token": "local-telegram-secret"})
            self.assertEqual(status, 200)
            send_message.assert_called_once()
        whatsapp_bot.reset_user_session("+77000000000")


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(BookingSystem)
    if not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful():
        raise SystemExit(1)
    print("ARQA API checks passed")
