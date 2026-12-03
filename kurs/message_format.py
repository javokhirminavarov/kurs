"""Presentation only: escaped Telegram HTML and the established Mini App entry."""
from html import escape

MINI_APP_ENTRY = 'https://t.me/KursXabar_bot?startapp'
CURRENCY_UNITS = {'USD': 'dollar', 'EUR': 'yevro', 'RUB': 'rubl', 'GBP': 'funt',
                  'CHF': 'frank', 'JPY': 'iyena', 'KZT': 'tenge', 'CNY': 'yuan'}


def safe(value):
    return escape(' '.join(str(value).split()), quote=False)


def telegram_options(kind):
    return {'parse_mode': 'HTML', 'reply_markup': {'inline_keyboard': [[{
        'text': 'Kurslarni ko‘rish' if kind == 'digest' else 'Kursni ko‘rish',
        'url': MINI_APP_ENTRY,
    }]]}}
