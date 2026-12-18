// Jahan HTML string haath se banti hai (Leaflet popup), API se aaya
// text escape kiye baghair nahi jaana chahiye — warna naam mein likha
// tag page par chal sakta hai.
export function escapeHtml(value: string): string {
  return value
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#39;');
}
