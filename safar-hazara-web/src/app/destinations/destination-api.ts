import { Injectable, inject } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';
import { API_URL } from '../config';

// Backend ke DestinationOut se bilkul milta hua (Module 2 ke baad).
export interface PlaceRef {
  id: number;
  name: string;
  slug: string;
}

export interface DistrictRef extends PlaceRef {
  division: string;
  province: string;
  country: string;
}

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
  district: DistrictRef | null;
  parent: PlaceRef | null;
  // Asal review rating (Module 8); review na ho to null.
  rating_average: number | null;
  rating_count: number;
}

export interface NearbyPlace extends PlaceRef {
  category: string;
  image_url: string | null;
  distance_km: number;
}

export interface DestinationDetail extends Destination {
  gallery: { id: number; image_url: string; caption: string | null; sort_order: number }[];
  attractions: PlaceRef[];
  nearby: NearbyPlace[];
}

// Geography ki poori tartib: mulk se district tak.
export interface DistrictNode extends PlaceRef {
  name_ur: string | null;
  destinations: number;
}
export interface DivisionNode extends PlaceRef {
  name_ur: string | null;
  districts: DistrictNode[];
}
export interface ProvinceNode extends PlaceRef {
  name_ur: string | null;
  divisions: DivisionNode[];
}
export interface CountryNode extends PlaceRef {
  name_ur: string | null;
  code: string | null;
  provinces: ProvinceNode[];
}

@Injectable({ providedIn: 'root' })
export class DestinationApi {
  private http = inject(HttpClient);
  private apiUrl = API_URL + '/destinations';

  getDestinations(): Observable<Destination[]> {
    return this.http.get<Destination[]>(this.apiUrl);
  }

  getDestination(slug: string): Observable<DestinationDetail> {
    return this.http.get<DestinationDetail>(this.apiUrl + '/' + encodeURIComponent(slug));
  }

  getGeography(): Observable<CountryNode[]> {
    return this.http.get<CountryNode[]>(API_URL + '/geography');
  }
}
