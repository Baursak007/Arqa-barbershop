# Подключение ботов ARQA

Вебхуки обслуживает `server.py`. Публичный адрес должен работать по HTTPS. Устанавливайте секреты в окружении хостинга. Боты и сайт используют путь из `ARQA_DB_PATH`.

## Telegram

1. Задайте `TELEGRAM_BOT_TOKEN` и отдельно сгенерированный `TELEGRAM_WEBHOOK_SECRET`.
2. Зарегистрируйте `https://<домен>/webhook/telegram` методом Telegram Bot API `setWebhook` с тем же значением `secret_token`.
3. Проверьте `/start` в личном чате. «Мои активные записи» принимает код из подтверждения.

## WhatsApp Cloud API

1. Задайте `WHATSAPP_VERIFY_TOKEN`, `WHATSAPP_APP_SECRET`, `WHATSAPP_ACCESS_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID` и версию API в `WHATSAPP_GRAPH_VERSION` (формат `vXX.X`).
2. Укажите `https://<домен>/webhook/whatsapp` и тот же verify token в настройках Meta. Подпишитесь на событие `messages`.
3. Отправьте «меню». Сервер проверяет подпись входящих сообщений и отправляет текстовый ответ через Graph API.

## Адаптер WhatsApp

Приложение, которое уже проверило входящее сообщение у провайдера, может передать его JSON-запросом на `POST /webhook/whatsapp`. Передайте `{"from":"77000000000","text":"меню"}` и заголовок `X-ARQA-Adapter-Token` со значением `WHATSAPP_ADAPTER_TOKEN`. Ответ содержит поле `reply` для отправки автору сообщения.

```sh
ARQA_DB_PATH=./bot-preview.sqlite3 python3 whatsapp_bot.py --interactive
```

Команда запускает локальный симулятор, который пишет в указанную тестовую базу.
