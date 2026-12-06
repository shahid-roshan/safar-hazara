import { Injectable, inject, signal } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable, tap } from 'rxjs';
import { API_URL } from '../config';

const TOKEN_KEY = 'safar_admin_token';

// Admin login ka kaam: login karna, token mehfooz rakhna, logout karna.
// Token browser ke localStorage mein rehta hai; har admin request ke saath
// "Authorization: Bearer <token>" ban kar jata hai (AdminApi dekhein).
@Injectable({ providedIn: 'root' })
export class AuthApi {
  private http = inject(HttpClient);

  loggedIn = signal(!!localStorage.getItem(TOKEN_KEY));

  login(email: string, password: string): Observable<{ access_token: string }> {
    return this.http
      .post<{ access_token: string }>(`${API_URL}/auth/login`, { email, password })
      .pipe(
        tap((res) => {
          localStorage.setItem(TOKEN_KEY, res.access_token);
          this.loggedIn.set(true);
        }),
      );
  }

  token(): string | null {
    return localStorage.getItem(TOKEN_KEY);
  }

  logout() {
    localStorage.removeItem(TOKEN_KEY);
    this.loggedIn.set(false);
  }
}
