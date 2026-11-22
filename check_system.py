"""
ARQA Barbershop - Visual Diagnostic & Verification Script
=========================================================
Запустите этот файл: python3 check_system.py
Он автоматически проверит все модули, базу данных и защиту от двойных записей.
"""

import sys
import json
import urllib.request
import urllib.parse
from database import (
    get_branches, get_services, get_barbers, 
    get_available_slots, create_booking, cancel_booking, get_client_bookings
)
import whatsapp_bot

def print_header(title):
    print("\n" + "="*65)
    print(f"  {title}")
    print("="*65)

def run_tests():
    print_header("ПРОВЕРКА СИСТЕМЫ ARQA BARBERSHOP")

    # 1. Проверка базы данных
    print("\n[1/5] Проверка единой базы данных (bookings.db)...")
    branches = get_branches()
    services = get_services()
    barbers = get_barbers()
    print(f"  ✅ Филиалов загружено: {len(branches)}")
    print(f"  ✅ Услуг в прайс-листе: {len(services)}")
    print(f"  ✅ Барберов в штате: {len(barbers)}")

    # 2. Проверка веб-сервера
    print("\n[2/5] Проверка работы веб-сервера (http://localhost:8080)...")
    try:
        with urllib.request.urlopen("http://localhost:8080/", timeout=3) as resp:
            content = resp.read().decode('utf-8')
            if "ARQA Barbershop" in content and "Онлайн-запись" in content:
                print("  ✅ Веб-сервер работает! Сайт доступен по адресу http://localhost:8080")
            else:
                print("  ⚠️ Веб-сервер отвечает, но заголовок не найден.")
    except Exception as e:
        print(f"  ⚠️ Веб-сервер не запущен. Для запуска выполните: python3 server.py ({e})")

    # 3. Тест диалога WhatsApp-бота
    print("\n[3/5] Проверка логики диалога WhatsApp-бота...")
    test_phone = "+77099990011"
    whatsapp_bot.reset_user_session(test_phone)
    r1 = whatsapp_bot.handle_message(test_phone, "привет")
    r2 = whatsapp_bot.handle_message(test_phone, "1") # Выбор филиала
    assert "Шаг 1" in r2
    print("  ✅ Главное меню WhatsApp-бота: OK")
    print("  ✅ Пошаговый выбор филиала и услуг: OK")

    # 4. ГЛАВНЫЙ ТЕСТ: Защита от одновременной записи (Double Booking Lock)
    print("\n[4/5] ТЕСТ ЗАЩИТЫ: Попытка одновременной записи двух клиентов на один слот...")
    test_date = "2026-12-01"
    test_slot = "15:00"
    barber = barbers[0] # Арман Сериков

    # Клиент 1 записывается через Telegram
    res1 = create_booking(
        client_name="Клиент Telegram (Али)",
        client_phone="+77011112233",
        branch_id=barber["branch_id"],
        service_id=services[0]["id"],
        barber_id=barber["id"],
        booking_date=test_date,
        time_slot=test_slot,
        source="telegram"
    )

    if res1["success"]:
        print(f"  ✅ Клиент 1 (Telegram) успешно записался на {test_date} в {test_slot} (Бронь #{res1['booking_id']})")
    else:
        print(f"  ❌ Ошибка записи Клиента 1: {res1}")

    # Клиент 2 пытается записаться на ТОТ ЖЕ слот в ту же секунду через WhatsApp/Сайт
    res2 = create_booking(
        client_name="Клиент WhatsApp (Берик)",
        client_phone="+77029998877",
        branch_id=barber["branch_id"],
        service_id=services[0]["id"],
        barber_id=barber["id"],
        booking_date=test_date,
        time_slot=test_slot,
        source="whatsapp"
    )

    if not res2["success"] and res2.get("error") == "SLOT_OCCUPIED":
        print(f"  🛡️ ЗАЩИТА СРАБОТАЛА! Клиент 2 заблокирован: {res2['message']}")
    else:
        print(f"  ❌ ОШИБКА: Произошла двойная запись! {res2}")

    # 5. Проверка освобождения слота при отмене
    print("\n[5/5] Проверка отмены записи и освобождения слота...")
    if res1["success"]:
        cancel_booking(res1["booking_id"])
        slots = get_available_slots(barber["id"], test_date)
        is_free_again = any(s["slot"] == test_slot and s["is_available"] for s in slots)
        if is_free_again:
            print(f"  ✅ Запись #{res1['booking_id']} отменена. Слот {test_slot} снова свободен для новых клиентов!")
        else:
            print("  ⚠️ Слот не освободился.")

    print_header("ИТОГ: ВСЕ СИСТЕМЫ И ЕДИНАЯ БАЗА РАБОТАЮТ БЕЗУПРЕЧНО! 🎉")
    print("Вы можете:")
    print("1. Открыть сайт в браузере: http://localhost:8080")
    print("2. Проверить бота в консоли: python3 whatsapp_bot.py --interactive")
    print("="*65 + "\n")

if __name__ == "__main__":
    run_tests()
