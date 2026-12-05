import { Injectable, inject } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';
import { API_URL } from '../config';

// Backend ke HotelOut se bilkul milta hua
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
}

@Injectable({ providedIn: 'root' })
export class HotelApi {
  private http = inject(HttpClient);
  private apiUrl = API_URL + '/hotels';

  // Address banta hai: /hotels?destination_id=3
  getHotels(destinationId: number): Observable<Hotel[]> {
    return this.http.get<Hotel[]>(this.apiUrl, { params: { destination_id: destinationId } });
  }
}
