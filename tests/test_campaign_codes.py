"""Pure tests: no service or database required."""
from unittest.mock import Mock

import pytest

from kurs.analytics import campaign_code, observe_campaign
from kurs.api import create_app
from test_accounts import CONFIG


@pytest.mark.parametrize('value', [None, '', 123, 'notifications', 'Notifications',
                                  'support', 'SUPPORT', 'support_fake', 'Support_123',
                                  'x' * 65, 'with space', 'a.b', 'a/b', 'x\n',
                                  '<script>', 'тест', 'a%20b', 'a?b', 'a&b'])
def test_invalid_and_functional_parameters_are_not_campaigns(value):
    conn = Mock()
    assert campaign_code(value) is None
    assert observe_campaign(conn, value) is None
    conn.execute.assert_not_called()


@pytest.mark.parametrize('value', ['x', 'X', 'c_exact', 'ads_any-new_01', 'x' * 64])
def test_unseen_codes_are_recorded_exactly_without_registration(value):
    conn = Mock()
    assert observe_campaign(conn, value) == value
    assert conn.execute.call_args.args[1] == (value, value)
    assert 'ON CONFLICT DO NOTHING' in conn.execute.call_args.args[0]


def test_campaign_api_is_read_only():
    routes = [r for r in create_app('unused', CONFIG).routes if r.path.startswith('/admin/campaigns')]
    assert [(r.path, r.methods) for r in routes] == [('/admin/campaigns', {'GET'})]
