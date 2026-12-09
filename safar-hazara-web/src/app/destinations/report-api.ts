import { Injectable, inject } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';
import { API_URL } from '../config';

export type RoadStatus = 'open' | 'difficult' | 'closed';

// Backend ke ReportOut se milta hua
export interface Report {
  id: number;
  status: RoadStatus;
  reporter_name: string;
  note: string | null;
  created_at: string;
}

// Backend ke ReportsOut se milta hua
export interface ReportsResponse {
  current_status: RoadStatus | 'unknown';
  reports: Report[];
}

// Jo form se backend ko jata hai (ReportIn)
export interface NewReport {
  status: RoadStatus;
  reporter_name: string;
  note: string | null;
}

@Injectable({ providedIn: 'root' })
export class ReportApi {
  private http = inject(HttpClient);

  getReports(slug: string): Observable<ReportsResponse> {
    return this.http.get<ReportsResponse>(API_URL + '/destinations/' + slug + '/reports');
  }

  createReport(slug: string, data: NewReport): Observable<Report> {
    return this.http.post<Report>(API_URL + '/destinations/' + slug + '/reports', data);
  }
}