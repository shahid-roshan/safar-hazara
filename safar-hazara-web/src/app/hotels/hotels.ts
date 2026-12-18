import { Component, OnDestroy, OnInit, computed, inject, signal } from '@angular/core';
import { DecimalPipe } from '@angular/common';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { AuthApi } from '../auth/auth-api';
import { Destination, DestinationApi } from '../destinations/destination-api';
import {
  HOTEL_TYPE_LABELS,
  Hotel,
  HotelApi,
  HotelType,
  hotelImage,
  hotelLocation,
} from './hotel-api';
import { Icon } from '../shared/icon';
import { NotificationBell } from '../community/notification-bell';
import { ratingLabel } from '../community/community-api';

// Hotels directory: search, jagah/district/type/qeemat ke filters aur
// verified badge. Qeematein indicative hain — card par saaf likha hai.

@Component({
  selector: 'app-hotels',
  imports: [Icon, RouterLink, DecimalPipe, NotificationBell],
  templateUrl: './hotels.html',
  styleUrls: ['./hotels-shared.css', './hotels.css'],
})
export class Hotels implements OnInit, OnDestroy {
  private hotelApi = inject(HotelApi);
  private destinationApi = inject(DestinationApi);
  private auth = inject(AuthApi);
  private route = inject(ActivatedRoute);

  currentUser = this.auth.currentUser;
  hotels = signal<Hotel[]>([]);
  total = signal(0);
  destinations = signal<Destination[]>([]);
  loading = signal(true);
  errorMessage = signal('');

  search = signal('');
  destination = signal('');
  district = signal('');
  hotelType = signal('');
  verifiedOnly = signal(false);
  maxPrice = signal('');
  sort = signal('recommended');

  typeOptions = Object.entries(HOTEL_TYPE_LABELS).map(([value, label]) => ({
    value: value as HotelType,
    label,
  }));

  districts = computed(() => {
    const seen = new Map<string, string>();
    for (const place of this.destinations()) {
      if (place.district) seen.set(place.district.slug, place.district.name);
    }
    return [...seen.entries()].map(([slug, name]) => ({ slug, name }));
  });

  private destinationImages = computed(() => {
    const map = new Map<number, string>();
    for (const place of this.destinations()) {
      if (place.image_url) map.set(place.id, place.image_url);
    }
    return map;
  });

  ngOnInit() {
    // Homepage ya destination page se aayein to jagah pehle se chuni ho.
    const destination = this.route.snapshot.queryParamMap.get('destination');
    if (destination) this.destination.set(destination);
    this.destinationApi.getDestinations().subscribe({
      next: (d) => this.destinations.set(d),
      error: () => undefined,
    });
    this.load();
  }

  private loadSequence = 0;

  ngOnDestroy() {
    if (this.searchTimer) clearTimeout(this.searchTimer);
  }

  load() {
    const sequence = ++this.loadSequence;
    this.loading.set(true);
    this.errorMessage.set('');
    this.hotelApi
      .listHotels({
        destination: this.destination() || undefined,
        district: this.district() || undefined,
        hotel_type: this.hotelType() || undefined,
        verified: this.verifiedOnly() ? true : undefined,
        max_price: this.maxPrice() ? Number(this.maxPrice()) : undefined,
        search: this.search().trim() || undefined,
        sort: this.sort(),
        limit: 60,
      })
      .subscribe({
        next: (res) => {
          if (sequence !== this.loadSequence) return;
          this.hotels.set(res.items);
          this.total.set(res.total);
          this.loading.set(false);
        },
        error: () => {
          if (sequence !== this.loadSequence) return;
          this.loading.set(false);
          this.errorMessage.set('Hotels could not be loaded. The server could not be reached.');
        },
      });
  }

  private searchTimer: ReturnType<typeof setTimeout> | null = null;

  onSearch(event: Event) {
    this.search.set((event.target as HTMLInputElement).value);
    if (this.searchTimer) clearTimeout(this.searchTimer);
    this.searchTimer = setTimeout(() => this.load(), 350);
  }

  onDestination(event: Event) {
    this.destination.set((event.target as HTMLSelectElement).value);
    this.load();
  }

  onDistrict(event: Event) {
    this.district.set((event.target as HTMLSelectElement).value);
    this.load();
  }

  onType(event: Event) {
    this.hotelType.set((event.target as HTMLSelectElement).value);
    this.load();
  }

  onVerified(event: Event) {
    this.verifiedOnly.set((event.target as HTMLInputElement).checked);
    this.load();
  }

  onMaxPrice(event: Event) {
    this.maxPrice.set((event.target as HTMLSelectElement).value);
    this.load();
  }

  onSort(event: Event) {
    this.sort.set((event.target as HTMLSelectElement).value);
    this.load();
  }

  clearFilters() {
    this.search.set('');
    this.destination.set('');
    this.district.set('');
    this.hotelType.set('');
    this.verifiedOnly.set(false);
    this.maxPrice.set('');
    this.sort.set('recommended');
    this.load();
  }

  imageFor(hotel: Hotel): string {
    return hotelImage(hotel, this.destinationImages());
  }

  locationFor(hotel: Hotel): string {
    return hotelLocation(hotel);
  }

  ratingFor(hotel: Hotel): string {
    return ratingLabel(hotel.rating_average, hotel.rating_count);
  }

  typeLabel(hotel: Hotel): string {
    return HOTEL_TYPE_LABELS[hotel.hotel_type] ?? 'Hotel';
  }

  servicesList(hotel: Hotel): string[] {
    return (hotel.services ?? '')
      .split(',')
      .map((s) => s.trim())
      .filter(Boolean)
      .slice(0, 4);
  }
}
