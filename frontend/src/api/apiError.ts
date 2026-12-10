/**
 * Turn any API error into a plain, renderable string.
 *
 * FastAPI validation errors (422) return `detail` as an ARRAY of
 * {type, loc, msg, input} objects. Rendering that directly crashes
 * React ("Objects are not valid as a React child"), so every caller
 * must pass errors through this helper before putting them in state/UI.
 *
 * Array example -> "season: Field required"
 */

export function formatApiDetail(detail: unknown): string | null {
  if (typeof detail === 'string' && detail.trim()) {
    return detail;
  }
  if (Array.isArray(detail) && detail.length > 0) {
    const parts = detail
      .map((item) => {
        if (typeof item === 'string') return item;
        if (item && typeof item === 'object') {
          const msg = (item as { msg?: unknown }).msg;
          const loc = (item as { loc?: unknown }).loc;
          const field = Array.isArray(loc)
            ? loc.filter((p) => p !== 'body').join('.')
            : '';
          if (field && typeof msg === 'string' && msg) return `${field}: ${msg}`;
          if (typeof msg === 'string' && msg) return msg;
        }
        return '';
      })
      .filter(Boolean);
    return parts.length > 0 ? parts.join('; ') : null;
  }
  return null;
}

export function getApiErrorMessage(error: unknown, fallback: string): string {
  const shaped = error as
    | { response?: { data?: { detail?: unknown } }; detail?: unknown; message?: unknown }
    | null
    | undefined;
  const fromDetail =
    formatApiDetail(shaped?.response?.data?.detail) ?? formatApiDetail(shaped?.detail);
  if (fromDetail) return fromDetail;

  if (error instanceof Error && error.message && !error.message.includes('[object Object]')) {
    return error.message;
  }
  if (
    typeof shaped?.message === 'string' &&
    shaped.message &&
    !shaped.message.includes('[object Object]')
  ) {
    return shaped.message;
  }
  return fallback;
}
