import { Routes } from '@angular/router';
import { authGuard, roleGuard } from './auth/auth-guard';
import { ADMIN_ROLES, MANAGER_ROLES } from './auth/auth-api';

export const routes: Routes = [
  {
    path: '',
    loadComponent: () => import('./home/home').then((m) => m.Home),
  },
  {
    path: 'destinations',
    loadComponent: () =>
      import('./destinations/destinations').then((m) => m.Destinations),
  },
  {
    path: 'destinations/:slug',
    loadComponent: () =>
      import('./destinations/destination-detail/destination-detail').then(
        (m) => m.DestinationDetail,
      ),
  },
  {
    path: 'hotels',
    loadComponent: () => import('./hotels/hotels').then((m) => m.Hotels),
  },
  {
    path: 'hotels/:id',
    loadComponent: () =>
      import('./hotels/hotel-detail').then((m) => m.HotelDetailPage),
  },
  {
    path: 'transport',
    loadComponent: () => import('./transport/transport').then((m) => m.Transport),
  },
  {
    path: 'transport/:id',
    loadComponent: () =>
      import('./transport/operator-detail').then((m) => m.OperatorDetail),
  },
  {
    // Transport operator ka panel: sirf apna profile aur requests.
    path: 'operator',
    canActivate: [roleGuard(['transport_operator'])],
    loadComponent: () =>
      import('./transport/operator-panel').then((m) => m.OperatorPanel),
  },
  {
    // Hotel owner ka panel: sirf apne hotels aur requests.
    path: 'owner',
    canActivate: [roleGuard(['hotel_owner'])],
    loadComponent: () =>
      import('./hotels/owner-hotels').then((m) => m.OwnerHotels),
  },
  {
    path: 'advisories',
    loadComponent: () =>
      import('./assistance/advisories').then((m) => m.Advisories),
  },
  {
    path: 'emergency',
    loadComponent: () =>
      import('./assistance/emergency').then((m) => m.Emergency),
  },
  {
    path: 'road-status',
    loadComponent: () =>
      import('./roads/road-status').then((m) => m.RoadStatus),
  },
  {
    // Interactive map (Module 13): destinations, hotels, road status,
    // emergency — chaar layers ek page par.
    path: 'map',
    loadComponent: () => import('./map/map').then((m) => m.MapPage),
  },
  {
    // App ke andar ki khabrein (Module 16).
    path: 'notifications',
    canActivate: [authGuard],
    loadComponent: () =>
      import('./notifications/notifications').then((m) => m.Notifications),
  },
  {
    // Manual trip planner (Module 7) — flagship page.
    path: 'planner',
    loadComponent: () => import('./planner/planner').then((m) => m.Planner),
  },
  {
    // Share link wala plan, sirf parhne ke liye.
    path: 'planner/shared/:token',
    loadComponent: () => import('./planner/planner').then((m) => m.Planner),
  },
  {
    path: 'login',
    loadComponent: () => import('./auth/login').then((m) => m.Login),
  },
  {
    path: 'register',
    loadComponent: () => import('./auth/register').then((m) => m.Register),
  },
  {
    path: 'account',
    canActivate: [authGuard],
    loadComponent: () => import('./auth/account').then((m) => m.Account),
  },
  {
    // Dashboard: super admin, regional admin aur moderator.
    path: 'admin',
    canActivate: [roleGuard(ADMIN_ROLES)],
    loadComponent: () =>
      import('./admin-dashboard/admin-dashboard').then((m) => m.AdminDashboard),
  },
  {
    // Destinations/hotels manage karna: sirf super aur regional admin.
    path: 'admin/manage',
    canActivate: [roleGuard(MANAGER_ROLES)],
    loadComponent: () => import('./admin/admin').then((m) => m.Admin),
  },
  {
    path: '**',
    loadComponent: () =>
      import('./not-found/not-found').then((m) => m.NotFound),
  },
];
