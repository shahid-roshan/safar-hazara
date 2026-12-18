import { hotelPhotos } from './hotel-photos';
import { Injectable, inject } from '@angular/core';
import { HttpClient, HttpParams } from '@angular/common/http';
import { Observable, map } from 'rxjs';
import { API_URL } from '../config';
import { PlaceRef } from '../destinations/destination-api';

// Hotels, rooms aur booking requests (Module 4).
// Qeematein indicative hain (takreeban); booking request pakki booking
// nahi hoti — hotel confirm kare to pakki hoti hai, payment hotel par.

export type HotelType =
  | 'hotel'
  | 'resort'
  | 'guest_house'
  | 'hut'
  | 'motel'
  | 'rest_house'
  | 'camp';

export const HOTEL_TYPE_LABELS: Record<HotelType, string> = {
  hotel: 'Hotel',
  resort: 'Resort',
  guest_house: 'Guest House',
  hut: 'Huts',
  motel: 'Motel',
  rest_house: 'Rest House',
  camp: 'Camp',
};

export type VerificationStatus = 'unverified' | 'pending' | 'verified';
export type BookingStatus = 'pending' | 'confirmed' | 'rejected' | 'cancelled';

export const BOOKING_STATUS_LABELS: Record<BookingStatus, string> = {
  pending: 'Pending',
  confirmed: 'Confirmed',
  rejected: 'Rejected',
  cancelled: 'Cancelled',
};

export interface Hotel {
  id: number;
  destination_id: number;
  name: string;
  description: string | null;
  price_min: number;
  price_max: number;
  services: string | null;
  phone: string | null;
  image_url: string | null;
  hotel_type: HotelType;
  verification_status: VerificationStatus;
  is_verified: boolean;
  star_category: number | null;
  address: string | null;
  latitude: number | null;
  longitude: number | null;
  whatsapp: string | null;
  check_in_time: string | null;
  check_out_time: string | null;
  family_policy: string | null;
  cancellation_policy: string | null;
  status: string;
  destination: PlaceRef | null;
  district: PlaceRef | null;
  rating_average: number | null;
  rating_count: number;
}

export interface HotelRoom {
  id: number;
  hotel_id: number;
  name: string;
  capacity_adults: number;
  capacity_children: number;
  beds: string | null;
  price_normal: number;
  price_weekend: number | null;
  price_peak: number | null;
  amenities: string | null;
  total_units: number | null;
  is_indicative: boolean;
  status: string;
  sort_order: number;
}

export interface HotelDetail extends Hotel {
  rooms: HotelRoom[];
  image_is_destination: boolean;
}

export interface AdminHotel extends HotelDetail {
  owner_id: number | null;
  owner_name: string | null;
  owner_email: string | null;
  pending_bookings: number;
}

export interface BookingRequest {
  id: number;
  hotel_id: number;
  hotel_name: string;
  destination_name: string | null;
  room_id: number | null;
  room_name: string | null;
  guest_name: string;
  guest_phone: string;
  guest_email: string | null;
  check_in: string;
  check_out: string;
  nights: number;
  guests: number;
  rooms_requested: number;
  message: string | null;
  status: BookingStatus;
  price_per_night: number | null;
  estimated_total: number | null;
  decision_note: string | null;
  handled_at: string | null;
  created_at: string;
  capacity_note: string | null;
}

export interface BookingForm {
  room_id: number | null;
  guest_name: string;
  guest_phone: string;
  guest_email: string | null;
  check_in: string;
  check_out: string;
  guests: number;
  rooms_requested: number;
  message: string | null;
}

export interface HotelForm {
  destination_id: number;
  name: string;
  description: string | null;
  price_min: number;
  price_max: number;
  services: string | null;
  phone: string | null;
  image_url: string | null;
  hotel_type: HotelType;
  star_category: number | null;
  address: string | null;
  latitude: number | null;
  longitude: number | null;
  whatsapp: string | null;
  check_in_time: string | null;
  check_out_time: string | null;
  family_policy: string | null;
  cancellation_policy: string | null;
  verification_status?: VerificationStatus;
  status?: string;
  owner_id?: number | null;
}

export interface RoomForm {
  name: string;
  capacity_adults: number;
  capacity_children: number;
  beds: string | null;
  price_normal: number;
  price_weekend: number | null;
  price_peak: number | null;
  amenities: string | null;
  total_units: number | null;
  status: string;
  sort_order: number;
}

export interface HotelFilters {
  destination?: string;
  district?: string;
  hotel_type?: string;
  verified?: boolean;
  max_price?: number;
  search?: string;
  sort?: string;
  limit?: number;
  offset?: number;
}

@Injectable({ providedIn: 'root' })
export class HotelApi {
  private http = inject(HttpClient);

  // ---------- Public directory ----------

  listHotels(filters: HotelFilters = {}): Observable<{ items: Hotel[]; total: number }> {
    let params = new HttpParams();
    for (const [key, value] of Object.entries(filters)) {
      if (value !== undefined && value !== null && value !== '') {
        params = params.set(key, String(value));
      }
    }
    return this.http
      .get<Hotel[]>(`${API_URL}/hotels`, { params, observe: 'response' })
      .pipe(
        map((res) => ({
          items: res.body ?? [],
          total: Number(res.headers.get('X-Total-Count') ?? (res.body ?? []).length),
        })),
      );
  }

  // Destination detail page ke liye (purana tareeqa).
  getHotels(destinationId: number): Observable<Hotel[]> {
    return this.http.get<Hotel[]>(`${API_URL}/hotels`, {
      params: { destination_id: destinationId },
    });
  }

  getHotel(id: number): Observable<HotelDetail> {
    return this.http.get<HotelDetail>(`${API_URL}/hotels/${id}`);
  }

  createBookingRequest(hotelId: number, data: BookingForm): Observable<BookingRequest> {
    return this.http.post<BookingRequest>(
      `${API_URL}/hotels/${hotelId}/booking-requests`,
      data,
    );
  }

  // ---------- Tourist account ----------

  myBookingRequests(): Observable<BookingRequest[]> {
    return this.http.get<BookingRequest[]>(`${API_URL}/auth/me/booking-requests`);
  }

  cancelMyBookingRequest(id: number): Observable<BookingRequest> {
    return this.http.patch<BookingRequest>(
      `${API_URL}/auth/me/booking-requests/${id}`,
      {},
    );
  }

  // ---------- Hotel owner (sirf apne hotels) ----------

  ownerHotels(): Observable<HotelDetail[]> {
    return this.http.get<HotelDetail[]>(`${API_URL}/owner/hotels`);
  }

  ownerCreateHotel(data: HotelForm): Observable<HotelDetail> {
    return this.http.post<HotelDetail>(`${API_URL}/owner/hotels`, data);
  }

  ownerUpdateHotel(id: number, data: HotelForm): Observable<HotelDetail> {
    return this.http.put<HotelDetail>(`${API_URL}/owner/hotels/${id}`, data);
  }

  ownerCreateRoom(hotelId: number, data: RoomForm): Observable<HotelRoom> {
    return this.http.post<HotelRoom>(`${API_URL}/owner/hotels/${hotelId}/rooms`, data);
  }

  ownerUpdateRoom(hotelId: number, roomId: number, data: RoomForm): Observable<HotelRoom> {
    return this.http.put<HotelRoom>(
      `${API_URL}/owner/hotels/${hotelId}/rooms/${roomId}`,
      data,
    );
  }

  ownerDeleteRoom(hotelId: number, roomId: number): Observable<void> {
    return this.http.delete<void>(`${API_URL}/owner/hotels/${hotelId}/rooms/${roomId}`);
  }

  ownerBookingRequests(status?: BookingStatus): Observable<BookingRequest[]> {
    const params: Record<string, string> = status ? { status } : {};
    return this.http.get<BookingRequest[]>(`${API_URL}/owner/booking-requests`, { params });
  }

  ownerDecideBooking(
    id: number,
    status: 'confirmed' | 'rejected' | 'cancelled',
    note?: string,
  ): Observable<BookingRequest> {
    return this.http.patch<BookingRequest>(`${API_URL}/owner/booking-requests/${id}`, {
      status,
      note: note || null,
    });
  }

  // ---------- Admin ----------

  adminHotels(): Observable<AdminHotel[]> {
    return this.http.get<AdminHotel[]>(`${API_URL}/admin/hotels`);
  }

  adminCreateHotel(data: HotelForm): Observable<AdminHotel> {
    return this.http.post<AdminHotel>(`${API_URL}/admin/hotels`, data);
  }

  adminUpdateHotel(id: number, data: HotelForm): Observable<AdminHotel> {
    return this.http.put<AdminHotel>(`${API_URL}/admin/hotels/${id}`, data);
  }

  adminDeleteHotel(id: number): Observable<void> {
    return this.http.delete<void>(`${API_URL}/admin/hotels/${id}`);
  }

  adminSetVerification(
    id: number,
    verificationStatus: VerificationStatus,
  ): Observable<AdminHotel> {
    return this.http.patch<AdminHotel>(`${API_URL}/admin/hotels/${id}/verification`, {
      verification_status: verificationStatus,
      publish: true,
    });
  }

  adminCreateRoom(hotelId: number, data: RoomForm): Observable<HotelRoom> {
    return this.http.post<HotelRoom>(`${API_URL}/admin/hotels/${hotelId}/rooms`, data);
  }

  adminUpdateRoom(hotelId: number, roomId: number, data: RoomForm): Observable<HotelRoom> {
    return this.http.put<HotelRoom>(
      `${API_URL}/admin/hotels/${hotelId}/rooms/${roomId}`,
      data,
    );
  }

  adminDeleteRoom(hotelId: number, roomId: number): Observable<void> {
    return this.http.delete<void>(`${API_URL}/admin/hotels/${hotelId}/rooms/${roomId}`);
  }

  adminBookingRequests(status?: BookingStatus): Observable<BookingRequest[]> {
    const params: Record<string, string> = status ? { status } : {};
    return this.http.get<BookingRequest[]>(`${API_URL}/admin/booking-requests`, { params });
  }

  adminDecideBooking(
    id: number,
    status: 'confirmed' | 'rejected' | 'cancelled',
    note?: string,
  ): Observable<BookingRequest> {
    return this.http.patch<BookingRequest>(`${API_URL}/admin/booking-requests/${id}`, {
      status,
      note: note || null,
    });
  }
}

// Hotel ki tasveer: apni na ho to jagah ki tasveer (detail API khud bhi
// yehi karta hai; list mein destination ki tasveer yahan se milti hai).
export function hotelImage(hotel: Hotel, destinationImages: Map<number, string>): string {
  const own = hotelPhotos(hotel.name)[0];
  if (own) return own.src;
  if (hotel.image_url) return hotel.image_url;
  return destinationImages.get(hotel.destination_id) ?? '/naran.jpg';
}

export function hotelLocation(hotel: Hotel): string {
  const parts = [hotel.destination?.name, hotel.district?.name].filter(Boolean);
  return parts.join(' · ') || 'Hazara';
}
