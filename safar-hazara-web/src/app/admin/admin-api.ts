import { Injectable, inject } from '@angular/core';
import { HttpClient, HttpHeaders } from '@angular/common/http';
import { Observable } from 'rxjs';
import { API_URL } from '../config';
import { AuthApi } from '../auth/auth-api';
import { Destination } from '../destinations/destination-api';
import { Hotel } from '../destinations/hotel-api';
import { Report } from '../destinations/report-api';

// Dashboard ki ginti (stats)
export interface Stats {
  destinations: number;
  hotels: number;
  reports: number;
}

// Admin list mein report jagah ke naam ke saath aati hai
export interface AdminReport extends Report {
  destination_id: number;
  destination_name: string;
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
}

// Backend ke HotelIn se milta hua
export interface HotelForm {
  destination_id: number;
  name: string;
  description: string | null;
  price_min: number;
  price_max: number;
  services: string | null;
  phone: string | null;
  image_url: string | null;
}

// Sirf woh API calls jo login ke baghair nahi ho sakteen.
// Har call ke saath token "Authorization: Bearer ..." ban kar jata hai.
@Injectable({ providedIn: 'root' })
export class AdminApi {
  private http = inject(HttpClient);
  private auth = inject(AuthApi);

  private options() {
    return {
      headers: new HttpHeaders({ Authorization: `Bearer ${this.auth.token()}` }),
    };
  }

  stats(): Observable<Stats> {
    return this.http.get<Stats>(`${API_URL}/admin/stats`, this.options());
  }

  getAllHotels(): Observable<Hotel[]> {
    return this.http.get<Hotel[]>(`${API_URL}/hotels`);
  }

  createDestination(data: DestinationForm): Observable<Destination> {
    return this.http.post<Destination>(`${API_URL}/admin/destinations`, data, this.options());
  }

  updateDestination(id: number, data: DestinationForm): Observable<Destination> {
    return this.http.put<Destination>(`${API_URL}/admin/destinations/${id}`, data, this.options());
  }

  deleteDestination(id: number): Observable<void> {
    return this.http.delete<void>(`${API_URL}/admin/destinations/${id}`, this.options());
  }

  createHotel(data: HotelForm): Observable<Hotel> {
    return this.http.post<Hotel>(`${API_URL}/admin/hotels`, data, this.options());
  }

  updateHotel(id: number, data: HotelForm): Observable<Hotel> {
    return this.http.put<Hotel>(`${API_URL}/admin/hotels/${id}`, data, this.options());
  }

  deleteHotel(id: number): Observable<void> {
    return this.http.delete<void>(`${API_URL}/admin/hotels/${id}`, this.options());
  }

  getReports(): Observable<AdminReport[]> {
    return this.http.get<AdminReport[]>(`${API_URL}/admin/reports`, this.options());
  }

  deleteReport(id: number): Observable<void> {
    return this.http.delete<void>(`${API_URL}/admin/reports/${id}`, this.options());
  }
}
