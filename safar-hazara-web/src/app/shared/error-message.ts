// Backend ki ghalti saade alfaaz mein. FastAPI kabhi detail mein jumla
// bhejta hai, kabhi validation ki list — list ko waisa hi dikha dein to
// screen par "[object Object]" aata hai, is liye yahan saaf karte hain.
export function apiErrorMessage(error: unknown, fallback: string): string {
  const detail = (error as { error?: { detail?: unknown } } | null)?.error
    ?.detail;
  if (typeof detail === 'string' && detail.trim()) return detail;
  if (Array.isArray(detail)) {
    const messages = detail
      .map((item) =>
        item && typeof item === 'object' && 'msg' in item
          ? String((item as { msg: unknown }).msg)
          : '',
      )
      .filter(Boolean);
    if (messages.length) return messages.join(' ');
  }
  return fallback;
}

// Notification ka link sirf apni site ka rasta ho sakta hai; bahar ka
// ya protocol wala link kabhi na khule.
export function isInternalLink(link: string | null | undefined): link is string {
  return !!link && link.startsWith('/') && !link.startsWith('//');
}
