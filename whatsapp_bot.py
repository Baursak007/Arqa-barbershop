"""
ARQA Barbershop - WhatsApp Booking Bot
======================================
Connects directly to the shared SQLite database (database.py) to ensure
synchronized slot booking with Telegram Bot and Website.
Clients cannot double-book slots at the same time.

Used by the Meta Cloud API webhook and authenticated messaging adapters.
Local dialogue test: python3 whatsapp_bot.py --interactive
"""

import os
import sys
import json
import re
from datetime import timedelta

# Import shared database engine
try:
    from database import (
        get_branches, get_services, get_barbers, 
        get_available_slots, create_booking, 
        get_client_bookings, cancel_booking, now, BookingError, init_db
    )
except ImportError:
    from .database import (
        get_branches, get_services, get_barbers, 
        get_available_slots, create_booking, 
        get_client_bookings, cancel_booking, now, BookingError, init_db
    )

# In-memory session state machine for active chats
# user_phone -> { "state": ..., "data": {...} }
USER_SESSIONS = {}

# Session States
STATE_MENU = "MENU"
STATE_CHOOSE_BRANCH = "CHOOSE_BRANCH"
STATE_CHOOSE_SERVICE = "CHOOSE_SERVICE"
STATE_CHOOSE_BARBER = "CHOOSE_BARBER"
STATE_CHOOSE_DATE = "CHOOSE_DATE"
STATE_CHOOSE_TIME = "CHOOSE_TIME"
STATE_ENTER_NAME = "ENTER_NAME"
STATE_CONFIRM = "CONFIRM"


def get_user_session(user_phone):
    """Retrieves or initializes user conversation session."""
    if user_phone not in USER_SESSIONS:
        USER_SESSIONS[user_phone] = {
            "state": STATE_MENU,
            "data": {
                "branch": None,
                "service": None,
                "barber": None,
                "date": None,
                "time": None,
                "name": None
            }
        }
    return USER_SESSIONS[user_phone]


def reset_user_session(user_phone):
    """Resets session to main menu."""
    USER_SESSIONS[user_phone] = {
        "state": STATE_MENU,
        "data": {}
    }


def format_main_menu():
    return (
        "💈 *Добро пожаловать в ARQA Barbershop!* 💈\n\n"
        "Мы — сеть концептуальных барбершопов в Астане. Выберите действие, отправив цифру:\n\n"
        "1️⃣ — Записаться на стрижку\n"
        "2️⃣ — Мои активные записи\n"
        "3️⃣ — Наши филиалы и адреса\n"
        "4️⃣ — Прайс-лист и услуги\n"
        "5️⃣ — Связаться с администратором\n\n"
        "Для отмены или возврата в меню отправьте *0* в любой момент."
    )


def handle_message(user_phone, text):
    """
    Main dialogue router for incoming WhatsApp messages.
    Returns the text reply to send back to the user.
    """
    text = text.strip()
    session = get_user_session(user_phone)
    state = session["state"]
    data = session["data"]

    # Global reset command
    if text in ["0", "меню", "menu", "отмена", "reset", "стоп"]:
        reset_user_session(user_phone)
        return format_main_menu()

    # STATE: MAIN MENU
    if state == STATE_MENU:
        if text == "1" or "запис" in text.lower():
            session["state"] = STATE_CHOOSE_BRANCH
            branches = get_branches()
            session["available_branches"] = branches
            
            msg = "📍 *Шаг 1 из 5: Выберите филиал ARQA*\n\nОтправьте номер филиала:\n"
            for idx, b in enumerate(branches, 1):
                msg += f"\n*{idx}* — {b['name']} ({b['district']})\n   Адрес: {b['address']}\n"
            msg += "\n_Отправьте номер (например, 1)_"
            return msg

        elif text == "2" or "мои" in text.lower():
            bookings = get_client_bookings(user_phone)
            if not bookings:
                return "У вас пока нет активных записей в ARQA.\n\nОтправьте *1*, чтобы записаться!"
            
            msg = "📋 *Ваши записи в ARQA:*\n"
            for b in bookings:
                status_icon = "✅" if b["status"] == "confirmed" else "❌"
                msg += (
                    f"\n{status_icon} *Запись #{b['id']}* ({b['status']})\n"
                    f"📅 Дата: {b['booking_date']} в {b['time_slot']}\n"
                    f"💈 Филиал: {b['branch_name']}\n"
                    f"✂️ Услуга: {b['service_name']}\n"
                    f"👤 Барбер: {b['barber_name']} ({b['barber_tier']})\n"
                )
            msg += "\nДля отмены записи напишите: *отменить [номер]* (например: отменить 1)"
            return msg

        elif "отменить" in text.lower():
            match = re.search(r'\d+', text)
            if match:
                b_id = int(match.group())
                res = cancel_booking(b_id, user_phone)
                return res["message"]
            return "Укажите номер записи для отмены, например: *отменить 1*"

        elif text == "3" or "филиал" in text.lower():
            branches = get_branches()
            msg = "📍 *Филиалы ARQA Barbershop в Астане:*\n"
            for b in branches:
                msg += (
                    f"\n• *{b['name']}* ({b['district']})\n"
                    f"  Адрес: {b['address']}\n"
                    f"  Часы работы: {b['hours']}\n"
                    f"  Телефон: {b['phone']}\n"
                )
            msg += "\nОтправьте *1*, чтобы выбрать филиал и записаться."
            return msg

        elif text == "4" or "прайс" in text.lower() or "цен" in text.lower():
            services = get_services()
            msg = "💰 *Прайс-лист ARQA (в тенге):*\n\n"
            msg += "_Цены указаны для категорий: Барбер / Старший / Топ_\n"
            for s in services:
                msg += f"\n• *{s['name']}* (~{s['duration_min']} мин)\n"
                msg += f"  {s['price_junior']:,} ₸ / {s['price_barber']:,} ₸ / {s['price_top']:,} ₸\n"
            msg += "\nОтправьте *1*, чтобы перейти к записи."
            return msg

        elif text == "5" or "админ" in text.lower():
            return (
                "📞 *Связь с администрацией ARQA:*\n\n"
                "• Единый Call-центр: +7 700 710 01 01\n"
                "• WhatsApp менеджера: https://wa.me/77007100101\n"
                "• Наш сайт: https://arqa-barber.kz\n"
                "• Instagram: @arqa.barbershop\n\n"
                "Мы всегда на связи ежедневно с 09:00 до 22:00!"
            )
        else:
            return format_main_menu()

    # STATE: CHOOSE BRANCH
    elif state == STATE_CHOOSE_BRANCH:
        branches = session.get("available_branches", get_branches())
        try:
            choice = int(text)
            if 1 <= choice <= len(branches):
                selected_branch = branches[choice - 1]
                data["branch"] = selected_branch
                session["state"] = STATE_CHOOSE_SERVICE
                
                services = get_services()
                session["available_services"] = services
                msg = (
                    f"Выбран филиал: *{selected_branch['name']}*\n\n"
                    f"✂️ *Шаг 2 из 5: Выберите услугу*\n\n"
                )
                for idx, s in enumerate(services, 1):
                    msg += f"*{idx}* — {s['name']} (от {s['price_junior']:,} ₸, ~{s['duration_min']} мин)\n"
                msg += "\n_Отправьте номер услуги (например, 1)_"
                return msg
            else:
                return f"Пожалуйста, введите число от 1 до {len(branches)} или *0* для отмены."
        except ValueError:
            return f"Пожалуйста, отправьте цифру от 1 до {len(branches)}."

    # STATE: CHOOSE SERVICE
    elif state == STATE_CHOOSE_SERVICE:
        services = session.get("available_services", get_services())
        try:
            choice = int(text)
            if 1 <= choice <= len(services):
                selected_service = services[choice - 1]
                data["service"] = selected_service
                session["state"] = STATE_CHOOSE_BARBER

                barbers = get_barbers(data["branch"]["id"])
                session["available_barbers"] = barbers

                msg = (
                    f"Услуга: *{selected_service['name']}*\n\n"
                    f"💈 *Шаг 3 из 5: Выберите барбера*\n\n"
                )
                for idx, b in enumerate(barbers, 1):
                    msg += f"*{idx}* — {b['name']} ({b['tier']}, опыт {b['experience']}, ⭐ {b['rating']})\n"
                msg += f"*{len(barbers) + 1}* — Любой свободный мастер\n"
                msg += "\n_Отправьте номер барбера_"
                return msg
            else:
                return f"Пожалуйста, введите число от 1 до {len(services)}."
        except ValueError:
            return f"Пожалуйста, отправьте цифру от 1 до {len(services)}."

    # STATE: CHOOSE BARBER
    elif state == STATE_CHOOSE_BARBER:
        barbers = session.get("available_barbers", get_barbers(data["branch"]["id"]))
        try:
            choice = int(text)
            if 1 <= choice <= len(barbers):
                selected_barber = barbers[choice - 1]
                data["barber"] = selected_barber
            elif choice == len(barbers) + 1:
                # Any barber
                data["barber"] = barbers[0]
            else:
                return f"Пожалуйста, введите число от 1 до {len(barbers) + 1}."

            session["state"] = STATE_CHOOSE_DATE
            
            # Generate next 4 days options
            today = now()
            days = []
            for i in range(4):
                d = today + timedelta(days=i)
                day_name = ["Сегодня", "Завтра", "Послезавтра"][i] if i < 3 else d.strftime("%d.%m (%A)")
                days.append((d.strftime("%Y-%m-%d"), day_name))
            session["available_dates"] = days

            msg = (
                f"Мастер: *{data['barber']['name']}* ({data['barber']['tier']})\n\n"
                f"📅 *Шаг 4 из 5: Выберите день*\n\n"
            )
            for idx, (dt_val, dt_label) in enumerate(days, 1):
                msg += f"*{idx}* — {dt_label} ({dt_val})\n"
            msg += "\n_Отправьте номер даты (например, 1)_"
            return msg
        except ValueError:
            return f"Пожалуйста, отправьте цифру."

    # STATE: CHOOSE DATE
    elif state == STATE_CHOOSE_DATE:
        days = session.get("available_dates", [])
        try:
            choice = int(text)
            if 1 <= choice <= len(days):
                selected_date = days[choice - 1][0]
                data["date"] = selected_date
                session["state"] = STATE_CHOOSE_TIME

                # Check atomic slot availability from database!
                try:
                    slots = get_available_slots(data["barber"]["id"], selected_date, data["service"]["id"])
                except BookingError as error:
                    session["state"] = STATE_CHOOSE_DATE
                    return f"{error}\nОтправьте *0*, чтобы вернуться в меню."
                free_slots = [s for s in slots if s["is_available"]]
                session["free_slots"] = free_slots

                if not free_slots:
                    session["state"] = STATE_CHOOSE_DATE
                    return (
                        f"К сожалению, у мастера {data['barber']['name']} на {selected_date} нет свободных окон.\n\n"
                        "Отправьте *0*, чтобы выбрать другого мастера или другую дату."
                    )

                msg = (
                    f"Дата: *{selected_date}*\n\n"
                    f"⏰ *Шаг 5 из 5: Выберите свободное время*\n\n"
                    f"_Показаны только доступные слоты из единой базы:_\n\n"
                )
                for idx, slot_info in enumerate(free_slots, 1):
                    msg += f"*{idx}* — {slot_info['slot']}\n"
                msg += "\n_Отправьте номер свободного времени_"
                return msg
            else:
                return f"Пожалуйста, выберите число от 1 до {len(days)}."
        except ValueError:
            return "Пожалуйста, отправьте цифру."

    # STATE: CHOOSE TIME
    elif state == STATE_CHOOSE_TIME:
        free_slots = session.get("free_slots", [])
        try:
            choice = int(text)
            if 1 <= choice <= len(free_slots):
                selected_slot = free_slots[choice - 1]["slot"]
                data["time"] = selected_slot
                session["state"] = STATE_ENTER_NAME

                return (
                    f"Выбрано время: *{selected_slot}*\n\n"
                    "👤 *Как к вам обращаться?*\n"
                    "Напишите ваше имя:"
                )
            else:
                return f"Пожалуйста, выберите число от 1 до {len(free_slots)}."
        except ValueError:
            return "Пожалуйста, отправьте номер слота."

    # STATE: ENTER NAME
    elif state == STATE_ENTER_NAME:
        name = text.strip()
        if len(name) < 2:
            return "Пожалуйста, введите корректное имя (не менее 2 букв):"
        
        data["name"] = name
        session["state"] = STATE_CONFIRM

        # Calculate exact price based on barber tier
        barber_tier = data["barber"]["tier"]
        srv = data["service"]
        if barber_tier == "Топ-барбер":
            price = srv["price_top"]
        elif barber_tier == "Старший барбер":
            price = srv["price_barber"]
        else:
            price = srv["price_junior"]
        data["price"] = price

        return (
            "💈 *Проверьте детали записи в ARQA Barbershop:*\n\n"
            f"👤 Клиент: *{data['name']}*\n"
            f"📱 Телефон: *{user_phone}*\n"
            f"📍 Филиал: *{data['branch']['name']}*\n"
            f"   Адрес: {data['branch']['address']}\n"
            f"✂️ Услуга: *{data['service']['name']}*\n"
            f"💈 Мастер: *{data['barber']['name']}* ({barber_tier})\n"
            f"📅 Дата: *{data['date']}*\n"
            f"⏰ Время: *{data['time']}*\n"
            f"💰 Стоимость: *{price:,} ₸*\n\n"
            "Подтверждая запись, вы соглашаетесь, что ARQA использует ваши контакты для организации визита.\n\n"
            "Отправьте *1* для подтверждения записи\n"
            "Отправьте *0* для отмены"
        )

    # STATE: CONFIRM
    elif state == STATE_CONFIRM:
        if text.lower() in {"1", "да", "подтвердить"}:
            # ATOMIC BOOKING WITH LOCK CHECK IN DATABASE
            res = create_booking(
                client_name=data["name"],
                client_phone=user_phone,
                branch_id=data["branch"]["id"],
                service_id=data["service"]["id"],
                barber_id=data["barber"]["id"],
                booking_date=data["date"],
                time_slot=data["time"],
                source="whatsapp",
                consent_at=now().isoformat()
            )

            reset_user_session(user_phone)

            if res["success"]:
                receipt = res["receipt"]
                return (
                    "🎉 *ВЫ УСПЕШНО ЗАПИСАНЫ!* 🎉\n\n"
                    f"🔖 *Номер бронирования: #{res['booking_id']}*\n"
                    f"Код управления: `{res['booking_code']}`\n\n"
                    f"📍 *Куда подойти:* {receipt['branch_name']}\n"
                    f"   {receipt['branch_address']}\n"
                    f"📅 *Когда:* {receipt['booking_date']} в {receipt['time_slot']}\n"
                    f"💈 *Ваш мастер:* {receipt['barber_name']} ({receipt['barber_tier']})\n"
                    f"✂️ *Услуга:* {receipt['service_name']}\n"
                    f"💰 *Сумма к оплате:* {receipt['final_price']:,} ₸ (Kaspi QR / Наличные / Карта)\n\n"
                    "☕ Вас ждет свежий кофе, чай и отличная стрижка.\n"
                    "Если ваши планы изменятся, пожалуйста, предупредите нас заранее за 2 часа.\n\n"
                    "Ждем вас в ARQA!"
                )
            else:
                return (
                    f"⚠️ *Не удалось завершить запись:*\n\n"
                    f"{res['message']}\n\n"
                    "Отправьте *1*, чтобы выбрать другое время."
                )
        else:
            reset_user_session(user_phone)
            return "Запись отменена. Отправьте *1*, если захотите записаться снова."

    return format_main_menu()


# CLI interactive mode for developer testing
if __name__ == "__main__":
    if "--interactive" in sys.argv or len(sys.argv) == 1:
        init_db()
        print("\n" + "="*60)
        print("  ARQA BARBERSHOP - WHATSAPP BOT INTERACTIVE SIMULATOR")
        print("  Testing dialogue flow directly with bookings.db")
        print("="*60 + "\n")
        
        test_phone = "+77001234567"
        print(f"Connected as user: {test_phone}\n")
        print("Bot:", handle_message(test_phone, "привет"))
        
        while True:
            try:
                user_input = input("\nYou: ")
                if not user_input:
                    continue
                if user_input.lower() in ["exit", "quit", "выход"]:
                    print("Exiting WhatsApp simulator.")
                    break
                reply = handle_message(test_phone, user_input)
                print(f"\nBot:\n{reply}")
            except (KeyboardInterrupt, EOFError):
                break
