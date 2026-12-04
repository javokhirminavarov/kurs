"""Presentation only: escaped Telegram HTML and the established Mini App entry."""
from html import escape

MINI_APP_ENTRY = 'https://t.me/KursXabar_bot?startapp'
WELCOME_TEXT = (
    'KursXabarga xush kelibsiz!\n\n'
    'Banklarning valyuta sotib olish va sotish kurslarini solishtiring.\n'
    'Har kuni kurslar xulosasini oling yoki kurs siz belgilagan qiymatga yetganda xabar oling.\n\n'
    'Ilovani ochish uchun quyidagi tugmani bosing'
)
CURRENCY_UNITS = {'USD': 'dollar', 'EUR': 'yevro', 'RUB': 'rubl', 'GBP': 'funt',
                  'CHF': 'frank', 'JPY': 'iyena', 'KZT': 'tenge', 'CNY': 'yuan'}


def support_reply_payload():
    # Navigation only. No user ID, reply content, or access credential in the link.
    return {'text': 'Xabaringizga admin javob berdi.\n\n'
                    'Javobni o‘qish uchun quyidagi tugmani bosing.',
            'reply_markup': {'inline_keyboard': [[{
                'text': 'Javobni ko‘rish', 'url': MINI_APP_ENTRY + '=support',
            }]]}}


def safe(value):
    return escape(' '.join(str(value).split()), quote=False)


def welcome_response(chat_id, code=None):
    from .analytics import campaign_code
    code = campaign_code(code)
    return {'method': 'sendMessage', 'chat_id': chat_id, 'text': WELCOME_TEXT,
            'reply_markup': {'inline_keyboard': [[{
                'text': 'Kurslarni ko‘rish',
                'url': MINI_APP_ENTRY + (f'={code}' if code else ''),
            }]]}}


def telegram_options(kind):
    return {'parse_mode': 'HTML', 'reply_markup': {'inline_keyboard': [[{
        'text': 'Kurslarni ko‘rish' if kind == 'digest' else 'Kursni ko‘rish',
        'url': MINI_APP_ENTRY,
    }]]}}
