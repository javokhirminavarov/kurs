import { accountRequest, type Session } from './account';

export type Interaction = 'interaction' | 'bank_open' | 'map_open' | 'directions';
/** Only explicit UI handlers call this. Retries reuse the same key. */
export function track(session: Session | null, kind: Interaction) {
  if (!session || session.is_admin) return;
  const key = crypto.randomUUID();
  void accountRequest('/analytics/events', session, 'POST', { kind }, key)
    .catch(() => accountRequest('/analytics/events', session, 'POST', { kind }, key)).catch(() => {});
}
