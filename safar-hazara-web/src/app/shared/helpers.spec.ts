import { apiErrorMessage, isInternalLink } from './error-message';
import { escapeHtml } from './escape-html';
import { isoDate } from './date';

describe('apiErrorMessage', () => {
  it('returns the backend detail sentence', () => {
    expect(
      apiErrorMessage({ error: { detail: 'Hotel not found.' } }, 'fallback'),
    ).toBe('Hotel not found.');
  });

  it('joins FastAPI validation messages instead of [object Object]', () => {
    const error = {
      error: { detail: [{ msg: 'Field required' }, { msg: 'Too short' }] },
    };
    expect(apiErrorMessage(error, 'fallback')).toBe('Field required Too short');
  });

  it('falls back for unknown error shapes', () => {
    expect(apiErrorMessage(null, 'fallback')).toBe('fallback');
    expect(apiErrorMessage({ error: {} }, 'fallback')).toBe('fallback');
    expect(apiErrorMessage(new Error('x'), 'fallback')).toBe('fallback');
  });
});

describe('isInternalLink', () => {
  it('accepts only same-site paths', () => {
    expect(isInternalLink('/hotels/3')).toBe(true);
    expect(isInternalLink('//evil.example')).toBe(false);
    expect(isInternalLink('https://evil.example')).toBe(false);
    expect(isInternalLink(null)).toBe(false);
  });
});

describe('escapeHtml', () => {
  it('escapes markup in API text', () => {
    expect(escapeHtml('<b>"Naran" & \'Kaghan\'</b>')).toBe(
      '&lt;b&gt;&quot;Naran&quot; &amp; &#39;Kaghan&#39;&lt;/b&gt;',
    );
  });
});

describe('isoDate', () => {
  it('formats the local date with an offset', () => {
    const from = new Date(2026, 0, 31, 23, 30);
    expect(isoDate(0, from)).toBe('2026-01-31');
    expect(isoDate(1, from)).toBe('2026-02-01');
    expect(isoDate(-1, from)).toBe('2026-01-30');
  });
});
