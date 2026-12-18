import { Injectable, inject, signal } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable, tap } from 'rxjs';
import { API_URL } from '../config';
import { AuthApi } from '../auth/auth-api';
import {
  GUEST_FAVOURITE_DESTINATIONS_KEY,
  GUEST_FAVOURITE_HOTELS_KEY,
  storageGet,
  storageSet,
} from '../shared/storage';

// Module 8: reviews, favourites, notifications, map layers aur audit log.
// Backend ke community.py se bilkul milti hui shaklein.

export type ReviewStatus = 'pending' | 'approved' | 'rejected';

export interface Review {
  id: number;
  rating: number;
  title: string | null;
  body: string;
  status: ReviewStatus;
  author_name: string;
  destination_id: number | null;
  destination_name: string | null;
  destination_slug: string | null;
  hotel_id: number | null;
  hotel_name: string | null;
  is_mine: boolean;
  rejection_reason: string | null;
  created_at: string;
  updated_at: string | null;
}

export interface ReviewList {
  rating_average: number | null;
  rating_count: number;
  reviews: Review[];
  my_review: Review | null;
}

export interface Favourite {
  id: number;
  destination_id: number | null;
  destination_name: string | null;
  destination_slug: string | null;
  destination_image: string | null;
  hotel_id: number | null;
  hotel_name: string | null;
  hotel_image: string | null;
  created_at: string;
}

export interface AppNotification {
  id: number;
  type: string;
  title: string;
  body: string;
  link: string | null;
  is_read: boolean;
  created_at: string;
}

export interface NotificationList {
  unread_count: number;
  notifications: AppNotification[];
}

export interface MapDestination {
  id: number;
  name: string;
  slug: string;
  category: string;
  latitude: number;
  longitude: number;
  image_url: string | null;
  rating_average: number | null;
  rating_count: number;
}

export interface MapHotel {
  id: number;
  name: string;
  destination_id: number;
  destination_name: string | null;
  destination_slug: string | null;
  latitude: number;
  longitude: number;
  approximate: boolean;
  price_min: number;
  price_max: number;
  rating_average: number | null;
  rating_count: number;
}

export interface MapSegment {
  id: number;
  route_name: string;
  from_place: string;
  to_place: string;
  from_latitude: number | null;
  from_longitude: number | null;
  to_latitude: number | null;
  to_longitude: number | null;
  current_status: string;
  stale: boolean;
  vehicle_suitability: string;
}

export interface MapEmergency {
  id: number;
  category: string;
  name: string;
  phone: string;
  latitude: number | null;
  longitude: number | null;
  approximate: boolean;
  scope_label: string;
}

export interface MapLayers {
  destinations: MapDestination[];
  hotels: MapHotel[];
  road_segments: MapSegment[];
  emergency: MapEmergency[];
}

export interface AuditLogEntry {
  id: number;
  actor_id: number | null;
  actor_name: string | null;
  actor_email: string | null;
  action: string;
  entity_type: string;
  entity_id: number | null;
  details: string | null;
  created_at: string;
}

export interface AuditLogList {
  total: number;
  page: number;
  page_size: number;
  items: AuditLogEntry[];
}

// Guest ke dil device par yahan rehte hain; login par account mein mil
// jate hain (AuthApi merge karta hai) aur phir yehi list account ki
// asal halat dikhati hai.
// Keys shared/storage.ts mein hain taake AuthApi ka merge bhi wohi parhe.

@Injectable({ providedIn: 'root' })
export class CommunityApi {
  private http = inject(HttpClient);
  private auth = inject(AuthApi);

  // Dil wale button ki halat poori site par ek hi jagah se.
  savedDestinationIds = signal<Set<number>>(
    this.readGuestFavourites(GUEST_FAVOURITE_DESTINATIONS_KEY),
  );
  savedHotelIds = signal<Set<number>>(
    this.readGuestFavourites(GUEST_FAVOURITE_HOTELS_KEY),
  );
  unreadNotifications = signal(0);
  private favouritesLoadedFor: number | null = null;

  // ---------- Reviews ----------

  destinationReviews(slug: string): Observable<ReviewList> {
    return this.http.get<ReviewList>(`${API_URL}/destinations/${encodeURIComponent(slug)}/reviews`);
  }

  hotelReviews(hotelId: number): Observable<ReviewList> {
    return this.http.get<ReviewList>(`${API_URL}/hotels/${hotelId}/reviews`);
  }

  writeDestinationReview(
    slug: string,
    rating: number,
    title: string,
    body: string,
  ): Observable<Review> {
    return this.http.post<Review>(`${API_URL}/destinations/${encodeURIComponent(slug)}/reviews`, {
      rating,
      title: title.trim() || null,
      body,
    });
  }

  writeHotelReview(
    hotelId: number,
    rating: number,
    title: string,
    body: string,
  ): Observable<Review> {
    return this.http.post<Review>(`${API_URL}/hotels/${hotelId}/reviews`, {
      rating,
      title: title.trim() || null,
      body,
    });
  }

  myReviews(): Observable<Review[]> {
    return this.http.get<Review[]>(`${API_URL}/auth/me/reviews`);
  }

  deleteReview(reviewId: number): Observable<unknown> {
    return this.http.delete(`${API_URL}/reviews/${reviewId}`);
  }

  adminReviews(status: ReviewStatus = 'pending'): Observable<Review[]> {
    return this.http.get<Review[]>(`${API_URL}/admin/reviews`, {
      params: { status },
    });
  }

  decideReview(
    reviewId: number,
    status: 'approved' | 'rejected',
    reason?: string,
  ): Observable<Review> {
    return this.http.patch<Review>(`${API_URL}/admin/reviews/${reviewId}`, {
      status,
      reason: reason || null,
    });
  }

  // ---------- Favourites ----------

  private readGuestFavourites(key: string): Set<number> {
    try {
      const raw = storageGet(key);
      const parsed: unknown = raw ? JSON.parse(raw) : [];
      return new Set(
        Array.isArray(parsed)
          ? parsed.filter((id): id is number => typeof id === 'number')
          : [],
      );
    } catch {
      return new Set();
    }
  }

  private writeGuestFavourites(key: string, ids: Set<number>) {
    storageSet(key, JSON.stringify([...ids]));
  }

  // Login wala user ho to account ki list ek dafa load kar lo; guest ke
  // dil localStorage se hi chalte hain.
  ensureFavouritesLoaded() {
    const user = this.auth.currentUser();
    if (!user) {
      // Logout ke baad account wale dil guest ko na dikhein.
      if (this.favouritesLoadedFor !== null) {
        this.favouritesLoadedFor = null;
        this.savedDestinationIds.set(
          this.readGuestFavourites(GUEST_FAVOURITE_DESTINATIONS_KEY),
        );
        this.savedHotelIds.set(
          this.readGuestFavourites(GUEST_FAVOURITE_HOTELS_KEY),
        );
      }
      return;
    }
    if (this.favouritesLoadedFor === user.id) return;
    this.favouritesLoadedFor = user.id;
    this.myFavourites().subscribe({
      next: (rows) => this.applyFavourites(rows),
      error: () => (this.favouritesLoadedFor = null),
    });
  }

  private applyFavourites(rows: Favourite[]) {
    const destinations = new Set(
      rows.filter((r) => r.destination_id).map((r) => r.destination_id as number),
    );
    const hotels = new Set(
      rows.filter((r) => r.hotel_id).map((r) => r.hotel_id as number),
    );
    this.savedDestinationIds.set(destinations);
    this.savedHotelIds.set(hotels);
    this.writeGuestFavourites(GUEST_FAVOURITE_DESTINATIONS_KEY, destinations);
    this.writeGuestFavourites(GUEST_FAVOURITE_HOTELS_KEY, hotels);
  }

  myFavourites(): Observable<Favourite[]> {
    return this.http.get<Favourite[]>(`${API_URL}/auth/me/favourites`);
  }

  isDestinationSaved(id: number): boolean {
    return this.savedDestinationIds().has(id);
  }

  isHotelSaved(id: number): boolean {
    return this.savedHotelIds().has(id);
  }

  // Dil dabana: login ho to account par save hota hai, guest ho to isi
  // device par. Dono surat mein button foran badal jata hai.
  toggleDestination(id: number) {
    const saved = this.isDestinationSaved(id);
    const next = new Set(this.savedDestinationIds());
    if (saved) next.delete(id);
    else next.add(id);
    this.savedDestinationIds.set(next);
    this.writeGuestFavourites(GUEST_FAVOURITE_DESTINATIONS_KEY, next);
    if (this.auth.currentUser()) {
      this.http
        .post<{ saved: boolean }>(`${API_URL}/auth/me/favourites/toggle`, {
          destination_id: id,
        })
        .subscribe({
          next: (res) => {
            const confirm = new Set(this.savedDestinationIds());
            if (res.saved) confirm.add(id);
            else confirm.delete(id);
            this.savedDestinationIds.set(confirm);
            this.writeGuestFavourites(
              GUEST_FAVOURITE_DESTINATIONS_KEY,
              confirm,
            );
          },
          error: () => {
            // Server ne nahi mana to dil wapas purani halat par.
            const rollback = new Set(this.savedDestinationIds());
            if (saved) rollback.add(id);
            else rollback.delete(id);
            this.savedDestinationIds.set(rollback);
            this.writeGuestFavourites(
              GUEST_FAVOURITE_DESTINATIONS_KEY,
              rollback,
            );
          },
        });
    }
  }

  toggleHotel(id: number) {
    const saved = this.isHotelSaved(id);
    const next = new Set(this.savedHotelIds());
    if (saved) next.delete(id);
    else next.add(id);
    this.savedHotelIds.set(next);
    this.writeGuestFavourites(GUEST_FAVOURITE_HOTELS_KEY, next);
    if (this.auth.currentUser()) {
      this.http
        .post<{ saved: boolean }>(`${API_URL}/auth/me/favourites/toggle`, {
          hotel_id: id,
        })
        .subscribe({
          next: (res) => {
            const confirm = new Set(this.savedHotelIds());
            if (res.saved) confirm.add(id);
            else confirm.delete(id);
            this.savedHotelIds.set(confirm);
            this.writeGuestFavourites(GUEST_FAVOURITE_HOTELS_KEY, confirm);
          },
          error: () => {
            const rollback = new Set(this.savedHotelIds());
            if (saved) rollback.add(id);
            else rollback.delete(id);
            this.savedHotelIds.set(rollback);
            this.writeGuestFavourites(GUEST_FAVOURITE_HOTELS_KEY, rollback);
          },
        });
    }
  }

  // ---------- Notifications ----------

  notifications(limit = 30): Observable<NotificationList> {
    return this.http
      .get<NotificationList>(`${API_URL}/auth/me/notifications`, {
        params: { limit },
      })
      .pipe(tap((res) => this.unreadNotifications.set(res.unread_count)));
  }

  refreshUnreadCount() {
    if (!this.auth.currentUser()) {
      this.unreadNotifications.set(0);
      return;
    }
    this.http
      .get<{ unread_count: number }>(
        `${API_URL}/auth/me/notifications/unread-count`,
      )
      .subscribe({
        next: (res) => this.unreadNotifications.set(res.unread_count),
        error: () => undefined,
      });
  }

  markNotificationRead(id: number): Observable<AppNotification> {
    return this.http
      .patch<AppNotification>(`${API_URL}/auth/me/notifications/${id}/read`, {})
      .pipe(
        tap(() =>
          this.unreadNotifications.update((count) => Math.max(0, count - 1)),
        ),
      );
  }

  markAllNotificationsRead(): Observable<{ marked_read: number }> {
    return this.http
      .post<{ marked_read: number }>(
        `${API_URL}/auth/me/notifications/read-all`,
        {},
      )
      .pipe(tap(() => this.unreadNotifications.set(0)));
  }

  // ---------- Map aur audit ----------

  mapLayers(): Observable<MapLayers> {
    return this.http.get<MapLayers>(`${API_URL}/map/layers`);
  }

  auditLogs(
    page = 1,
    action?: string,
  ): Observable<AuditLogList> {
    const params: Record<string, string | number> = { page, page_size: 20 };
    if (action) params['action'] = action;
    return this.http.get<AuditLogList>(`${API_URL}/admin/audit-logs`, {
      params,
    });
  }
}

// Sitaare dikhane ka ek hi tareeqa: asal average, warna saaf khaali halat.
export function ratingLabel(
  average: number | null | undefined,
  count: number | undefined,
): string {
  if (!average || !count) return 'Abhi koi review nahi';
  return `${average.toFixed(2)} (${count} review${count === 1 ? '' : 's'})`;
}
