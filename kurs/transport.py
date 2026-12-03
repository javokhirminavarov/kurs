"""Bounded Telegram transport. Never log request URLs (they contain the token)."""
from dataclasses import dataclass
from typing import Protocol

import httpx


@dataclass(frozen=True)
class SendResult:
    outcome: str
    reason: str = ''
    message_id: int | None = None
    retry_after: int | None = None


class Transport(Protocol):
    def send(self, chat_id: int, text: str, *, parse_mode=None, reply_markup=None) -> SendResult: ...


class FakeTransport:
    """Explicit dependency injection only; never selected by environment config."""
    def __init__(self, results=None):
        self.results = list(results or [])
        self.calls = []
        self.options = []

    def send(self, chat_id, text, *, parse_mode=None, reply_markup=None):
        self.calls.append((chat_id, text))
        self.options.append(dict(parse_mode=parse_mode, reply_markup=reply_markup))
        return self.results.pop(0) if self.results else SendResult('delivered', message_id=len(self.calls))


class TelegramTransport:
    def __init__(self, token):
        if not token:
            raise ValueError('Telegram transport requires a bot token')
        self._token = token

    def send(self, chat_id, text, *, parse_mode=None, reply_markup=None):
        try:
            # New templates escape dynamic HTML. Legacy plain-text calls stay plain.
            options = {}
            if parse_mode is not None:
                options['parse_mode'] = parse_mode
            if reply_markup is not None:
                options['reply_markup'] = reply_markup
            with httpx.Client(timeout=httpx.Timeout(10, connect=3), follow_redirects=False, trust_env=False) as client:
                response = client.post(f'https://api.telegram.org/bot{self._token}/sendMessage',
                    json={'chat_id': chat_id, 'text': text, 'link_preview_options': {'is_disabled': True}, **options})
            data = response.json()
            if data.get('ok') is True and type(data.get('result', {}).get('message_id')) is int:
                return SendResult('delivered', message_id=data['result']['message_id'])
            code = data.get('error_code', response.status_code)
            if code == 429:
                retry = data.get('parameters', {}).get('retry_after', 60)
                return SendResult('retry', 'rate_limited', retry_after=retry if type(retry) is int and retry > 0 else 60)
            if code == 403:
                return SendResult('failed', 'blocked')
            if code == 400:
                return SendResult('failed', 'bad_request')
            if code == 401:
                return SendResult('failed', 'bot_credentials_rejected')
            # A documented negative Bot API acknowledgment is safe to retry.
            if data.get('ok') is False and type(code) is int and code >= 500:
                return SendResult('retry', 'telegram_unavailable')
            return SendResult('uncertain', 'unrecognized_response')
        except (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout):
            return SendResult('retry', 'connection_not_established')
        except (httpx.HTTPError, ValueError, TypeError, AttributeError):
            # Read/write timeout, disconnect or malformed acknowledgment may follow acceptance.
            return SendResult('uncertain', 'acknowledgment_unknown')
