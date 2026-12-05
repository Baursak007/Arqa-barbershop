"""
ARQA Barbershop - Telegram Booking Bot
======================================
Connects directly to the shared SQLite database (database.py) to ensure
synchronized slot booking with WhatsApp Bot and Website.
Clients cannot double-book slots at the same time.

Runs using zero external dependencies (standard Python library urllib & json),
or can be integrated into existing aiogram / telebot codebases.
"""

import os
import sys
import json
import time
import urllib.request
import urllib.parse
from datetime import timedelta

# Import shared database engine
try:
    from database import (
        get_branches, get_services, get_barbers, 
        get_available_slots, create_booking, 
        find_booking, now, BookingError
    )
except ImportError:
    from .database import (
        get_branches, get_services, get_barbers, 
        get_available_slots, create_booking, 
        find_booking, now, BookingError
    )

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "YOUR_BOT_TOKEN_HERE")
API_BASE = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}"

# Chat states
# chat_id -> { "state": ..., "data": {...} }
CHAT_STATES = {}


def call_tg_api(method, payload):
    """Executes a Telegram Bot API HTTP request."""
    if TELEGRAM_TOKEN == "YOUR_BOT_TOKEN_HERE":
        print(f"[TG Mock API] {method}")
        return {"ok": True, "result": {}}

    url = f"{API_BASE}/{method}"
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception as e:
        print(f"[TG API Error] {type(e).__name__}")
        return {"ok": False}


def send_message(chat_id, text, reply_markup=None):
    payload = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "Markdown"
    }
    if reply_markup:
        payload["reply_markup"] = reply_markup
    return call_tg_api("sendMessage", payload)


def edit_message(chat_id, message_id, text, reply_markup=None):
    payload = {
        "chat_id": chat_id,
        "message_id": message_id,
        "text": text,
        "parse_mode": "Markdown"
    }
    if reply_markup:
        payload["reply_markup"] = reply_markup
    return call_tg_api("editMessageText", payload)


def handle_tg_update(update):
    """Processes an incoming Telegram update (Message or CallbackQuery)."""
    # 1. Callback Query (Inline button clicked)
    if "callback_query" in update:
        cb = update["callback_query"]
        chat = cb.get("message", {}).get("chat", {})
        if chat.get("type") != "private":
            return
        chat_id = chat["id"]
        msg_id = cb["message"]["message_id"]
        data = cb.get("data", "")
        call_tg_api("answerCallbackQuery", {"callback_query_id": cb["id"]})

        session = CHAT_STATES.setdefault(chat_id, {"data": {}})
        booking_data = session["data"]

        # Back to Main Menu
        if data == "nav_menu":
            text, markup = get_main_menu()
            edit_message(chat_id, msg_id, text, markup)
            return

        # Start Booking -> Choose Branch
        if data == "nav_book":
            session["data"].clear()
            session["state"] = None
            branches = get_branches()
            keyboard = []
            for b in branches:
                keyboard.append([{"text": f"💈 {b['name']} ({b['district']})", "callback_data": f"br_{b['id']}"}])
            keyboard.append([{"text": "« Назад в меню", "callback_data": "nav_menu"}])
            edit_message(chat_id, msg_id, "📍 *Шаг 1 из 5: Выберите филиал ARQA:*", {"inline_keyboard": keyboard})
            return

        # Choose Branch -> Choose Service
        if data.startswith("br_"):
            branch_id = data[3:]
            booking_data["branch_id"] = branch_id
            services = get_services()
            keyboard = []
            for s in services:
                keyboard.append([{"text": f"✂️ {s['name']} (от {s['price_junior']} ₸)", "callback_data": f"srv_{s['id']}"}])
            keyboard.append([{"text": "« Назад к филиалам", "callback_data": "nav_book"}])
            edit_message(chat_id, msg_id, "✂️ *Шаг 2 из 5: Выберите услугу:*", {"inline_keyboard": keyboard})
            return

        # Choose Service -> Choose Barber
        if data.startswith("srv_") and "branch_id" in booking_data:
            service_id = data[4:]
            booking_data["service_id"] = service_id
            barbers = get_barbers(booking_data["branch_id"])
            keyboard = []
            for bar in barbers:
                keyboard.append([{"text": f"👤 {bar['name']} ({bar['tier']} ⭐{bar['rating']})", "callback_data": f"bar_{bar['id']}"}])
            keyboard.append([{"text": "« Назад к услугам", "callback_data": f"br_{booking_data['branch_id']}"}])
            edit_message(chat_id, msg_id, "💈 *Шаг 3 из 5: Выберите барбера:*", {"inline_keyboard": keyboard})
            return

        # Choose Barber -> Choose Date
        if data.startswith("bar_") and "service_id" in booking_data:
            barber_id = data[4:]
            booking_data["barber_id"] = barber_id
            keyboard = []
            today = now()
            for i in range(4):
                d = today + timedelta(days=i)
                label = ["Сегодня", "Завтра", "Послезавтра"][i] if i < 3 else d.strftime("%d.%m")
                d_str = d.strftime("%Y-%m-%d")
                keyboard.append([{"text": f"📅 {label} ({d_str})", "callback_data": f"dt_{d_str}"}])
            keyboard.append([{"text": "« Назад к мастерам", "callback_data": f"srv_{booking_data['service_id']}"}])
            edit_message(chat_id, msg_id, "📅 *Шаг 4 из 5: Выберите дату визита:*", {"inline_keyboard": keyboard})
            return

        # Choose Date -> Choose Time Slot (Atomic query from database!)
        if data.startswith("dt_") and "barber_id" in booking_data:
            d_str = data[3:]
            booking_data["date"] = d_str
            try:
                slots = get_available_slots(booking_data["barber_id"], d_str, booking_data["service_id"])
            except BookingError as error:
                edit_message(chat_id, msg_id, str(error), {"inline_keyboard": [
                    [{"text": "Начать заново", "callback_data": "nav_book"}],
                ]})
                return
            
            row = []
            keyboard = []
            for slot_info in slots:
                if slot_info["is_available"]:
                    btn_text = f"🟢 {slot_info['slot']}"
                    cb_val = f"tm_{slot_info['slot']}"
                else:
                    btn_text = f"🔴 {slot_info['slot']} (Занято)"
                    cb_val = "noop"
                row.append({"text": btn_text, "callback_data": cb_val})
                if len(row) == 2:
                    keyboard.append(row)
                    row = []
            if row:
                keyboard.append(row)

            keyboard.append([{"text": "« Назад к датам", "callback_data": f"bar_{booking_data['barber_id']}"}])
            edit_message(
                chat_id, msg_id, 
                f"⏰ *Шаг 5 из 5: Выберите свободное время на {d_str}:*\n"
                f"_Зеленые слоты свободны, красные уже заняты на сайте или в WhatsApp_", 
                {"inline_keyboard": keyboard}
            )
            return

        # Choose Time Slot -> Confirm & Ask phone/name
        if data.startswith("tm_") and "date" in booking_data:
            slot_time = data[3:]
            booking_data["time"] = slot_time
            session["state"] = "AWAITING_NAME"

            # Pre-booking summary
            edit_message(
                chat_id, msg_id,
                f"⏰ Выбрано время: *{slot_time}*\n\n"
                f"👤 Пожалуйста, напишите в ответном сообщении ваше *Имя и Телефон* через запятую.\n\n"
                f"_Пример: Азамат, +7 701 555 12 34_\n\n"
                "Отправляя контакты, вы соглашаетесь, что ARQA использует их для организации визита."
            )
            return

        if data == "noop":
            call_tg_api("answerCallbackQuery", {
                "callback_query_id": cb["id"], 
                "text": "Это время уже забронировано другим клиентом!", 
                "show_alert": True
            })
            return

        # View My Bookings
        if data == "nav_my":
            session["state"] = "AWAITING_BOOKING_CODE"
            edit_message(
                chat_id, msg_id,
                "Введите код управления из подтверждения записи."
            )
            return

    # 2. Text Message
    if "message" in update and "text" in update["message"]:
        msg = update["message"]
        if msg["chat"].get("type") != "private":
            return
        chat_id = msg["chat"]["id"]
        text = msg["text"].strip()
        user_info = msg.get("from", {})

        session = CHAT_STATES.setdefault(chat_id, {"data": {}})
        current_state = session.get("state")

        if text.startswith("/start") or text.lower() in ["меню", "menu"]:
            session["state"] = None
            text_reply, markup = get_main_menu()
            send_message(chat_id, text_reply, markup)
            return

        if current_state == "AWAITING_NAME":
            # Parse name and phone
            parts = [p.strip() for p in text.split(",") if p.strip()]
            if len(parts) >= 2:
                client_name = parts[0]
                client_phone = parts[1]
            else:
                client_name = user_info.get("first_name", "Клиент")
                client_phone = text

            booking_data = session["data"]
            
            # ATOMIC BOOKING WITH LOCK CHECK IN DATABASE
            res = create_booking(
                client_name=client_name,
                client_phone=client_phone,
                branch_id=booking_data["branch_id"],
                service_id=booking_data["service_id"],
                barber_id=booking_data["barber_id"],
                booking_date=booking_data["date"],
                time_slot=booking_data["time"],
                source="telegram",
                consent_at=now().isoformat()
            )

            session["state"] = None
            if res["success"]:
                r = res["receipt"]
                success_text = (
                    "🎉 *ВЫ УСПЕШНО ЗАПИСАНЫ В ARQA!* 🎉\n\n"
                    f"🔖 *Номер бронирования: #{res['booking_id']}*\n"
                    f"Код управления: `{res['booking_code']}`\n"
                    f"📍 Филиал: *{r['branch_name']}*\n"
                    f"   Адрес: {r['branch_address']}\n"
                    f"📅 Дата: *{r['booking_date']}* в *{r['time_slot']}*\n"
                    f"✂️ Услуга: *{r['service_name']}*\n"
                    f"💈 Мастер: *{r['barber_name']}* ({r['barber_tier']})\n"
                    f"💰 Стоимость: *{r['final_price']:,} ₸*\n\n"
                    "Мы забронировали этот слот в единой базе. Ждем вас!"
                )
                markup = {"inline_keyboard": [[{"text": "« Главное меню", "callback_data": "nav_menu"}]]}
                send_message(chat_id, success_text, markup)
            else:
                err_text = (
                    "⚠️ *Не удалось записаться:*\n\n"
                    f"{res['message']}\n\n"
                )
                markup = {"inline_keyboard": [[{"text": "📅 Выбрать другое время", "callback_data": f"dt_{booking_data.get('date', '')}"}]]}
                send_message(chat_id, err_text, markup)
            return

        if current_state == "AWAITING_BOOKING_CODE":
            booking = find_booking(text)
            session["state"] = None
            reply = "Запись с таким кодом не найдена."
            if booking:
                reply = (
                    f"Запись №{booking['booking_id']}: {booking['service_name']}\n"
                    f"{booking['booking_date']}, {booking['time_slot']} · {booking['branch_name']}\n"
                    + ("Отменена" if booking["status"] == "cancelled" else "Подтверждена")
                )
            send_message(chat_id, reply, {"inline_keyboard": [[{"text": "« В меню", "callback_data": "nav_menu"}]]})
            return

        # Default fallback
        t, m = get_main_menu()
        send_message(chat_id, t, m)


def get_main_menu():
    text = (
        "💈 *Добро пожаловать в ARQA Barbershop!* 💈\n\n"
        "Сеть барбершопов премиум-класса в Астане.\n"
        "Все записи синхронизированы в реальном времени с сайтом и WhatsApp ботом."
    )
    markup = {
        "inline_keyboard": [
            [{"text": "📅 Записаться онлайн", "callback_data": "nav_book"}],
            [{"text": "📋 Мои активные записи", "callback_data": "nav_my"}],
            [{"text": "🌐 Наш веб-сайт", "url": "https://arqa-barber.kz"}],
        ]
    }
    return text, markup


if __name__ == "__main__":
    print("Telegram Bot module ready. Use with polling or import into existing bot.")
