import { Component, inject, OnInit, signal, computed } from '@angular/core';
import { RouterLink } from '@angular/router';
import { DestinationApi, Destination } from './destination-api';

@Component({
  selector: 'app-destinations',
  imports: [RouterLink],
  templateUrl: './destinations.html',
  styleUrl: './destinations.css',
})
export class Destinations implements OnInit {
  private destinationApi = inject(DestinationApi);

  destinations = signal<Destination[]>([]);
  searchText = signal('');
  loading = signal(true);
  errorMessage = signal('');

  // Jab bhi destinations ya searchText badlay, yeh list khud dobara ban jati hai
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
  }

  // Hero button aur Search button isay chalate hain: neeche cards tak scroll
  scrollToList() {
    document.getElementById('destinations')?.scrollIntoView({ behavior: 'smooth' });
  }

  onSearch(event: Event) {
    const input = event.target as HTMLInputElement;
    this.searchText.set(input.value);
  }
}
