import { Routes } from '@angular/router';
import { Destinations } from './destinations/destinations';
import { DestinationDetail } from './destinations/destination-detail/destination-detail';

export const routes: Routes = [
  { path: '', component: Destinations },
  { path: 'destinations/:slug', component: DestinationDetail },
];
