import { Injectable, computed, inject, signal } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable, catchError, map, of, shareReplay, tap } from 'rxjs';
import { API_URL } from '../config';
import {
  GUEST_FAVOURITE_DESTINATIONS_KEY,
  GUEST_FAVOURITE_HOTELS_KEY,
  storageGet,
  storageRemove,
  storageSet,
} from '../shared/storage';

// Platform ke roles — backend ke Role enum se bilkul milte hue.
export type Role =
  | 'super_admin'
  | 'regional_admin'
  | 'moderator'
  | 'hotel_owner'
  | 'transport_operator'
  | 'tour_guide'
  | 'verified_reporter'
  | 'local_contributor'
  | 'tourist';

export const ROLE_LABELS: Record<Role, string> = {
  super_admin: 'Super Admin',
  regional_admin: 'Regional Admin',
  moderator: 'Moderator',
  hotel_owner: 'Hotel Owner',
  transport_operator: 'Transport Operator',
  tour_guide: 'Tour Guide',
  verified_reporter: 'Verified Reporter',
  local_contributor: 'Local Contributor',
  tourist: 'Tourist',
};

// Dashboard kholne wale roles (backend bhi yehi check karta hai).
export const ADMIN_ROLES: Role[] = ['super_admin', 'regional_admin', 'moderator'];
// Destinations/hotels manage karne wale roles.
export const MANAGER_ROLES: Role[] = ['super_admin', 'regional_admin'];

export interface UserProfile {
  id: number;
  name: string;
  email: string;
  phone: string | null;
  role: Role;
  is_active: boolean;
  created_at: string;
}

interface AuthResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  user: UserProfile;
}

const ACCESS_KEY = 'safar_access_token';
const REFRESH_KEY = 'safar_refresh_token';
const USER_KEY = 'safar_user';
// Module 1 se pehle ka token yahan hota tha; purana login na toote is liye
// pehli dafa ye access token ban kar nayi jagah aa jata hai.
const LEGACY_TOKEN_KEY = 'safar_admin_token';

// Login/register ka poora kaam: tokens mehfooz rakhna, profile, refresh,
// logout. Access token 1 ghante ka hai; khatam ho to interceptor refresh
// token se naya le aata hai (auth-interceptor.ts dekhein).
@Injectable({ providedIn: 'root' })
export class AuthApi {
  private http = inject(HttpClient);

  currentUser = signal<UserProfile | null>(this.readStoredUser());
  loggedIn = computed(() => this.currentUser() !== null || !!this.token());

  // Ek waqt mein ek hi refresh chale — bohat si requests ek saath 401
  // dein to bhi refresh token sirf ek dafa istemal hota hai.
  private refreshInFlight: Observable<string | null> | null = null;

  constructor() {
    const legacy = storageGet(LEGACY_TOKEN_KEY);
    if (legacy && !storageGet(ACCESS_KEY)) {
      storageSet(ACCESS_KEY, legacy);
    }
    storageRemove(LEGACY_TOKEN_KEY);
    // Page dobara khule to profile server se taaza kar lo (role badla ho
    // sakta hai). Token hi na ho to kuch nahi hota.
    if (this.token()) {
      this.me().subscribe({ error: () => undefined });
    }
  }

  register(name: string, email: string, password: string, phone?: string): Observable<UserProfile> {
    return this.http
      .post<AuthResponse>(`${API_URL}/auth/register`, {
        name,
        email,
        password,
        phone: phone || null,
      })
      .pipe(
        tap((res) => this.storeSession(res)),
        map((res) => res.user),
      );
  }

  login(email: string, password: string): Observable<UserProfile> {
    return this.http
      .post<AuthResponse>(`${API_URL}/auth/login`, { email, password })
      .pipe(
        tap((res) => this.storeSession(res)),
        map((res) => res.user),
      );
  }

  me(): Observable<UserProfile> {
    return this.http.get<UserProfile>(`${API_URL}/auth/me`).pipe(
      tap((user) => {
        this.currentUser.set(user);
        storageSet(USER_KEY, JSON.stringify(user));
      }),
    );
  }

  // Naya access token lata hai. Kaam ho jaye to token, warna null —
  // interceptor usi hisaab se request dobara bhejta hai ya login par le jata hai.
  refreshAccessToken(): Observable<string | null> {
    const refreshToken = storageGet(REFRESH_KEY);
    if (!refreshToken) {
      return of(null);
    }
    if (!this.refreshInFlight) {
      const request = this.http
        .post<AuthResponse>(`${API_URL}/auth/refresh`, { refresh_token: refreshToken })
        .pipe(
          tap((res) => this.storeSession(res)),
          map((res) => res.access_token),
          catchError(() => {
            this.clearSession();
            return of(null);
          }),
          shareReplay(1),
        );
      this.refreshInFlight = request;
      // Agli dafa ke liye raasta saaf — shareReplay sirf is koshish ke liye hai.
      request.subscribe({ complete: () => (this.refreshInFlight = null) });
    }
    return this.refreshInFlight;
  }

  logout() {
    const refreshToken = storageGet(REFRESH_KEY);
    this.clearSession();
    if (refreshToken) {
      // Server par bhi token khatam karo; jawab ka intezaar zaroori nahi.
      this.http
        .post(`${API_URL}/auth/logout`, { refresh_token: refreshToken })
        .subscribe({ error: () => undefined });
    }
  }

  token(): string | null {
    return storageGet(ACCESS_KEY);
  }

  hasRole(roles: Role[]): boolean {
    const user = this.currentUser();
    return !!user && roles.includes(user.role);
  }

  isAdminRole(): boolean {
    return this.hasRole(ADMIN_ROLES);
  }

  // Login ke baad kahan jana hai: admin roles dashboard, hotel owner
  // aur transport operator apne panel par, baaki account page.
  homeRouteFor(user: UserProfile): string {
    if (ADMIN_ROLES.includes(user.role)) return '/admin';
    if (user.role === 'hotel_owner') return '/owner';
    if (user.role === 'transport_operator') return '/operator';
    return '/account';
  }

  private storeSession(res: AuthResponse) {
    storageSet(ACCESS_KEY, res.access_token);
    storageSet(REFRESH_KEY, res.refresh_token);
    storageSet(USER_KEY, JSON.stringify(res.user));
    this.currentUser.set(res.user);
    this.mergeGuestFavourites();
  }

  // Guest ne device par jo jagahen dil se save ki theen, login par woh
  // account mein mil jati hain — kuch khoya nahi jata. Refresh par ye
  // dobara chal bhi jaye to backend duplicate nahi banata.
  private mergeGuestFavourites() {
    const readIds = (key: string): number[] => {
      try {
        const raw = storageGet(key);
        const parsed: unknown = raw ? JSON.parse(raw) : [];
        return Array.isArray(parsed)
          ? parsed.filter((id): id is number => typeof id === 'number')
          : [];
      } catch {
        return [];
      }
    };
    const destinationIds = readIds(GUEST_FAVOURITE_DESTINATIONS_KEY);
    const hotelIds = readIds(GUEST_FAVOURITE_HOTELS_KEY);
    if (!destinationIds.length && !hotelIds.length) return;
    this.http
      .post<{ destination_id: number | null; hotel_id: number | null }[]>(
        `${API_URL}/auth/me/favourites/merge`,
        { destination_ids: destinationIds, hotel_ids: hotelIds },
      )
      .subscribe({
        next: (rows) => {
          storageSet(
            GUEST_FAVOURITE_DESTINATIONS_KEY,
            JSON.stringify(
              rows
                .filter((row) => row.destination_id)
                .map((row) => row.destination_id as number),
            ),
          );
          storageSet(
            GUEST_FAVOURITE_HOTELS_KEY,
            JSON.stringify(
              rows
                .filter((row) => row.hotel_id)
                .map((row) => row.hotel_id as number),
            ),
          );
        },
        error: () => undefined,
      });
  }

  private clearSession() {
    storageRemove(ACCESS_KEY);
    storageRemove(REFRESH_KEY);
    storageRemove(USER_KEY);
    this.currentUser.set(null);
  }

  private readStoredUser(): UserProfile | null {
    try {
      const raw = storageGet(USER_KEY);
      if (!raw) return null;
      const parsed = JSON.parse(raw) as Partial<UserProfile>;
      return typeof parsed.id === 'number' &&
        typeof parsed.email === 'string' &&
        typeof parsed.role === 'string'
        ? (parsed as UserProfile)
        : null;
    } catch {
      return null;
    }
  }
}
