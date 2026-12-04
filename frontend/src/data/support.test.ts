import { describe, expect, it } from 'vitest';
import { supportLaunch, replyNotificationText } from './support';

describe('support navigation and delivery presentation', () => {
  it('accepts only the functional route and never uses a conversation ID', () => {
    expect(supportLaunch('start_param=support&user=untrusted', '')).toBe(true);
    expect(supportLaunch('', '?tgWebAppStartParam=support')).toBe(true);
    for (const value of ['support_other', 'campaign', '', 'https://evil.test', '../support']) {
      expect(supportLaunch('', `?tgWebAppStartParam=${encodeURIComponent(value)}`)).toBe(false);
    }
    expect(supportLaunch('start_param=campaign', '?tgWebAppStartParam=support')).toBe(false);
  });
  it('distinguishes sent, uncertain, blocked, pending permission and disabled', () => {
    expect(replyNotificationText({ status: 'delivered' })).toContain('o‘qilganini bildirmaydi');
    expect(replyNotificationText({ status: 'uncertain' })).toContain('Takror yuborilmaydi');
    expect(replyNotificationText({ status: 'failed', reason: 'blocked' })).toContain('bloklangan');
    expect(replyNotificationText({ status: 'retry', reason: 'bot_messaging_unavailable', mode: 'live' })).toContain('Start');
    expect(replyNotificationText({ status: 'pending', mode: 'disabled' })).toContain('o‘chirilgan');
    expect(replyNotificationText({ status: 'cancelled', reason: 'event_expired' })).toContain('ilovada saqlangan');
  });
});
