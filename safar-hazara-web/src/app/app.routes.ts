import { Routes } from '@angular/router';
import { Destinations } from './destinations/destinations';
import { DestinationDetail } from './destinations/destination-detail/destination-detail';
import { Admin } from './admin/admin';
import { Emergency } from './emergency/emergency';
import { Budget } from './budget/budget';

export const routes: Routes = [
  { path: '', component: Destinations },
  { path: 'destinations/:slug', component: DestinationDetail },
  { path: 'budget', component: Budget },
  { path: 'emergency', component: Emergency },
  { path: 'admin', component: Admin },
];