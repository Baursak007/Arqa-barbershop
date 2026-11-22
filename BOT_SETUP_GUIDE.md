# ARQA Barbershop — Инструкция по синхронизации WhatsApp-бота, Telegram-бота и Сайта

Данный комплекс решает главную задачу: **единая база данных (`bookings.db`)** и **исключение двойного бронирования в одно и то же время**.

---

## 1. Архитектура единой базы данных и защита от конфликтов

Все каналы записи:
- **Веб-сайт** (`index.html` через API `server.py`)
- **WhatsApp-бот** (`whatsapp_bot.py`)
- **Telegram-бот** (`telegram_bot.py` или ваш существующий бот)

обращаются к **одному и тому же файлу базы данных SQLite**: `bookings.db`.

### Как предотвращается одновременная запись (Double Booking):
1. **Атомарная транзакция (`BEGIN IMMEDIATE`):**
   При попытке записи база данных захватывает эксклюзивную блокировку на запись.
2. **Уникальный индекс в схеме БД:**
   ```sql
   CREATE UNIQUE INDEX idx_unique_active_booking 
   ON bookings (barber_id, booking_date, time_slot) 
   WHERE status != 'cancelled';
   ```
3. Если Клиент А в Telegram и Клиент Б в WhatsApp нажимают кнопку бронирования одного и того же слота в одну и ту же миллисекунду:
   - Первый запрос успешно фиксируется в базе со статусом `confirmed`.
   - Второй запрос немедленно отклоняется базой (`IntegrityError`), и клиент получает вежливое оповещение:
     > *"Извините, этот временной слот только что был занят другим клиентом. Пожалуйста, выберите другое время."*

---

## 2. Запуск и тестирование WhatsApp-бота

Файл: `whatsapp_bot.py`

### А. Локальное интерактивное тестирование в консоли:
Вы можете протестировать весь диалог записи прямо в терминале:
```bash
python3 whatsapp_bot.py --interactive
```
Бот пошагово проведет вас через выбор филиала, услуги, мастера, даты, свободного времени и подтвердит запись с выдачей квитанции.

### Б. Подключение к официальному WhatsApp Cloud API (Meta):
1. В кабинете Meta for Developers создайте WhatsApp Business App.
2. Укажите Webhook URL: `https://your-domain.kz/webhook/whatsapp`
3. Укажите Verify Token (по умолчанию `arqa_token_2026`).
4. Все входящие сообщения клиентов автоматически обрабатываются функцией `handle_message(sender_phone, text)`.

### В. Подключение через Twilio или QR-шлюзы (Green API / Baileys):
Бот принимает стандартные POST-запросы формата JSON:
```json
{
  "from": "+77001234567",
  "text": "1"
}
```
и возвращает готовый текст ответа для клиента.

---

## 3. Подключение вашего существующего Telegram-бота

Если у вас **уже есть готовый Telegram-бот**, вам не нужно переписывать его с нуля! Достаточно подключить к нему наш модуль `database.py`:

```python
# В вашем существующем файле bot.py:
from database import (
    get_branches, 
    get_services, 
    get_barbers, 
    get_available_slots, 
    create_booking, 
    get_client_bookings,
    cancel_booking
)

# При выборе даты клиентом получаем ТОЛЬКО свободные слоты:
slots = get_available_slots(barber_id="barber-101", booking_date="2026-11-25")
# [{'slot': '10:00', 'is_available': True}, {'slot': '11:00', 'is_available': False}, ...]

# При финальном подтверждении создаем атомарную запись:
res = create_booking(
    client_name="Азамат",
    client_phone="+77011234567",
    branch_id="branch-esil",
    service_id="srv-haircut",
    barber_id="barber-101",
    booking_date="2026-11-25",
    time_slot="14:00",
    source="telegram"
)

if res["success"]:
    # Запись подтверждена!
    booking_id = res["booking_id"]
    receipt = res["receipt"]
    # Отправляем клиенту чек...
else:
    # Слот перехвачен на сайте или в WhatsApp
    bot.send_message(chat_id, res["message"])
```

Либо запустите наш готовый автономный бот `telegram_bot.py`:
```bash
export TELEGRAM_BOT_TOKEN="ВАШ_ТОКЕН_ОТ_BOTFATHER"
python3 telegram_bot.py
```

---

## 4. Запуск веб-сервера и API

Файл: `server.py`

Запускает объединенный HTTP-сервер на чистом Python (без сторонних библиотек):
```bash
python3 server.py
```
- **Сайт:** `http://localhost:8080/`
- **API свободных слотов:** `http://localhost:8080/api/slots?barber_id=barber-101&date=2026-11-25`
- **API онлайн-записи (POST):** `http://localhost:8080/api/book`
- **Проверка записей клиента:** `http://localhost:8080/api/client-bookings?phone=+77001234567`
- **WhatsApp Webhook:** `http://localhost:8080/webhook/whatsapp`

---

## 5. Автозапуск через Systemd (Фоновая служба)

Создайте файл `/etc/systemd/system/arqa-server.service` (или в `~/.config/systemd/user/`):

```ini
[Unit]
Description=ARQA Barbershop Unified Web & Bot Server
After=network.target

[Service]
Type=simple
User=asik
WorkingDirectory=/home/asik/Рабочий стол/barbershop-site
ExecStart=/usr/bin/python3 /home/asik/Рабочий\ стол/barbershop-site/server.py
Restart=always
RestartSec=5
Environment=PORT=8080

[Install]
WantedBy=multi-user.target
```

Команды управления:
```bash
systemctl daemon-reload
systemctl enable --now arqa-server
systemctl status arqa-server
```
