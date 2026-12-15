import { Component, Input, OnInit, computed, inject } from '@angular/core';
import { CommunityApi } from './community-api';

// Dil wala button: jagah ya hotel save karna. Login ho to account par,
// guest ho to isi device par — login par dono mil jate hain.
@Component({
  selector: 'app-favourite-button',
  template: `
    <button
      class="fav-btn"
      type="button"
      [class.saved]="saved()"
      [attr.aria-label]="saved() ? 'Save ki hui jagah hatayein' : 'Jagah save karein'"
      (click)="toggle($event)"
    >
      <span>{{ saved() ? '♥' : '♡' }}</span>
      {{ saved() ? 'Save hai' : 'Save karein' }}
    </button>
  `,
  styleUrl: './community.css',
})
export class FavouriteButton implements OnInit {
  @Input() destinationId: number | null = null;
  @Input() hotelId: number | null = null;

  private community = inject(CommunityApi);

  saved = computed(() =>
    this.destinationId
      ? this.community.isDestinationSaved(this.destinationId)
      : this.hotelId
        ? this.community.isHotelSaved(this.hotelId)
        : false,
  );

  ngOnInit() {
    this.community.ensureFavouritesLoaded();
  }

  toggle(event: Event) {
    event.preventDefault();
    event.stopPropagation();
    if (this.destinationId) this.community.toggleDestination(this.destinationId);
    else if (this.hotelId) this.community.toggleHotel(this.hotelId);
  }
}
