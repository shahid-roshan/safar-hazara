// Browser storage kabhi band bhi ho sakta hai (private mode, quota).
// Har jagah try/catch likhne ke bajaye ye teen madadgaar hain —
// storage na mile to app rukta nahi, sirf yaad nahi rehta.
export function storageGet(key: string): string | null {
  try {
    return localStorage.getItem(key);
  } catch {
    return null;
  }
}

export function storageSet(key: string, value: string): void {
  try {
    localStorage.setItem(key, value);
  } catch {
    // Storage band hai — kaam phir bhi chalta rahe.
  }
}

export function storageRemove(key: string): void {
  try {
    localStorage.removeItem(key);
  } catch {
    // Storage band hai — hatane ko kuch hai hi nahi.
  }
}

// Guest ke save kiye dil device par in keys mein rehte hain; login par
// account mein mil jate hain (AuthApi merge karta hai).
export const GUEST_FAVOURITE_DESTINATIONS_KEY = 'safar-favourites';
export const GUEST_FAVOURITE_HOTELS_KEY = 'safar-favourite-hotels';
