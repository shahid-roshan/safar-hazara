import { inject } from '@angular/core';
import { CanActivateFn, Router } from '@angular/router';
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
// Asli hifazat backend par hai; ye sirf UI ko saaf rakhta hai.
export function roleGuard(roles: Role[]): CanActivateFn {
  return () => {
    const auth = inject(AuthApi);
    const router = inject(Router);
    if (!auth.token()) {
      return router.createUrlTree(['/login']);
    }
    const user = auth.currentUser();
    if (user && roles.includes(user.role)) {
      return true;
    }
    // Profile abhi load nahi hui (page refresh) — token hai, backend
    // har request par role check karega, is liye andar jane do.
    if (!user) {
      return true;
    }
    return router.createUrlTree(['/account']);
  };
}
