from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from kurs.evaluation import digest_payload, threshold_payload
from kurs.message_format import MINI_APP_ENTRY
from kurs.transport import TelegramTransport

NOW = datetime(2026, 12, 3, 5, tzinfo=timezone.utc)
QUOTE = dict(bank_id='a', rate='12100.00', checked_at='2026-12-03T04:04:00Z', expires_at='2026-12-04T04:00:00Z')
SNAP = dict(id='snapshot', names={'a': 'Bank <A> & B'}, policy_version='policy')
CONFIG = SimpleNamespace(mini_app_url='https://frontend.up.railway.app')


def summary(monkeypatch, quotes=None, now=NOW, currencies=None):
    items = [QUOTE] if quotes is None else quotes
    def compare(_snap, currency, direction, _now, _mode):
        return {'offers': [q for q in items if q.get('direction', direction) == direction], 'coverage': {'excluded': ['failed-source']}}
    monkeypatch.setattr('kurs.evaluation.comparison', compare)
    return digest_payload({'digest_currencies': currencies or ['USD'], 'timezone': 'Asia/Tashkent'}, SNAP, now, CONFIG, 'public')[0]


def test_daily_hierarchy_escapes_names_and_has_one_button(monkeypatch):
    body = summary(monkeypatch)
    assert body['text'] == ('<b>Kunlik valyuta kurslari</b>\n03.12.2026\n\n'
        '<b>USD · 1 dollar</b>\nSotaman: <b>12100</b> so‘m — Bank &lt;A&gt; &amp; B\n'
        'Sotib olaman: <b>12100</b> so‘m — Bank &lt;A&gt; &amp; B\n\n'
        'Tekshirildi: 03.12.2026, 09:04 (Toshkent)')
    assert body['parse_mode'] == 'HTML'
    assert body['reply_markup'] == {'inline_keyboard': [[{'text': 'Kurslarni ko‘rish', 'url': MINI_APP_ENTRY}]]}
    assert 'CBU' not in body['text'] and 'http' not in body['text'] and 'qisman' not in body['text']


def test_mixed_checks_are_a_range_and_old_quotes_are_labelled(monkeypatch):
    body = summary(monkeypatch, [QUOTE | {'direction': 'Sotaman', 'checked_at': '2026-12-02T04:01:00Z'}, QUOTE | {'direction': 'Sotib olaman'}])
    assert '02.12.2026, 09:01–03.12.2026, 09:04' in body['text']
    assert 'Oldingi kun ma’lumotlari' in body['text']
    body = summary(monkeypatch, [QUOTE | {'direction': 'Sotaman'}, QUOTE | {'direction': 'Sotib olaman', 'checked_at': '2026-12-03T04:04:30Z'}])
    assert '09:04:00–09:04:30' in body['text']


def test_missing_sides_and_selected_currencies(monkeypatch):
    body = summary(monkeypatch, [QUOTE | {'direction': 'Sotaman'}], currencies=['EUR', 'JPY'])
    assert 'USD' not in body['text'] and '<b>EUR · 1 yevro</b>' in body['text'] and '\n\n<b>JPY · 1 iyena</b>' in body['text']
    assert body['text'].count('Sotib olaman: yangi kurs mavjud emas.') == 2
    body = summary(monkeypatch, [])
    assert body['text'].endswith('Yangi kurslar mavjud emas.') and 'Tekshirildi:' not in body['text']


@pytest.mark.parametrize('direction,operator,word', [('Sotaman', 'gte', 'yuqori'), ('Sotib olaman', 'lte', 'past')])
def test_alert_inclusive_target_and_actual_observation(direction, operator, word):
    rule = dict(currency='USD', direction=direction, operator=operator, target='12100', evaluation_version=2)
    body = threshold_payload(rule, QUOTE, SNAP, CONFIG, 'public')
    assert body['text'] == (f'<b>Siz belgilagan shart bajarildi</b>\n\n<b>USD · {direction}</b>\n'
        f'Bank &lt;A&gt; &amp; B: <b>12100</b> so‘m\nShart: 12100 so‘m yoki undan {word}\n\n'
        'Tekshirildi: 03.12.2026, 09:04 (Toshkent)')
    assert body['reply_markup'] == {'inline_keyboard': [[{'text': 'Kursni ko‘rish', 'url': MINI_APP_ENTRY}]]}


def test_transport_forwards_format_and_keyboard_without_network(monkeypatch):
    import httpx
    import json
    calls = []
    def handler(request):
        calls.append(json.loads(request.content))
        return httpx.Response(200, json={'ok': True, 'result': {'message_id': 1}})
    client = httpx.Client(transport=httpx.MockTransport(handler))
    monkeypatch.setattr('kurs.transport.httpx.Client', lambda **kw: client)
    body = summary(monkeypatch)
    result = TelegramTransport('fake').send(1, body['text'], parse_mode=body['parse_mode'], reply_markup=body['reply_markup'])
    assert result.outcome == 'delivered'
    assert calls[0]['parse_mode'] == 'HTML' and calls[0]['reply_markup'] == body['reply_markup']
