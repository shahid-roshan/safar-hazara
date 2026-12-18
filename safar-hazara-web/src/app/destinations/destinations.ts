import { Component, inject, OnInit, signal, computed } from '@angular/core';
import { RouterLink } from '@angular/router';
import { DestinationApi, Destination } from './destination-api';
import { AuthApi } from '../auth/auth-api';
import { CommunityApi, ratingLabel } from '../community/community-api';
import { FavouriteButton } from '../community/favourite-button';
import { NotificationBell } from '../community/notification-bell';
import { Icon } from '../shared/icon';

// Saari jagahon ki list — homepage wale final design mein. Search,
// district filter aur asal review rating ke saath.
@Component({
  selector: 'app-destinations',
  imports: [Icon, RouterLink, FavouriteButton, NotificationBell],
  templateUrl: './destinations.html',
  styleUrl: './destinations.css',
})
export class Destinations implements OnInit {
  private destinationApi = inject(DestinationApi);
  private auth = inject(AuthApi);
  private community = inject(CommunityApi);

  currentUser = this.auth.currentUser;
  destinations = signal<Destination[]>([]);
  searchText = signal('');
  activeDistrict = signal('all');
  loading = signal(true);
  errorMessage = signal('');

  districts = computed(() => {
    const seen = new Map<string, string>();
    for (const d of this.destinations()) {
      if (d.district) seen.set(d.district.slug, d.district.name);
    }
    return [...seen.entries()].map(([slug, name]) => ({ slug, name }));
  });

  filtered = computed(() => {
    const text = this.searchText().trim().toLowerCase();
    const district = this.activeDistrict();
    return this.destinations().filter((d) => {
      const matchesText =
        !text ||
        d.name.toLowerCase().includes(text) ||
        (d.district?.name.toLowerCase().includes(text) ?? false);
      const matchesDistrict = district === 'all' || d.district?.slug === district;
      return matchesText && matchesDistrict;
    });
  });

  ngOnInit() {
    this.community.ensureFavouritesLoaded();
    this.destinationApi.getDestinations().subscribe({
      next: (data) => {
        this.destinations.set(data);
        this.loading.set(false);
      },
      error: () => {
        this.errorMessage.set(
          'Places could not be loaded right now. Please try again in a little while.',
        );
        this.loading.set(false);
      },
    });
  }

  onSearch(event: Event) {
    this.searchText.set((event.target as HTMLInputElement).value);
  }

  ratingFor(d: Destination): string {
    return ratingLabel(d.rating_average, d.rating_count);
  }

  metaFor(d: Destination): string {
    const parts: string[] = [];
    if (d.district) parts.push(`District ${d.district.name}`);
    if (d.altitude_m) parts.push(`${d.altitude_m.toLocaleString('en-US')} m`);
    if (d.best_season && d.best_season.length <= 24) parts.push(d.best_season);
    return parts.join(' · ') || 'Hazara Division';
  }
}
