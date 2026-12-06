import { inject } from '@angular/core';
import { CanActivateFn, Router } from '@angular/router';
import { AuthApi } from './auth-api';

// /admin ka darwaza: token na ho to dashboard khulta hi nahi, login par bhej deta hai.
export const authGuard: CanActivateFn = () => {
  const auth = inject(AuthApi);
  const router = inject(Router);
  if (auth.token()) {
    return true;
  }
  return router.createUrlTree(['/login']);
};
