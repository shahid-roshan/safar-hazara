import { Injectable, inject } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';
import { API_URL } from '../config';

// Backend ke roads.py schemas se milte hue (Module 3).
// Status hamesha segment par hota hai aur sirf verified (moderator ki
// approve ki hui) taaza report se banta hai; warna "unknown" aata hai.
export type RoadStatus = 'open' | 'difficult' | 'restricted' | 'closed';
export type CurrentRoadStatus = RoadStatus | 'unknown';
export type RoadCondition = 'good' | 'damaged' | 'under_construction';
export type ClosureReason = 'snowfall' | 'landslide' | 'flooding' | 'maintenance' | 'other';
export type VehicleSuitability = 'car' | 'suv' | 'jeep' | '4x4';

export interface LatestRoadReport {
  status: RoadStatus;
  condition: RoadCondition | null;
  closure_reason: ClosureReason | null;
  note: string | null;
  reporter_name: string;
  source: string;
  verified_at: string | null;
}

export interface RoadSegment {
  id: number;
  route_id: number;
  sort_order: number;
  from_place: string;
  to_place: string;
  from_destination_slug: string | null;
  to_destination_slug: string | null;
  distance_km: number | null;
  travel_minutes: number | null;
  altitude_from_m: number | null;
  altitude_to_m: number | null;
  vehicle_suitability: VehicleSuitability;
  seasonal_note: string | null;
  alternative_note: string | null;
  current_status: CurrentRoadStatus;
  stale: boolean;
  last_verified_at: string | null;
  latest_report: LatestRoadReport | null;
}

export interface RoadRoute {
  id: number;
  name: string;
  slug: string;
  description: string | null;
  start_place: string;
  end_place: string;
  total_distance_km: number | null;
  is_published: boolean;
  sort_order: number;
  overall_status: CurrentRoadStatus;
  segments: RoadSegment[];
}

export interface VerifiedRoadReport {
  id: number;
  status: RoadStatus;
  condition: RoadCondition | null;
  closure_reason: ClosureReason | null;
  note: string | null;
  reporter_name: string;
  source: string;
  created_at: string;
  verified_at: string | null;
}

export interface RoadSegmentDetail extends RoadSegment {
  route_name: string;
  route_slug: string;
  recent_reports: VerifiedRoadReport[];
}

export interface NewRoadReport {
  status: RoadStatus;
  reporter_name: string;
  note: string | null;
  condition: RoadCondition | null;
  closure_reason: ClosureReason | null;
  evidence_url: string | null;
}

export interface ReportSubmitted {
  id: number;
  segment_id: number;
  status: RoadStatus;
  verification_status: 'pending' | 'approved' | 'rejected';
  message: string;
}

export interface PendingRoadReport {
  id: number;
  segment_id: number | null;
  segment_label: string;
  route_name: string | null;
  destination_name: string | null;
  status: RoadStatus;
  condition: RoadCondition | null;
  closure_reason: ClosureReason | null;
  note: string | null;
  reporter_name: string;
  source: string;
  evidence_url: string | null;
  created_at: string;
}

// Admin ke route/segment form (backend ke RouteIn / SegmentIn).
export interface RouteForm {
  name: string;
  slug: string;
  description: string | null;
  start_place: string;
  end_place: string;
  total_distance_km: number | null;
  is_published: boolean;
  sort_order: number;
}

export interface SegmentForm {
  sort_order: number;
  from_place: string;
  to_place: string;
  from_destination_id: number | null;
  to_destination_id: number | null;
  distance_km: number | null;
  travel_minutes: number | null;
  altitude_from_m: number | null;
  altitude_to_m: number | null;
  vehicle_suitability: VehicleSuitability;
  seasonal_note: string | null;
  alternative_note: string | null;
}

export const ROAD_STATUS_LABELS: Record<CurrentRoadStatus, string> = {
  open: 'Open',
  difficult: 'Difficult',
  restricted: 'Restricted',
  closed: 'Closed',
  unknown: 'No verified report',
};

export const VEHICLE_LABELS: Record<VehicleSuitability, string> = {
  car: 'All vehicles',
  suv: 'SUV / high clearance',
  jeep: 'Jeep only',
  '4x4': '4x4 only',
};

export const CONDITION_LABELS: Record<RoadCondition, string> = {
  good: 'Road in good condition',
  damaged: 'Road damaged',
  under_construction: 'Under construction',
};

export const CLOSURE_LABELS: Record<ClosureReason, string> = {
  snowfall: 'Snowfall',
  landslide: 'Landslide',
  flooding: 'Flooding',
  maintenance: 'Maintenance work',
  other: 'Other reason',
};

// "2 ghante pehle" jaisi insani zuban; purani khabar par saaf pata chale.
export function verifiedAgo(iso: string | null): string {
  if (!iso) return 'Abhi tak koi verified report nahi';
  const verifiedAt = new Date(iso).getTime();
  if (!Number.isFinite(verifiedAt)) return 'Abhi tak koi verified report nahi';
  const minutes = Math.max(0, Math.round((Date.now() - verifiedAt) / 60000));
  if (minutes < 2) return 'Abhi abhi verify hua';
  if (minutes < 60) return `${minutes} minute pehle verify hua`;
  const hours = Math.round(minutes / 60);
  if (hours < 48) return `${hours} ${hours === 1 ? 'ghanta' : 'ghante'} pehle verify hua`;
  const days = Math.round(hours / 24);
  return `${days} ${days === 1 ? 'din' : 'din'} pehle verify hua — khabar purani hai`;
}

export function travelTime(minutes: number | null): string {
  if (!minutes || minutes < 0) return '';
  if (minutes < 60) return `${minutes} min`;
  const hours = Math.floor(minutes / 60);
  const rest = minutes % 60;
  return rest ? `${hours} hr ${rest} min` : `${hours} hr`;
}

@Injectable({ providedIn: 'root' })
export class RoadApi {
  private http = inject(HttpClient);

  getRoutes(): Observable<RoadRoute[]> {
    return this.http.get<RoadRoute[]>(`${API_URL}/routes`);
  }

  getRoute(slug: string): Observable<RoadRoute> {
    return this.http.get<RoadRoute>(`${API_URL}/routes/${encodeURIComponent(slug)}`);
  }

  getSegment(id: number): Observable<RoadSegmentDetail> {
    return this.http.get<RoadSegmentDetail>(`${API_URL}/segments/${id}`);
  }

  // Report pending rehti hai; moderator approve kare to publish hoti hai.
  submitReport(segmentId: number, report: NewRoadReport): Observable<ReportSubmitted> {
    return this.http.post<ReportSubmitted>(
      `${API_URL}/segments/${segmentId}/reports`,
      report,
    );
  }

  // ---------- Moderator / admin (token interceptor lagata hai) ----------

  getPendingReports(): Observable<PendingRoadReport[]> {
    return this.http.get<PendingRoadReport[]>(`${API_URL}/admin/reports/pending`);
  }

  approveReport(id: number): Observable<PendingRoadReport> {
    return this.http.post<PendingRoadReport>(`${API_URL}/admin/reports/${id}/approve`, {});
  }

  rejectReport(id: number, reason: string): Observable<PendingRoadReport> {
    return this.http.post<PendingRoadReport>(`${API_URL}/admin/reports/${id}/reject`, {
      reason,
    });
  }

  getAdminRoutes(): Observable<RoadRoute[]> {
    return this.http.get<RoadRoute[]>(`${API_URL}/admin/routes`);
  }

  createRoute(data: RouteForm): Observable<RoadRoute> {
    return this.http.post<RoadRoute>(`${API_URL}/admin/routes`, data);
  }

  updateRoute(id: number, data: RouteForm): Observable<RoadRoute> {
    return this.http.put<RoadRoute>(`${API_URL}/admin/routes/${id}`, data);
  }

  deleteRoute(id: number): Observable<void> {
    return this.http.delete<void>(`${API_URL}/admin/routes/${id}`);
  }

  createSegment(routeId: number, data: SegmentForm): Observable<RoadSegment> {
    return this.http.post<RoadSegment>(`${API_URL}/admin/routes/${routeId}/segments`, data);
  }

  updateSegment(id: number, data: SegmentForm): Observable<RoadSegment> {
    return this.http.put<RoadSegment>(`${API_URL}/admin/segments/${id}`, data);
  }

  deleteSegment(id: number): Observable<void> {
    return this.http.delete<void>(`${API_URL}/admin/segments/${id}`);
  }
}
