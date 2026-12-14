
import {
  Component,
  inject,
  OnInit,
  signal,
  computed,
} from '@angular/core';

import { RouterLink } from '@angular/router';
import { DestinationApi, Destination } from './destination-api';

const STATUS_LABELS: Record<string, string> = {
  open: 'Road Open',
  difficult: 'Road Difficult',
  closed: 'Road Closed',
  unknown: 'Status Unknown',
};

const PHOTO_SLUGS = [
  'naran',
  'shogran',
  'nathia-gali',
];

@Component({
  selector: 'app-destinations',
  imports: [RouterLink],
  templateUrl: './destinations.html',
  styleUrl: './destinations.css',
})
export class Destinations implements OnInit {

  private destinationApi = inject(DestinationApi);

  destinations = signal<Destination[]>([]);
  statuses = signal<Record<string, string>>({});

  searchText = signal('');
  loading = signal(true);
  errorMessage = signal('');

  filtered = computed(() => {
    const text = this.searchText()
      .trim()
      .toLowerCase();

    if (!text) {
      return this.destinations();
    }

    return this.destinations().filter((destination) => {
      const name = destination.name?.toLowerCase() ?? '';
      const description =
        destination.description?.toLowerCase() ?? '';

      return (
        name.includes(text) ||
        description.includes(text)
      );
    });
  });

  ngOnInit(): void {
    this.loadDestinations();
    this.loadRoadStatuses();
  }

  private loadDestinations(): void {
    this.loading.set(true);
    this.errorMessage.set('');

    this.destinationApi.getDestinations().subscribe({
      next: (data) => {
        this.destinations.set(data);
        this.loading.set(false);
      },

      error: (error) => {
        console.error('Destination loading failed:', error);

        this.errorMessage.set(
          'Unable to load destinations. Please try again later.'
        );

        this.loading.set(false);
      },
    });
  }

  private loadRoadStatuses(): void {
    this.destinationApi.getRoadStatuses().subscribe({
      next: (data) => {
        this.statuses.set(data);
      },

      error: (error) => {
        console.error('Road status loading failed:', error);
        this.statuses.set({});
      },
    });
  }

  onSearch(event: Event): void {
    const input = event.target as HTMLInputElement;
    this.searchText.set(input.value);
  }

  statusOf(slug: string): string {
    return this.statuses()[slug] ?? 'unknown';
  }

  labelOf(slug: string): string {
    const status = this.statusOf(slug);

    return STATUS_LABELS[status] ?? 'Status Unknown';
  }

  photoOf(destination: Destination): string | null {
    if (destination.image_url) {
      return destination.image_url;
    }

    if (PHOTO_SLUGS.includes(destination.slug)) {
      return `/images/${destination.slug}.jpg`;
    }

    return null;
  }
}
