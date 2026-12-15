import { Injectable, inject } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';
import { API_URL } from '../config';
import { Role, UserProfile } from '../auth/auth-api';
import { Destination } from '../destinations/destination-api';
import { Report } from '../destinations/report-api';

// Dashboard ki ginti (stats)
export interface Stats {
  destinations: number;
  hotels: number;
  reports: number;
  users: number;
  pending_reports: number;
  pending_bookings: number;
  transport_operators: number;
  pending_transport_requests: number;
  active_advisories: number;
  emergency_contacts: number;
  saved_trips: number;
  // Module 8: dashboard chart asal data se.
  pending_reviews: number;
  reviews: number;
  favourites: number;
  destinations_by_district: { district: string; count: number }[];
  booking_requests_by_status: Record<string, number>;
  transport_requests_by_status: Record<string, number>;
  users_by_role: Record<string, number>;
}

// Super admin ki users list (paginated)
export interface UserList {
  items: UserProfile[];
  total: number;
  limit: number;
  offset: number;
}

// Admin list mein report jagah ke naam ke saath aati hai
export interface AdminReport extends Report {
  destination_id: number | null;
  destination_name: string | null;
  segment_id: number | null;
  verification_status: string;
}

// Backend ke DestinationIn se milta hua (nayi jagah banane / badalne ke liye)
export interface DestinationForm {
  name: string;
  slug: string;
  description: string;
  latitude: number;
  longitude: number;
  best_season: string | null;
  transport: string | null;
  packing_tips: string | null;
  local_tips: string | null;
  image_url: string | null;
  district_id: number | null;
  parent_id: number | null;
  category: string;
  altitude_m: number | null;
  history: string | null;
  entry_fee: string | null;
  accessibility: string | null;
  family_suitable: boolean | null;
  facilities: string | null;
  mobile_coverage: string | null;
  restrictions: string | null;
  is_featured: boolean;
  status: string;
}

// Sirf woh API calls jo login ke baghair nahi ho sakteen.
// Token har request ke saath auth interceptor lagata hai; role ki asli
// checking backend par hoti hai.
@Injectable({ providedIn: 'root' })
export class AdminApi {
  private http = inject(HttpClient);

  stats(): Observable<Stats> {
    return this.http.get<Stats>(`${API_URL}/admin/stats`);
  }

  createDestination(data: DestinationForm): Observable<Destination> {
    return this.http.post<Destination>(`${API_URL}/admin/destinations`, data);
  }

  updateDestination(id: number, data: DestinationForm): Observable<Destination> {
    return this.http.put<Destination>(`${API_URL}/admin/destinations/${id}`, data);
  }

  deleteDestination(id: number): Observable<void> {
    return this.http.delete<void>(`${API_URL}/admin/destinations/${id}`);
  }

  // Admin list mein draft jaghein bhi aati hain (public list mein nahi).
  getAdminDestinations(): Observable<Destination[]> {
    return this.http.get<Destination[]>(`${API_URL}/admin/destinations`);
  }

  setDestinationStatus(id: number, status: string): Observable<Destination> {
    return this.http.patch<Destination>(
      `${API_URL}/admin/destinations/${id}/status`,
      { status },
    );
  }

  createDivision(data: {
    province_id: number;
    name: string;
    name_ur: string | null;
    slug: string;
  }): Observable<{ id: number; name: string; slug: string }> {
    return this.http.post<{ id: number; name: string; slug: string }>(
      `${API_URL}/admin/geography/divisions`,
      data,
    );
  }

  createDistrict(data: {
    division_id: number;
    name: string;
    name_ur: string | null;
    slug: string;
  }): Observable<{ id: number; name: string; slug: string }> {
    return this.http.post<{ id: number; name: string; slug: string }>(
      `${API_URL}/admin/geography/districts`,
      data,
    );
  }

  getReports(): Observable<AdminReport[]> {
    return this.http.get<AdminReport[]>(`${API_URL}/admin/reports`);
  }

  deleteReport(id: number): Observable<void> {
    return this.http.delete<void>(`${API_URL}/admin/reports/${id}`);
  }

  // ---------- Users aur roles (sirf super admin) ----------

  getUsers(limit = 50, offset = 0, search = ''): Observable<UserList> {
    const params = new URLSearchParams({
      limit: String(limit),
      offset: String(offset),
    });
    if (search.trim()) {
      params.set('search', search.trim());
    }
    return this.http.get<UserList>(`${API_URL}/admin/users?${params.toString()}`);
  }

  changeUserRole(userId: number, role: Role): Observable<UserProfile> {
    return this.http.patch<UserProfile>(`${API_URL}/admin/users/${userId}/role`, { role });
  }

  changeUserStatus(userId: number, isActive: boolean): Observable<UserProfile> {
    return this.http.patch<UserProfile>(`${API_URL}/admin/users/${userId}/status`, {
      is_active: isActive,
    });
  }
}
