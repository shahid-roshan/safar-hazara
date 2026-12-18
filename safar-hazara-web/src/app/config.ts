// Backend ka address sirf yahan banta hai. Apni machine par chala rahe
// hon (localhost) to local backend, warna live backend — taake local
// test mein live data na badle aur live site hamesha live API se bole.
export function apiUrlForHostname(hostname: string): string {
  return hostname === 'localhost' || hostname === '127.0.0.1'
    ? 'http://localhost:8000'
    : 'https://safar-hazara.vercel.app';
}

export const API_URL = apiUrlForHostname(
  typeof window === 'undefined' ? '' : window.location.hostname,
);
