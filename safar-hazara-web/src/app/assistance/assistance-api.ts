import { Injectable, inject } from '@angular/core';
import { HttpClient, HttpParams } from '@angular/common/http';
import { Observable } from 'rxjs';
import { API_URL } from '../config';
import { PlaceRef } from '../destinations/destination-api';
import { IconName } from '../shared/icon';

// Manual advisories aur emergency directory (Module 6).
// Advisory admin/moderator haath se publish karta hai — platform par
// koi farzi "live weather" nahi hai. Jo elaan hai wohi hai, source
// aur muddat ke saath; muddat khatam ho to woh khud hat jata hai.
// Emergency directory mein sirf tasdeeq shuda number aate hain.

export type AdvisoryType = 'weather' | 'road' | 'official' | 'safety' | 'event';
export type Severity = 'info' | 'caution' | 'warning' | 'danger';
export type AdvisoryStatus = 'draft' | 'published' | 'archived';

export const ADVISORY_TYPE_LABELS: Record<AdvisoryType, string> = {
  weather: 'Weather',
  road: 'Road',
  official: 'Official announcement',
  safety: 'Safety',
  event: 'Event',
};

export const ADVISORY_TYPE_ICONS: Record<AdvisoryType, IconName> = {
  weather: 'weather',
  road: 'road',
  official: 'megaphone',
  safety: 'shield',
  event: 'flag',
};

export const SEVERITY_LABELS: Record<Severity, string> = {
  info: 'Information',
  caution: 'Caution',
  warning: 'Warning',
  danger: 'Danger',
};

export interface Advisory {
  id: number;
  title: string;
  body: string;
  advisory_type: AdvisoryType;
  severity: Severity;
  district: PlaceRef | null;
  destination: PlaceRef | null;
  scope_label: string;
  source: string | null;
  starts_at: string;
  ends_at: string | null;
  status: AdvisoryStatus;
  is_active: boolean;
  published_at: string | null;
  created_at: string;
  updated_at: string | null;
}

export interface AdvisoryForm {
  title: string;
  body: string;
  advisory_type: AdvisoryType;
  severity: Severity;
  district_id: number | null;
  destination_id: number | null;
  source: string | null;
  starts_at: string | null;
  ends_at: string | null;
  status: AdvisoryStatus;
}

export type EmergencyCategory =
  | 'rescue'
  | 'police'
  | 'tourist_police'
  | 'helpline'
  | 'hospital'
  | 'mechanic'
  | 'petrol'
  | 'tourism_office'
  | 'other';

export const EMERGENCY_CATEGORY_LABELS: Record<EmergencyCategory, string> = {
  rescue: 'Rescue',
  police: 'Police',
  tourist_police: 'Tourist Police',
  helpline: 'Helplines',
  hospital: 'Hospitals',
  mechanic: 'Mechanics',
  petrol: 'Petrol Pumps',
  tourism_office: 'Tourism Offices',
  other: 'Other',
};

export const EMERGENCY_CATEGORY_ICONS: Record<EmergencyCategory, IconName> = {
  rescue: 'ambulance',
  police: 'police',
  tourist_police: 'compass',
  helpline: 'phone',
  hospital: 'hospital',
  mechanic: 'wrench',
  petrol: 'fuel',
  tourism_office: 'building',
  other: 'pin',
};

export interface EmergencyContact {
  id: number;
  category: EmergencyCategory;
  name: string;
  phone: string;
  whatsapp: string | null;
  district: PlaceRef | null;
  destination: PlaceRef | null;
  scope_label: string;
  address: string | null;
  notes: string | null;
  is_24h: boolean;
  sort_order: number;
  status: 'published' | 'draft';
}

export interface EmergencyGroup {
  category: EmergencyCategory;
  contacts: EmergencyContact[];
}

export interface EmergencyContactForm {
  category: EmergencyCategory;
  name: string;
  phone: string;
  whatsapp: string | null;
  district_id: number | null;
  destination_id: number | null;
  address: string | null;
  notes: string | null;
  is_24h: boolean;
  sort_order: number;
  status: 'published' | 'draft';
}

// Muddat saade alfaaz mein: "15 Dec, 9:00 AM tak" ya "aglay elaan tak".
export function validityLabel(advisory: Advisory): string {
  if (!advisory.ends_at) return 'In effect until further notice';
  const ends = new Date(advisory.ends_at);
  const text = ends.toLocaleString('en-GB', {
    day: 'numeric',
    month: 'short',
    hour: 'numeric',
    minute: '2-digit',
  });
  return `In effect until ${text}`;
}

export function publishedLabel(advisory: Advisory): string {
  const when = advisory.published_at ?? advisory.created_at;
  return new Date(when).toLocaleString('en-GB', {
    day: 'numeric',
    month: 'short',
    hour: 'numeric',
    minute: '2-digit',
  });
}

@Injectable({ providedIn: 'root' })
export class AssistanceApi {
  private http = inject(HttpClient);

  // ---------- Public ----------

  advisories(filters: {
    type?: AdvisoryType;
    severity?: Severity;
    districtId?: number;
    destinationId?: number;
  } = {}): Observable<Advisory[]> {
    let params = new HttpParams();
    if (filters.type) params = params.set('type', filters.type);
    if (filters.severity) params = params.set('severity', filters.severity);
    if (filters.districtId) params = params.set('district_id', filters.districtId);
    if (filters.destinationId) {
      params = params.set('destination_id', filters.destinationId);
    }
    return this.http.get<Advisory[]>(`${API_URL}/advisories`, { params });
  }

  emergencyContacts(filters: {
    category?: EmergencyCategory;
    districtId?: number;
    destinationId?: number;
    q?: string;
  } = {}): Observable<EmergencyContact[]> {
    let params = new HttpParams();
    if (filters.category) params = params.set('category', filters.category);
    if (filters.districtId) params = params.set('district_id', filters.districtId);
    if (filters.destinationId) {
      params = params.set('destination_id', filters.destinationId);
    }
    if (filters.q) params = params.set('q', filters.q);
    return this.http.get<EmergencyContact[]>(`${API_URL}/emergency-contacts`, {
      params,
    });
  }

  emergencyGroups(filters: {
    districtId?: number;
    destinationId?: number;
    q?: string;
  } = {}): Observable<EmergencyGroup[]> {
    let params = new HttpParams().set('grouped', 'true');
    if (filters.districtId) params = params.set('district_id', filters.districtId);
    if (filters.destinationId) {
      params = params.set('destination_id', filters.destinationId);
    }
    if (filters.q) params = params.set('q', filters.q);
    return this.http.get<EmergencyGroup[]>(`${API_URL}/emergency-contacts`, {
      params,
    });
  }

  // ---------- Admin / moderator ----------

  adminAdvisories(status?: AdvisoryStatus): Observable<Advisory[]> {
    let params = new HttpParams();
    if (status) params = params.set('status', status);
    return this.http.get<Advisory[]>(`${API_URL}/admin/advisories`, { params });
  }

  createAdvisory(form: AdvisoryForm): Observable<Advisory> {
    return this.http.post<Advisory>(`${API_URL}/admin/advisories`, form);
  }

  updateAdvisory(id: number, form: AdvisoryForm): Observable<Advisory> {
    return this.http.put<Advisory>(`${API_URL}/admin/advisories/${id}`, form);
  }

  publishAdvisory(id: number): Observable<Advisory> {
    return this.http.patch<Advisory>(`${API_URL}/admin/advisories/${id}/publish`, {});
  }

  archiveAdvisory(id: number): Observable<Advisory> {
    return this.http.patch<Advisory>(`${API_URL}/admin/advisories/${id}/archive`, {});
  }

  deleteAdvisory(id: number): Observable<void> {
    return this.http.delete<void>(`${API_URL}/admin/advisories/${id}`);
  }

  adminEmergencyContacts(): Observable<EmergencyContact[]> {
    return this.http.get<EmergencyContact[]>(`${API_URL}/admin/emergency-contacts`);
  }

  createEmergencyContact(form: EmergencyContactForm): Observable<EmergencyContact> {
    return this.http.post<EmergencyContact>(
      `${API_URL}/admin/emergency-contacts`,
      form,
    );
  }

  updateEmergencyContact(
    id: number,
    form: EmergencyContactForm,
  ): Observable<EmergencyContact> {
    return this.http.put<EmergencyContact>(
      `${API_URL}/admin/emergency-contacts/${id}`,
      form,
    );
  }

  deleteEmergencyContact(id: number): Observable<void> {
    return this.http.delete<void>(`${API_URL}/admin/emergency-contacts/${id}`);
  }
}
