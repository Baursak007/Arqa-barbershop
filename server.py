"""
ARQA Barbershop - Unified API & Web Server
==========================================
Serves:
1. Static website (HTML, CSS, JS, Assets)
2. JSON REST API for interactive website booking with real-time slot lock
3. Webhook endpoints for WhatsApp and Telegram bots

Uses Python standard library (no pip dependencies required).
"""

import os
import sys
import json
import urllib.parse
from http.server import HTTPServer, SimpleHTTPRequestHandler

# Import database and bot engines
from database import (
    get_branches, get_services, get_barbers, 
    get_available_slots, create_booking, 
    get_client_bookings, cancel_booking, init_db
)
import whatsapp_bot
import telegram_bot

SITE_DIR = os.path.dirname(os.path.abspath(__file__))
PORT = int(os.environ.get("PORT", 8080))


class ArqaHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=SITE_DIR, **kwargs)

    def _send_json(self, status_code, data):
        response_bytes = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(response_bytes)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()
        self.wfile.write(response_bytes)

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        query = urllib.parse.parse_qs(parsed.query)

        # 1. API: Branches
        if path == "/api/branches":
            district = query.get("district", [None])[0]
            branches = get_branches(district)
            self._send_json(200, {"success": True, "branches": branches})
            return

        # 2. API: Services
        elif path == "/api/services":
            category = query.get("category", [None])[0]
            services = get_services(category)
            self._send_json(200, {"success": True, "services": services})
            return

        # 3. API: Barbers
        elif path == "/api/barbers":
            branch_id = query.get("branch_id", [None])[0]
            barbers = get_barbers(branch_id)
            self._send_json(200, {"success": True, "barbers": barbers})
            return

        # 4. API: Available Slots for Barber & Date
        elif path == "/api/slots":
            barber_id = query.get("barber_id", [""])[0]
            date_str = query.get("date", [""])[0]
            if not barber_id or not date_str:
                self._send_json(400, {"success": False, "error": "barber_id and date are required"})
                return
            slots = get_available_slots(barber_id, date_str)
            self._send_json(200, {"success": True, "barber_id": barber_id, "date": date_str, "slots": slots})
            return

        # 5. API: Client Bookings
        elif path == "/api/client-bookings":
            phone = query.get("phone", [""])[0]
            bookings = get_client_bookings(phone)
            self._send_json(200, {"success": True, "bookings": bookings})
            return

        # 6. Webhook: WhatsApp verification challenge (Meta Cloud API)
        elif path == "/webhook/whatsapp":
            mode = query.get("hub.mode", [""])[0]
            token = query.get("hub.verify_token", [""])[0]
            challenge = query.get("hub.challenge", [""])[0]
            if mode == "subscribe" and token == os.environ.get("WHATSAPP_VERIFY_TOKEN", "arqa_token_2026"):
                self.send_response(200)
                self.send_header("Content-Type", "text/plain")
                self.end_headers()
                self.wfile.write(challenge.encode("utf-8"))
                return
            else:
                self.send_response(403)
                self.end_headers()
                return

        # 7. Static Website Serving
        else:
            return super().do_GET()

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        content_length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(content_length)

        try:
            payload = json.loads(body.decode("utf-8")) if body else {}
        except Exception:
            payload = {}

        # 1. API: Create Booking (Atomic collision check)
        if path == "/api/book":
            client_name = payload.get("name", "")
            client_phone = payload.get("phone", "")
            branch_id = payload.get("branch_id", "")
            service_id = payload.get("service_id", "")
            barber_id = payload.get("barber_id", "")
            booking_date = payload.get("date", "")
            time_slot = payload.get("time_slot", "")
            notes = payload.get("notes", "")
            source = payload.get("source", "website")

            res = create_booking(
                client_name=client_name,
                client_phone=client_phone,
                branch_id=branch_id,
                service_id=service_id,
                barber_id=barber_id,
                booking_date=booking_date,
                time_slot=time_slot,
                source=source,
                notes=notes
            )
            status_code = 200 if res["success"] else 409
            self._send_json(status_code, res)
            return

        # 2. API: Cancel Booking
        elif path == "/api/cancel-booking":
            booking_id = payload.get("booking_id")
            phone = payload.get("phone")
            res = cancel_booking(booking_id, phone)
            self._send_json(200 if res["success"] else 400, res)
            return

        # 3. Webhook: WhatsApp Incoming Message (Meta Cloud API or Twilio)
        elif path == "/webhook/whatsapp":
            try:
                # Meta Cloud API format
                if "entry" in payload:
                    for entry in payload.get("entry", []):
                        for change in entry.get("changes", []):
                            val = change.get("value", {})
                            for message in val.get("messages", []):
                                sender = message.get("from")
                                text = message.get("text", {}).get("body", "")
                                reply_text = whatsapp_bot.handle_message(sender, text)
                                print(f"[WhatsApp Inbound] {sender}: {text} -> Reply: {reply_text[:50]}...")
                    self._send_json(200, {"status": "ok"})
                    return
                # Direct JSON format
                sender = payload.get("from", payload.get("sender", ""))
                text = payload.get("text", payload.get("body", ""))
                if sender and text:
                    reply = whatsapp_bot.handle_message(sender, text)
                    self._send_json(200, {"success": True, "reply": reply})
                    return
            except Exception as e:
                print(f"[WhatsApp Webhook Error] {e}")
            self._send_json(200, {"status": "received"})
            return

        # 4. Webhook: Telegram Incoming Update
        elif path == "/webhook/telegram":
            telegram_bot.handle_tg_update(payload)
            self._send_json(200, {"ok": True})
            return

        else:
            self._send_json(404, {"error": "Endpoint not found"})


def run_server():
    init_db()
    server_address = ("", PORT)
    httpd = HTTPServer(server_address, ArqaHandler)
    print(f"🚀 ARQA Barbershop Server running at http://localhost:{PORT}")
    print(f"📁 Static files served from: {SITE_DIR}")
    print(f"⚙️ Endpoints:")
    print(f"   • Website:             http://localhost:{PORT}/")
    print(f"   • API Branches:        http://localhost:{PORT}/api/branches")
    print(f"   • API Services:        http://localhost:{PORT}/api/services")
    print(f"   • API Slots:           http://localhost:{PORT}/api/slots?barber_id=barber-101&date=2026-11-23")
    print(f"   • API Book (POST):     http://localhost:{PORT}/api/book")
    print(f"   • WhatsApp Webhook:    http://localhost:{PORT}/webhook/whatsapp")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping server.")
        httpd.server_close()


if __name__ == "__main__":
    run_server()
