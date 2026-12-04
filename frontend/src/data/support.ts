export type ReplyNotification = { status: string; reason?: string | null; mode?: string; attempts?: number };

/** Untrusted input selects a screen only; accountRequest still requires the session. */
export function supportLaunch(initData: string, search: string): boolean {
  const value = new URLSearchParams(initData).get('start_param')
    ?? new URLSearchParams(search).get('tgWebAppStartParam');
  return value === 'support';
}

export function replyNotificationText(notice?: ReplyNotification): string {
  if (!notice || notice.status === 'not_queued') return 'Bot xabari navbatga qo‘yilmagan.';
  if (notice.status === 'delivered') return 'Bot xabari yuborildi. Bu javob o‘qilganini bildirmaydi.';
  if (notice.status === 'uncertain') return 'Bot xabari yetkazilgani noma’lum. Takror yuborilmaydi.';
  if (['failed', 'cancelled', 'skipped'].includes(notice.status)) {
    if (['blocked', 'bot_blocked_or_unreachable', 'bad_request'].includes(notice.reason || '')) return 'Bot xabari yuborilmadi: bot bloklangan yoki foydalanuvchiga yozib bo‘lmaydi.';
    if (notice.reason === 'event_expired') return 'Bot xabarini yuborish muddati tugadi. Javob ilovada saqlangan.';
    return 'Bot xabari yuborilmadi. Javob ilovada saqlangan.';
  }
  if (notice.mode === 'disabled') return 'Bot xabari navbatda. Yuborish hozir o‘chirilgan.';
  if (notice.mode === 'dry_run') return 'Bot xabari navbatda. Sinov rejimida yuborilmaydi.';
  if (notice.reason === 'bot_messaging_unavailable') return 'Bot xabari navbatda: foydalanuvchi Start yoki yozish ruxsatini berishi kerak.';
  if (notice.status === 'retry') return 'Bot xabari qayta yuborish uchun navbatda.';
  if (notice.status === 'sending') return 'Bot xabari yuborilmoqda.';
  return 'Bot xabari navbatda.';
}
