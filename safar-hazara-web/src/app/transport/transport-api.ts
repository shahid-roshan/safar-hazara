import { Injectable, inject } from '@angular/core';
import { HttpClient, HttpParams } from '@angular/common/http';
import { Observable, map } from 'rxjs';
import { API_URL } from '../config';
import { PlaceRef } from '../destinations/destination-api';

// Transport directory, fare guide aur transport requests (Module 5).
// Kiraye indicative hain (takreeban); request pakki booking nahi
// hoti — operator confirm kare to pakki hoti hai, payment safar par
// driver ko. Directory mein sirf asal registered operators aate
// hain; farzi operator kabhi nahi banta.

export type ServiceType =
  | 'jeep_service'
  | 'car_rental'
  | 'private_driver'
  | 'public_transport';

export const SERVICE_TYPE_LABELS: Record<ServiceType, string> = {
  jeep_service: 'Jeep Service',
  car_rental: 'Car Rental',
  private_driver: 'Private Driver',
  public_transport: 'Public Transport',
};

export type VehicleType = 'jeep' | '4x4' | 'car' | 'van' | 'bus' | 'motorcycle';

export const VEHICLE_TYPE_LABELS: Record<VehicleType, string> = {
  jeep: 'Jeep',
  '4x4': '4x4',
  car: 'Car',
  van: 'Van',
  bus: 'Bus',
  motorcycle: 'Motorcycle',
};

export type FareType = 'per_vehicle' | 'per_person';

export const FARE_TYPE_LABELS: Record<FareType, string> = {
  per_vehicle: 'poori gaari',
  per_person: 'per person',
};

export type VerificationStatus = 'unverified' | 'pending' | 'verified';
export type TransportRequestStatus = 'pending' | 'confirmed' | 'rejected' | 'cancelled';

export const TRANSPORT_STATUS_LABELS: Record<TransportRequestStatus, string> = {
  pending: 'Pending — jawab baaki',
  confirmed: 'Confirmed',
  rejected: 'Rejected',
  cancelled: 'Cancelled',
};

export interface TransportFare {
  id: number;
  operator_id: number | null;
  from_place: string;
  to_place: string;
  from_destination: PlaceRef | null;
  to_destination: PlaceRef | null;
  fare_min: number | null;
  fare_max: number | null;
  fare_type: FareType;
  vehicle_type: VehicleType | null;
  season_note: string | null;
  note: string | null;
  is_indicative: boolean;
  status: string;
  sort_order: number;
}

export interface TransportOperator {
  id: number;
  name: string;
  driver_name: string | null;
  service_type: ServiceType;
  vehicle_type: VehicleType;
  vehicle_model: string | null;
  seats_capacity: number;
  description: string | null;
  base_destination_id: number | null;
  base_place: string;
  service_areas: string | null;
  phone: string | null;
  whatsapp: string | null;
  image_url: string | null;
  verification_status: VerificationStatus;
  is_verified: boolean;
  status: string;
  base_destination: PlaceRef | null;
  district: PlaceRef | null;
  fare_count: number;
}

export interface TransportOperatorDetail extends TransportOperator {
  fares: TransportFare[];
}

export interface AdminTransportOperator extends TransportOperatorDetail {
  owner_id: number | null;
  owner_name: string | null;
  owner_email: string | null;
  pending_requests: number;
}

export interface AdminTransportFare extends TransportFare {
  operator_name: string | null;
}

export interface TransportRequest {
  id: number;
  operator_id: number | null;
  operator_name: string | null;
  guest_name: string;
  guest_phone: string;
  guest_email: string | null;
  from_place: string;
  to_place: string;
  travel_date: string;
  passengers: number;
  vehicle_preference: VehicleType | null;
  message: string | null;
  status: TransportRequestStatus;
  fare_estimate_min: number | null;
  fare_estimate_max: number | null;
  fare_type: FareType | null;
  decision_note: string | null;
  handled_at: string | null;
  created_at: string;
  capacity_note: string | null;
}

export interface TransportRequestForm {
  operator_id: number | null;
  guest_name: string;
  guest_phone: string;
  guest_email: string | null;
  from_place: string;
  to_place: string;
  travel_date: string;
  passengers: number;
  vehicle_preference: VehicleType | null;
  message: string | null;
}

export interface OperatorForm {
  name: string;
  driver_name: string | null;
  service_type: ServiceType;
  vehicle_type: VehicleType;
  vehicle_model: string | null;
  seats_capacity: number;
  description: string | null;
  base_destination_id: number | null;
  base_place: string;
  service_areas: string | null;
  phone: string | null;
  whatsapp: string | null;
  image_url: string | null;
  verification_status?: VerificationStatus;
  status?: string;
  owner_id?: number | null;
}

export interface FareForm {
  from_place: string;
  to_place: string;
  from_destination_id: number | null;
  to_destination_id: number | null;
  fare_min: number | null;
  fare_max: number | null;
  fare_type: FareType;
  vehicle_type: VehicleType | null;
  season_note: string | null;
  note: string | null;
  status: string;
  sort_order: number;
  operator_id?: number | null;
}

export interface OperatorFilters {
  base?: string;
  district?: string;
  vehicle_type?: string;
  service_type?: string;
  verified?: boolean;
  search?: string;
  sort?: string;
  limit?: number;
  offset?: number;
}

@Injectable({ providedIn: 'root' })
export class TransportApi {
  private http = inject(HttpClient);

  // ---------- Public directory aur fare guide ----------

  listOperators(
    filters: OperatorFilters = {},
  ): Observable<{ items: TransportOperator[]; total: number }> {
    let params = new HttpParams();
    for (const [key, value] of Object.entries(filters)) {
      if (value !== undefined && value !== null && value !== '') {
        params = params.set(key, String(value));
      }
    }
    return this.http
      .get<TransportOperator[]>(`${API_URL}/transport/operators`, {
        params,
        observe: 'response',
      })
      .pipe(
        map((res) => ({
          items: res.body ?? [],
          total: Number(res.headers.get('X-Total-Count') ?? (res.body ?? []).length),
        })),
      );
  }

  getOperator(id: number): Observable<TransportOperatorDetail> {
    return this.http.get<TransportOperatorDetail>(`${API_URL}/transport/operators/${id}`);
  }

  fareGuide(filters: {
    destination?: string;
    from_place?: string;
    to_place?: string;
    vehicle_type?: string;
    search?: string;
  } = {}): Observable<TransportFare[]> {
    let params = new HttpParams();
    for (const [key, value] of Object.entries(filters)) {
      if (value) params = params.set(key, value);
    }
    return this.http.get<TransportFare[]>(`${API_URL}/transport/fares`, { params });
  }

  createRequest(data: TransportRequestForm): Observable<TransportRequest> {
    return this.http.post<TransportRequest>(`${API_URL}/transport/requests`, data);
  }

  // ---------- Tourist account ----------

  myRequests(): Observable<TransportRequest[]> {
    return this.http.get<TransportRequest[]>(`${API_URL}/auth/me/transport-requests`);
  }

  cancelMyRequest(id: number): Observable<TransportRequest> {
    return this.http.patch<TransportRequest>(
      `${API_URL}/auth/me/transport-requests/${id}`,
      {},
    );
  }

  // ---------- Transport operator (sirf apna profile) ----------

  ownOperators(): Observable<TransportOperatorDetail[]> {
    return this.http.get<TransportOperatorDetail[]>(`${API_URL}/operator/operators`);
  }

  createOwnOperator(data: OperatorForm): Observable<TransportOperatorDetail> {
    return this.http.post<TransportOperatorDetail>(`${API_URL}/operator/operators`, data);
  }

  updateOwnOperator(id: number, data: OperatorForm): Observable<TransportOperatorDetail> {
    return this.http.put<TransportOperatorDetail>(`${API_URL}/operator/operators/${id}`, data);
  }

  deleteOwnOperator(id: number): Observable<void> {
    return this.http.delete<void>(`${API_URL}/operator/operators/${id}`);
  }

  createOwnFare(operatorId: number, data: FareForm): Observable<TransportFare> {
    return this.http.post<TransportFare>(
      `${API_URL}/operator/operators/${operatorId}/fares`,
      data,
    );
  }

  updateOwnFare(
    operatorId: number,
    fareId: number,
    data: FareForm,
  ): Observable<TransportFare> {
    return this.http.put<TransportFare>(
      `${API_URL}/operator/operators/${operatorId}/fares/${fareId}`,
      data,
    );
  }

  deleteOwnFare(operatorId: number, fareId: number): Observable<void> {
    return this.http.delete<void>(
      `${API_URL}/operator/operators/${operatorId}/fares/${fareId}`,
    );
  }

  operatorRequests(status?: TransportRequestStatus): Observable<TransportRequest[]> {
    const params: Record<string, string> = status ? { status } : {};
    return this.http.get<TransportRequest[]>(`${API_URL}/operator/transport-requests`, {
      params,
    });
  }

  operatorDecideRequest(
    id: number,
    status: 'confirmed' | 'rejected' | 'cancelled',
    note?: string,
  ): Observable<TransportRequest> {
    return this.http.patch<TransportRequest>(
      `${API_URL}/operator/transport-requests/${id}`,
      { status, note: note || null },
    );
  }

  // ---------- Admin ----------

  adminOperators(): Observable<AdminTransportOperator[]> {
    return this.http.get<AdminTransportOperator[]>(`${API_URL}/admin/transport/operators`);
  }

  adminCreateOperator(data: OperatorForm): Observable<AdminTransportOperator> {
    return this.http.post<AdminTransportOperator>(`${API_URL}/admin/transport/operators`, data);
  }

  adminUpdateOperator(id: number, data: OperatorForm): Observable<AdminTransportOperator> {
    return this.http.put<AdminTransportOperator>(
      `${API_URL}/admin/transport/operators/${id}`,
      data,
    );
  }

  adminDeleteOperator(id: number): Observable<void> {
    return this.http.delete<void>(`${API_URL}/admin/transport/operators/${id}`);
  }

  adminSetVerification(
    id: number,
    verificationStatus: VerificationStatus,
  ): Observable<AdminTransportOperator> {
    return this.http.patch<AdminTransportOperator>(
      `${API_URL}/admin/transport/operators/${id}/verification`,
      { verification_status: verificationStatus, publish: true },
    );
  }

  adminFares(): Observable<AdminTransportFare[]> {
    return this.http.get<AdminTransportFare[]>(`${API_URL}/admin/transport/fares`);
  }

  adminCreateFare(data: FareForm): Observable<AdminTransportFare> {
    return this.http.post<AdminTransportFare>(`${API_URL}/admin/transport/fares`, data);
  }

  adminUpdateFare(id: number, data: FareForm): Observable<AdminTransportFare> {
    return this.http.put<AdminTransportFare>(`${API_URL}/admin/transport/fares/${id}`, data);
  }

  adminDeleteFare(id: number): Observable<void> {
    return this.http.delete<void>(`${API_URL}/admin/transport/fares/${id}`);
  }

  adminRequests(status?: TransportRequestStatus): Observable<TransportRequest[]> {
    const params: Record<string, string> = status ? { status } : {};
    return this.http.get<TransportRequest[]>(`${API_URL}/admin/transport/requests`, {
      params,
    });
  }

  adminDecideRequest(
    id: number,
    status: 'confirmed' | 'rejected' | 'cancelled',
    note?: string,
  ): Observable<TransportRequest> {
    return this.http.patch<TransportRequest>(`${API_URL}/admin/transport/requests/${id}`, {
      status,
      note: note || null,
    });
  }
}

// Kiraya saade alfaaz mein: "Rs 6,000 – 10,000 · poori gaari".
// Kiraya maloom na ho to jhooti qeemat nahi, saaf baat.
export function fareLabel(fare: {
  fare_min: number | null;
  fare_max: number | null;
  fare_type: FareType | null;
}): string {
  const type = fare.fare_type ? ` · ${FARE_TYPE_LABELS[fare.fare_type]}` : '';
  if (fare.fare_min === null && fare.fare_max === null) {
    return 'Kiraya driver se tay karein';
  }
  const fmt = (n: number) => n.toLocaleString('en-PK');
  if (fare.fare_min !== null && fare.fare_max !== null && fare.fare_max > fare.fare_min) {
    return `Rs ${fmt(fare.fare_min)} – ${fmt(fare.fare_max)}${type}`;
  }
  const single = fare.fare_min ?? fare.fare_max!;
  return `Rs ${fmt(single)}${type}`;
}

export function operatorBase(operator: TransportOperator): string {
  const parts = [operator.base_place, operator.district?.name].filter(Boolean);
  return parts.join(' · ') || 'Hazara';
}

// WhatsApp link: number ko international shakal mein (92...) badal kar.
export function whatsappLink(number: string, text?: string): string {
  let digits = number.replace(/\D/g, '');
  if (digits.startsWith('0')) digits = `92${digits.slice(1)}`;
  const query = text ? `?text=${encodeURIComponent(text)}` : '';
  return `https://wa.me/${digits}${query}`;
}
