import { Routes } from '@angular/router';
import { Destinations } from './destinations/destinations';
import { DestinationDetail } from './destinations/destination-detail/destination-detail';
import { Admin } from './admin/admin';

export const routes: Routes = [
  { path: '', component: Destinations },
  { path: 'destinations/:slug', component: DestinationDetail },
  { path: 'admin', component: Admin },
];