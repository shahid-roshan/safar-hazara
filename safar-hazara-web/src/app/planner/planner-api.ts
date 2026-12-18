import { Injectable, inject } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';
import { API_URL } from '../config';

// Manual Trip Planner (Module 7). Plan backend ke deterministic rules se
// banta hai — asal route segments, fare guide aur hotel qeematon par.
// Ye AI nahi hai, aur har number ke saath us ki bunyaad (basis) aati hai.

export type TripVehicle = 'own_car' | 'own_jeep' | 'rented_jeep' | 'public';
export type TravelType =
  | 'family'
  | 'couple'
  | 'friends'
  | 'solo'
  | 'adventure'
  | 'relaxed';
export type StayLevel = 'economy' | 'standard' | 'premium';

export const VEHICLE_OPTIONS: { value: TripVehicle; label: string }[] = [
  { value: 'own_car', label: 'Own car' },
  { value: 'own_jeep', label: 'Own jeep / 4x4' },
  { value: 'rented_jeep', label: 'Rented jeep (with driver)' },
  { value: 'public', label: 'Public transport' },
];

export const TRAVEL_TYPE_OPTIONS: { value: TravelType; label: string }[] = [
  { value: 'family', label: 'Family' },
  { value: 'couple', label: 'Couple' },
  { value: 'friends', label: 'Friends' },
  { value: 'solo', label: 'Solo' },
  { value: 'adventure', label: 'Adventure' },
  { value: 'relaxed', label: 'Relaxed' },
];

export const STAY_LEVEL_OPTIONS: { value: StayLevel; label: string }[] = [
  { value: 'economy', label: 'Economy' },
  { value: 'standard', label: 'Standard' },
  { value: 'premium', label: 'Premium' },
];

// Basis ka insaani matlab, budget line ke neeche chhota sa likha jata hai.
export const BASIS_LABELS: Record<string, string> = {
  estimate: 'estimate',
  fare_guide: 'from the fare guide, indicative',
  indicative_hotel_price: 'from indicative hotel prices',
  destination_data: 'from destination information',
  included: 'included',
  not_included: 'not included',
};

export interface PlanInputs {
  start_place: string;
  origin_slug?: string | null;
  destination_slug: string;
  days: number;
  adults: number;
  children: number;
  budget_pkr?: number | null;
  vehicle: TripVehicle;
  travel_type: TravelType;
  accommodation_level: StayLevel;
}

export interface BudgetLine {
  key: string;
  label: string;
  amount: number;
  basis: string;
  detail: string;
}

export interface PlanBudget {
  level: StayLevel;
  lines: BudgetLine[];
  total: number;
  per_person: number;
  rooms: number;
  nights: number;
}

export interface PlanPlace {
  name: string;
  slug: string | null;
  category: string | null;
  altitude_m: number | null;
  image_url: string | null;
}

export interface PlanDay {
  day: number;
  title: string;
  detail: string;
  places: PlanPlace[];
  notes: string[];
  estimated_cost: number;
}

export interface PlanSegment {
  id: number;
  from_place: string;
  to_place: string;
  distance_km: number | null;
  travel_minutes: number | null;
  vehicle_suitability: string;
  seasonal_note: string | null;
  current_status: string;
  stale: boolean;
  last_verified_at: string | null;
}

export interface PlanWarning {
  level: string;
  title: string;
  detail: string;
}

export interface PlanAdvisory {
  id: number;
  title: string;
  body: string;
  severity: string;
  advisory_type: string;
  scope_label: string;
  source: string | null;
}

export interface TripPlan {
  inputs: PlanInputs;
  title: string;
  destination: {
    name: string;
    slug: string;
    category: string;
    altitude_m: number | null;
    best_season: string | null;
    image_url: string | null;
    district_name: string | null;
  };
  route: {
    distance_one_way_km: number | null;
    round_trip_km: number | null;
    travel_minutes: number | null;
    distance_basis: string;
    segments: PlanSegment[];
  };
  itinerary: PlanDay[];
  budget: PlanBudget;
  comparison: Record<StayLevel, { total: number; per_person: number }>;
  budget_pkr: number | null;
  over_budget: boolean;
  suggestions: string[];
  warnings: PlanWarning[];
  advisories: PlanAdvisory[];
  assumptions: string[];
}

export interface SavedTrip {
  id: number;
  title: string;
  destination: { name: string; slug: string } | null;
  inputs: PlanInputs;
  total_estimated: number;
  share_token: string | null;
  created_at: string;
  result?: TripPlan;
}

@Injectable({ providedIn: 'root' })
export class PlannerApi {
  private http = inject(HttpClient);

  plan(inputs: PlanInputs): Observable<TripPlan> {
    return this.http.post<TripPlan>(`${API_URL}/planner/plan`, inputs);
  }

  saveTrip(inputs: PlanInputs, share = false): Observable<SavedTrip> {
    return this.http.post<SavedTrip>(`${API_URL}/auth/me/trips`, {
      inputs,
      share,
    });
  }

  myTrips(): Observable<SavedTrip[]> {
    return this.http.get<SavedTrip[]>(`${API_URL}/auth/me/trips`);
  }

  getTrip(id: number): Observable<SavedTrip> {
    return this.http.get<SavedTrip>(`${API_URL}/auth/me/trips/${id}`);
  }

  sharedTrip(token: string): Observable<{ title: string; result: TripPlan }> {
    return this.http.get<{ title: string; result: TripPlan }>(
      `${API_URL}/planner/shared/${encodeURIComponent(token)}`,
    );
  }

  deleteTrip(id: number): Observable<void> {
    return this.http.delete<void>(`${API_URL}/auth/me/trips/${id}`);
  }

  shareTrip(id: number): Observable<{ share_token: string }> {
    return this.http.post<{ share_token: string }>(
      `${API_URL}/auth/me/trips/${id}/share`,
      {},
    );
  }

  unshareTrip(id: number): Observable<void> {
    return this.http.delete<void>(`${API_URL}/auth/me/trips/${id}/share`);
  }
}
