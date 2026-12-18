import { Injectable, inject } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';
import { API_URL } from '../config';

export type ReportStatus = 'open' | 'difficult' | 'closed';
export type CurrentStatus = ReportStatus | 'unknown';

// Backend ke ReportOut se milta hua
export interface Report {
  id: number;
  status: ReportStatus;
  reporter_name: string;
  note: string | null;
  created_at: string;
}

// Backend ke ReportsOut se milta hua
export interface ReportsResponse {
  current_status: CurrentStatus;
  reports: Report[];
}

// Backend ke ReportIn se milta hua (jo form bhejta hai)
export interface NewReport {
  status: ReportStatus;
  reporter_name: string;
  note: string | null;
}

@Injectable({ providedIn: 'root' })
export class ReportApi {
  private http = inject(HttpClient);

  getReports(slug: string): Observable<ReportsResponse> {
    return this.http.get<ReportsResponse>(`${API_URL}/destinations/${encodeURIComponent(slug)}/reports`);
  }

  addReport(slug: string, report: NewReport): Observable<Report> {
    return this.http.post<Report>(`${API_URL}/destinations/${encodeURIComponent(slug)}/reports`, report);
  }
}
