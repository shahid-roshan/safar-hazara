import { Component, inject, OnInit, signal, computed } from '@angular/core';
import { RouterLink } from '@angular/router';
import { DestinationApi, Destination } from './destination-api';

const STATUS_LABELS: Record<string, string> = {
  open: 'Road Open',
  difficult: 'Road Difficult',
  closed: 'Road Closed',
  unknown: 'Status Unknown',
};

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

  // Search likhne par yeh list khud dobara ban jati hai
  filtered = computed(() => {
    const text = this.searchText().toLowerCase();
    return this.destinations().filter((d) => d.name.toLowerCase().includes(text));
  });

  ngOnInit() {
    this.destinationApi.getDestinations().subscribe({
      next: (data) => {
        this.destinations.set(data);
        this.loading.set(false);
      },
      error: () => {
        this.errorMessage.set('Server se data nahi aaya. Backend chal raha hai?');
        this.loading.set(false);
      },
    });
    // Status na aaye to badge "unknown" dikhayega, page phir bhi chalega
    this.destinationApi.getRoadStatuses().subscribe({
      next: (data) => this.statuses.set(data),
      error: () => this.statuses.set({}),
    });
  }

  onSearch(event: Event) {
    this.searchText.set((event.target as HTMLInputElement).value);
  }

  statusOf(slug: string): string {
    return this.statuses()[slug] ?? 'unknown';
  }

  labelOf(slug: string): string {
    return STATUS_LABELS[this.statusOf(slug)];
  }
}