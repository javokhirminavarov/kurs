export type Delivery = { status: 'not_activated' | 'setup_required' | 'available' | 'bot_unreachable'; messaging_permission: 'unverified' | 'available' | 'blocked' | 'unreachable'; mode?: 'disabled' | 'dry_run' | 'live'; bot_entry_url?: string | null };
export type Session = { user: { id: string; first_name: string }; csrf_token: string; expires_at: string; launch_digest: string; delivery: Delivery };
export function deliveryText(delivery: Delivery): string {
  if (delivery.status === 'bot_unreachable') return 'Bot bloklangan yoki xabar qabul qila olmaydi. Telegramda botni qayta oching.';
  if (delivery.status === 'setup_required') return 'Bot orqali xabar olishni sozlash kerak. Botni ochib Start tugmasini bosing. Bu obunalarni yoqmaydi.';
  if (delivery.status === 'available' && delivery.mode === 'live') return 'Xabar yetkazish mavjud. Faqat saqlangan, yoqilgan tanlovlar bo‘yicha.';
  if (delivery.mode === 'live') return 'Sozlamalar saqlangan. Yetkazish xizmati vaqtincha tayyor emas; holatni qayta tekshiring.';
  return delivery.mode === 'dry_run' ? 'Sozlamalar saqlangan. Sinov rejimi: Telegramga xabar yuborilmaydi.' : 'Sozlamalar saqlangan; xabar yetkazish hali ishga tushirilmagan.';
}
export function botEntry(value: string | null | undefined): string | null {
  if (!value) return null;
  try { const u = new URL(value); return u.protocol === 'https:' && u.hostname === 't.me' && !u.port && !u.username && !u.password && /^\/[A-Za-z0-9_]{5,32}$/.test(u.pathname) && u.searchParams.get('start') === 'notifications' ? u.href : null; } catch { return null; }
}
export type Preferences = { daily_enabled: boolean; conditional_enabled: boolean; digest_currencies: string[]; delivery_time: string; timezone: string };
export type RuleInput = { currency: string; direction: 'Sotaman' | 'Sotib olaman'; bank_id: string | null; operator: 'gte' | 'lte'; target: string; recurring: boolean; paused: boolean };
export type SavedRule = RuleInput & { id: string; created_at: string; updated_at: string; completed_at?: string | null; evaluation_version?: number };
export type Options = { currencies: string[]; banks: { id: string; name: string; currencies: string[] }[] };
export class AccountError extends Error { constructor(public status: number, message: string) { super(message); } }
export async function accountRequest<T>(path: string, session?: Session | null, method = 'GET', body?: unknown, key?: string): Promise<T> {
  const response = await fetch(`/api${path}`, { method, credentials: 'same-origin', cache: 'no-store',
    headers: { 'Content-Type': 'application/json', 'X-Kurs-Request': '1',
      ...(session ? { 'X-CSRF-Token': session.csrf_token, 'X-Kurs-User': session.user.id } : {}),
      ...(key ? { 'Idempotency-Key': key } : {}) }, body: body === undefined ? undefined : JSON.stringify(body) });
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    throw new AccountError(response.status, data.detail || 'Request failed');
  }
  return response.status === 204 ? undefined as T : response.json();
}
export function ruleInput(rule: RuleInput): RuleInput {
  const { currency, direction, bank_id, operator, target, recurring, paused } = rule;
  return { currency, direction, bank_id, operator, target, recurring, paused };
}
export function validTarget(value: string) { return /^[0-9]{1,20}(\.[0-9]{1,18})?$/.test(value) && /[1-9]/.test(value); }
export function telegramEntry(value: string | undefined): string | null {
  if (!value) return null;
  try { const url = new URL(value); return url.protocol === 'https:' && url.hostname === 't.me' && !url.username && !url.password && !url.port && /^\/[A-Za-z0-9_]{5,32}(\/[A-Za-z0-9_]+)?$/.test(url.pathname) && (url.pathname.split('/').length === 3 || url.searchParams.has('startapp')) ? url.href : null; } catch { return null; }
}
