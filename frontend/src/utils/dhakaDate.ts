/**
 * Today's date in Asia/Dhaka as ISO YYYY-MM-DD.
 *
 * Never derive "today" from `new Date().toISOString()` — that is the
 * UTC date, which is a day behind Dhaka in the evening (UTC+6) and
 * caused days_since_sowing to show -1 for plans sown "today".
 */
export function getDhakaTodayISO(now: Date = new Date()): string {
  return new Intl.DateTimeFormat('en-CA', {
    timeZone: 'Asia/Dhaka',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).format(now);
}

/** Parse an ISO YYYY-MM-DD string as a plain calendar date (no TZ shift). */
export function parseISODateLocal(iso: string): Date {
  const [y, m, d] = iso.split('-').map(Number);
  return new Date(y, (m || 1) - 1, d || 1);
}

/** Add days to an ISO date string, returning ISO YYYY-MM-DD. */
export function addDaysISO(iso: string, days: number): string {
  const dt = parseISODateLocal(iso);
  dt.setDate(dt.getDate() + days);
  const y = dt.getFullYear();
  const m = String(dt.getMonth() + 1).padStart(2, '0');
  const d = String(dt.getDate()).padStart(2, '0');
  return `${y}-${m}-${d}`;
}
