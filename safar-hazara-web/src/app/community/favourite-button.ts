import { Component, OnInit, computed, inject, input } from '@angular/core';
import { CommunityApi } from './community-api';
import { Icon } from '../shared/icon';

// Dil wala button: jagah ya hotel save karna. Login ho to account par,
// guest ho to isi device par — login par dono mil jate hain. Input
// signal hain taake page par jagah badle to dil bhi usi jagah ka ho.
@Component({
  imports: [Icon],
  selector: 'app-favourite-button',
  template: `
    <button
      class="fav-btn"
      type="button"
      [class.saved]="saved()"
      [attr.aria-pressed]="saved()"
      [attr.aria-label]="saved() ? 'Save ki hui jagah hatayein' : 'Jagah save karein'"
      (click)="toggle($event)"
    >
      <span><app-icon name="heart" [filled]="saved()" /></span>
      {{ saved() ? 'Save hai' : 'Save karein' }}
    </button>
  `,
  styleUrl: './community.css',
})
export class FavouriteButton implements OnInit {
  destinationId = input<number | null>(null);
  hotelId = input<number | null>(null);

  private community = inject(CommunityApi);

  saved = computed(() => {
    const destinationId = this.destinationId();
    const hotelId = this.hotelId();
    return destinationId
      ? this.community.isDestinationSaved(destinationId)
      : hotelId
        ? this.community.isHotelSaved(hotelId)
        : false;
  });

  ngOnInit() {
    this.community.ensureFavouritesLoaded();
  }

  toggle(event: Event) {
    event.preventDefault();
    event.stopPropagation();
    const destinationId = this.destinationId();
    const hotelId = this.hotelId();
    if (destinationId) this.community.toggleDestination(destinationId);
    else if (hotelId) this.community.toggleHotel(hotelId);
  }
}
