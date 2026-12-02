const days: Record<string, string> = { MONDAY: 'Du', TUESDAY: 'Se', WEDNESDAY: 'Chor', THURSDAY: 'Pay', FRIDAY: 'Ju', SATURDAY: 'Sha', SUNDAY: 'Ya' };
/** Format published schedules only. No open-now or holiday inference. */
export function publishedHours(raw: unknown): string | null {
  if (typeof raw === 'string') return raw;
  if (Array.isArray(raw) && raw.every(v => typeof v === 'string')) return raw.join(' · ');
  if (!raw || typeof raw !== 'object') return null;
  const schedule = raw as Record<string, unknown>;
  if (Array.isArray(schedule.days)) return schedule.days.map(day => {
    const label = days[day.day] || day.day;
    return `${label}: ${day.workHours?.from && day.workHours?.to ? `${day.workHours.from}–${day.workHours.to}` : day.reasonNotWorking?.uz || 'noma’lum'}`;
  }).join(' · ');
  if (['work_day_first', 'work_day_last', 'work_day_start', 'work_day_end'].every(k => typeof schedule[k] === 'string')) {
    return `${schedule.work_day_first}–${schedule.work_day_last} · ${schedule.work_day_start}–${schedule.work_day_end}`;
  }
  return null;
}
