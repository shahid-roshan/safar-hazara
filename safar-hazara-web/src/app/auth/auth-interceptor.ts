import { HttpErrorResponse, HttpInterceptorFn } from '@angular/common/http';
import { inject } from '@angular/core';
import { Router } from '@angular/router';
import { catchError, switchMap, throwError } from 'rxjs';
import { API_URL } from '../config';
import { AuthApi } from './auth-api';

// Har API request ke saath access token lagata hai. Token khatam ho chuka
// ho (401) to refresh token se naya le kar wohi request ek dafa dobara
// bhejta hai. Refresh bhi fail ho to session saaf karke login par le jata
// hai — lekin sirf tab jab user kisi protected page par ho.
export const authInterceptor: HttpInterceptorFn = (req, next) => {
  const auth = inject(AuthApi);
  const router = inject(Router);

  const isApiRequest = req.url.startsWith(API_URL);
  const isAuthEndpoint = req.url.startsWith(`${API_URL}/auth/`);
  const token = auth.token();

  const withToken =
    isApiRequest && token
      ? req.clone({ setHeaders: { Authorization: `Bearer ${token}` } })
      : req;

  return next(withToken).pipe(
    catchError((error: HttpErrorResponse) => {
      if (error.status !== 401 || !isApiRequest || isAuthEndpoint) {
        return throwError(() => error);
      }
      return auth.refreshAccessToken().pipe(
        switchMap((newToken) => {
          if (!newToken) {
            if (router.url.startsWith('/admin') || router.url.startsWith('/account')) {
              router.navigate(['/login']);
            }
            return throwError(() => error);
          }
          return next(
            req.clone({ setHeaders: { Authorization: `Bearer ${newToken}` } }),
          );
        }),
      );
    }),
  );
};
