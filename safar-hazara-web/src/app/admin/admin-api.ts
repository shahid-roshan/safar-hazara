import { Injectable, inject, signal } from '@angular/core';
import { HttpClient, HttpHeaders } from '@angular/common/http';
import { Observable, tap } from 'rxjs';
import { API_URL } from '../config';

export type Approval = 'pending' | 'approved' | 'rejected';

export interface AdminReport {
  id: number;
  status: 'open' | 'difficult' | 'closed';
  reporter_name: string;
  note: string | null;
  created_at: string;
  destination_name: string;
  approval: Approval;
}

@Injectable({ providedIn: 'root' })
export class AdminApi {
  private http = inject(HttpClient);

  key = signal<string>(sessionStorage.getItem('admin_key') ?? '');

  private headers() {
    return new HttpHeaders({ 'X-Admin-Key': this.key() });
  }

  login(key: string): Observable<unknown> {
    return this.http
      .get(API_URL + '/admin/ping', { headers: new HttpHeaders({ 'X-Admin-Key': key }) })
      .pipe(
        tap(() => {
          sessionStorage.setItem('admin_key', key);
          this.key.set(key);
        }),
      );
  }

  logout() {
    sessionStorage.removeItem('admin_key');
    this.key.set('');
  }

  getReports(approval: Approval): Observable<AdminReport[]> {
    return this.http.get<AdminReport[]>(API_URL + '/admin/reports', {
      headers: this.headers(),
      params: { approval },
    });
  }

  setApproval(id: number, approval: 'approved' | 'rejected'): Observable<unknown> {
    return this.http.patch(API_URL + '/admin/reports/' + id, { approval }, { headers: this.headers() });
  }
}