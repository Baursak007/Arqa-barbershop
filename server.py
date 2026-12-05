"""Same-origin HTTP API and public assets for ARQA."""

import hashlib
import hmac
import json
import logging
import os
import re
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from threading import Lock
from urllib.parse import parse_qs, urlsplit
from urllib.request import Request, urlopen

import database as db
import telegram_bot
import whatsapp_bot

PUBLIC_FILE = re.compile(r"/(?:index\.html|css/styles\.css|js/app\.js|assets/[a-z0-9-]+\.(?:svg|webp|json|woff2))")
FORM_LIMIT = 8_192
WEBHOOK_LIMIT = 256_000
BOT_LOCKS = {"telegram": Lock(), "whatsapp": Lock()}


class RequestError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def secret_matches(expected, supplied):
    return bool(expected) and hmac.compare_digest(expected.encode(), supplied.encode())


class ArqaHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(db.ROOT), **kwargs)

    def log_request(self, code="-", size="-"):
        logging.info("%s %s %s", self.command, urlsplit(self.path).path, code)

    def setup(self):
        super().setup()
        self.connection.settimeout(15)

    def end_headers(self):
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
        self.send_header("X-Frame-Options", "DENY")
        super().end_headers()

    def respond(self, status, data, content_type="application/json; charset=utf-8"):
        body = (json.dumps(data, ensure_ascii=False) if content_type.startswith("application/json") else data).encode()
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def failure(self, status, message, code="REQUEST_ERROR"):
        self.respond(status, {"success": False, "error": code, "message": message})

    def send_head(self):
        path = urlsplit(self.path).path
        if path == "/":
            self.path = "/index.html"
        elif not PUBLIC_FILE.fullmatch(path):
            return self.send_error(404)
        target = db.ROOT / self.path.split("?", 1)[0].lstrip("/")
        if target.resolve() == db.get_db_path() or not target.resolve().is_relative_to(db.ROOT):
            return self.send_error(404)
        return super().send_head()

    def do_GET(self):
        parsed = urlsplit(self.path)
        path = parsed.path
        query = {key: values[0] for key, values in parse_qs(parsed.query).items()}
        try:
            if path == "/api/catalog":
                self.respond(200, {"success": True, "branches": db.get_branches(),
                                   "services": db.get_services(), "barbers": db.get_barbers(),
                                   "today": db.now().date().isoformat(), "booking_days": db.BOOKING_DAYS})
            elif path == "/api/slots":
                slots = db.get_available_slots(query.get("barber_id"), query.get("date"),
                                               query.get("service_id", "srv-haircut"))
                self.respond(200, {"success": True, "slots": slots})
            elif path == "/api/branches":
                self.respond(200, {"success": True, "branches": db.get_branches(query.get("district"))})
            elif path == "/api/services":
                self.respond(200, {"success": True, "services": db.get_services(query.get("category"))})
            elif path == "/api/barbers":
                self.respond(200, {"success": True, "barbers": db.get_barbers(query.get("branch_id"))})
            elif path == "/webhook/whatsapp":
                if query.get("hub.mode") != "subscribe" or not secret_matches(
                    os.environ.get("WHATSAPP_VERIFY_TOKEN"), query.get("hub.verify_token", "")
                ):
                    raise RequestError(403, "Доступ запрещён.")
                self.respond(200, query.get("hub.challenge", ""), "text/plain; charset=utf-8")
            elif path.startswith(("/api/", "/webhook/")):
                raise RequestError(404, "Страница не найдена.")
            else:
                super().do_GET()
        except db.BookingError as error:
            self.failure(400, str(error), error.code)
        except RequestError as error:
            self.failure(error.status, str(error))
        except Exception:
            logging.exception("GET handler failed")
            self.failure(500, "Сервис временно недоступен.")

    def read_json(self, limit):
        if self.headers.get_content_type() != "application/json":
            raise RequestError(415, "Ожидается JSON.")
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = 0
        if length > limit:
            raise RequestError(413, "Запрос слишком большой.")
        if length <= 0:
            raise RequestError(400, "Пустой запрос.")
        raw = self.rfile.read(length)
        try:
            payload = json.loads(raw)
        except (UnicodeError, ValueError, RecursionError):
            payload = None
        if not isinstance(payload, dict):
            raise RequestError(400, "Проверьте формат запроса.")
        return raw, payload

    def do_POST(self):
        path = urlsplit(self.path).path
        try:
            if path in ("/webhook/telegram", "/webhook/whatsapp"):
                raw, data = self.read_json(WEBHOOK_LIMIT)
                channel = path.rsplit("/", 1)[-1]
                with BOT_LOCKS[channel]:
                    self.handle_webhook(channel, raw, data)
                return
            if path not in ("/api/book", "/api/booking", "/api/cancel-booking"):
                raise RequestError(404, "Страница не найдена.")
            _, data = self.read_json(FORM_LIMIT)
            if path == "/api/book":
                if data.get("consent") is not True:
                    raise RequestError(400, "Подтвердите согласие на обработку контактов для записи.")
                result = db.create_booking(
                    data.get("name"), data.get("phone"), data.get("branch_id"), data.get("service_id"),
                    data.get("barber_id"), data.get("date"), data.get("time_slot"), notes=data.get("notes", ""),
                    consent_at=db.now().isoformat(),
                )
                status = 201 if result["success"] else 409 if result["error"] == "SLOT_OCCUPIED" else 400
                self.respond(status, result)
            elif path == "/api/booking":
                booking = db.find_booking(data.get("code"))
                if booking is None:
                    raise RequestError(404, "Запись с таким кодом не найдена.")
                self.respond(200, {"success": True, "booking": booking})
            else:
                result = db.cancel_booking(code=data.get("code"))
                status = 200 if result["success"] else 404 if result["error"] == "NOT_FOUND" else 409
                self.respond(status, result)
        except RequestError as error:
            self.failure(error.status, str(error))
        except Exception:
            logging.exception("POST handler failed")
            self.failure(500, "Сервис временно недоступен.")

    def handle_webhook(self, channel, raw, data):
        if channel == "telegram":
            if not secret_matches(os.environ.get("TELEGRAM_WEBHOOK_SECRET"),
                                  self.headers.get("X-Telegram-Bot-Api-Secret-Token", "")):
                raise RequestError(403, "Доступ запрещён.")
            telegram_bot.handle_tg_update(data)
            self.respond(200, {"ok": True})
            return

        if secret_matches(os.environ.get("WHATSAPP_ADAPTER_TOKEN"), self.headers.get("X-ARQA-Adapter-Token", "")):
            sender = db.phone_number(data.get("from", data.get("sender")))
            text = data.get("text", data.get("body"))
            if not sender or not isinstance(text, str):
                raise RequestError(400, "Укажите отправителя и текст.")
            self.respond(200, {"success": True, "reply": whatsapp_bot.handle_message(sender, text)})
            return

        secret = os.environ.get("WHATSAPP_APP_SECRET")
        signature = "sha256=" + hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest() if secret else None
        if not secret_matches(signature, self.headers.get("X-Hub-Signature-256", "")):
            raise RequestError(403, "Доступ запрещён.")
        for entry in data.get("entry", []):
            for change in entry.get("changes", []):
                for message in change.get("value", {}).get("messages", []):
                    sender = db.phone_number(message.get("from"))
                    if sender and message.get("type") == "text":
                        reply = whatsapp_bot.handle_message(sender, message["text"]["body"])
                        send_whatsapp(sender, reply)
        self.respond(200, {"ok": True})


def send_whatsapp(sender, text):
    version = os.environ.get("WHATSAPP_GRAPH_VERSION", "")
    number_id = os.environ.get("WHATSAPP_PHONE_NUMBER_ID", "")
    token = os.environ.get("WHATSAPP_ACCESS_TOKEN", "")
    if not re.fullmatch(r"v\d+\.\d+", version) or not number_id.isdigit() or not token:
        raise RuntimeError("WhatsApp send configuration is incomplete")
    body = {"messaging_product": "whatsapp", "to": sender.lstrip("+"), "type": "text", "text": {"body": text}}
    request = Request(f"https://graph.facebook.com/{version}/{number_id}/messages",
                      json.dumps(body).encode(), {"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    with urlopen(request, timeout=10):
        pass


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    db.init_db()
    port = int(os.environ.get("PORT", "8080"))
    with ThreadingHTTPServer((os.environ.get("HOST", "127.0.0.1"), port), ArqaHandler) as server:
        print(f"ARQA listening on port {port}", flush=True)
        server.serve_forever()
