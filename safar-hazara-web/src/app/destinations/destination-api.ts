import { Injectable, inject } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';
import { API_URL } from '../config';

// Backend ke DestinationOut se bilkul milta hua
export interface Destination {
  id: number;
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

@Injectable({ providedIn: 'root' })
export class DestinationApi {
  private http = inject(HttpClient);
  private apiUrl = API_URL + '/destinations';

  getDestinations(): Observable<Destination[]> {
    return this.http.get<Destination[]>(this.apiUrl);
  }

  getDestination(slug: string): Observable<Destination> {
    return this.http.get<Destination>(this.apiUrl + '/' + slug);
  }
}
