import { Routes } from '@angular/router';
import { Destinations } from './destinations/destinations';
import { DestinationDetail } from './destinations/destination-detail/destination-detail';
import { Login } from './auth/login';
import { Admin } from './admin/admin';
import { authGuard } from './auth/auth-guard';
import { NotFound } from './not-found/not-found';

export const routes: Routes = [
  { path: '', component: Destinations },
  { path: 'destinations/:slug', component: DestinationDetail },
  { path: 'login', component: Login },
  { path: 'admin', component: Admin, canActivate: [authGuard] },
  { path: '**', component: NotFound },
];
