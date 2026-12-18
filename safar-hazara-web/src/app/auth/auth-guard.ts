import { inject } from '@angular/core';
import { CanActivateFn, Router } from '@angular/router';
import { catchError, map, of } from 'rxjs';
import { AuthApi, Role } from './auth-api';

// Login wala darwaza: token na ho to page khulta hi nahi, login par bhej deta hai.
export const authGuard: CanActivateFn = () => {
  const auth = inject(AuthApi);
  const router = inject(Router);
  if (auth.token()) {
    return true;
  }
  return router.createUrlTree(['/login']);
};

// Role wala darwaza: login hone ke saath sahi role bhi chahiye.
// Tourist /admin kholne ki koshish kare to apne account page par jata hai.
// Profile device par na ho (storage saaf ho gaya ho) to server se
// poochh kar faisla hota hai — andaze se andar nahi jane dete.
// Asli hifazat backend par hai; ye sirf UI ko saaf rakhta hai.
export function roleGuard(roles: Role[]): CanActivateFn {
  return () => {
    const auth = inject(AuthApi);
    const router = inject(Router);
    if (!auth.token()) {
      return router.createUrlTree(['/login']);
    }
    const user = auth.currentUser();
    if (user) {
      return roles.includes(user.role)
        ? true
        : router.createUrlTree(['/account']);
    }
    return auth.me().pipe(
      map((profile) =>
        roles.includes(profile.role)
          ? true
          : router.createUrlTree(['/account']),
      ),
      catchError(() => of(router.createUrlTree(['/login']))),
    );
  };
}
