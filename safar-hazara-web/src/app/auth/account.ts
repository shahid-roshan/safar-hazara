import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { DatePipe, DecimalPipe } from '@angular/common';
import { Router, RouterLink } from '@angular/router';
import { AuthApi, ROLE_LABELS } from './auth-api';
import {
  BOOKING_STATUS_LABELS,
  BookingRequest,
  BookingStatus,
  HotelApi,
} from '../hotels/hotel-api';
import { PlannerApi, SavedTrip } from '../planner/planner-api';
import {
  TRANSPORT_STATUS_LABELS,
  TransportApi,
  TransportRequest,
  TransportRequestStatus,
  fareLabel,
} from '../transport/transport-api';
import {
  AppNotification,
  CommunityApi,
  Favourite,
  Review,
} from '../community/community-api';
import { NotificationBell } from '../community/notification-bell';
import { Icon, starStates } from '../shared/icon';
import { apiErrorMessage } from '../shared/error-message';

// Tourist aur baaki ghair-admin roles ka apna page: profile, role,
// meri booking requests (Module 4) aur transport requests (Module 5)
// un ki halat ke saath.
@Component({
  selector: 'app-account',
  imports: [Icon, RouterLink, DatePipe, DecimalPipe, NotificationBell],
  templateUrl: './account.html',
  styleUrl: './auth.css',
})
export class Account implements OnInit {
  private auth = inject(AuthApi);
  private hotelApi = inject(HotelApi);
  private transportApi = inject(TransportApi);
  private plannerApi = inject(PlannerApi);
  private router = inject(Router);
  private community = inject(CommunityApi);

  user = this.auth.currentUser;
  roleLabel = computed(() => {
    const user = this.user();
    return user ? ROLE_LABELS[user.role] : '';
  });
  initials = computed(() => {
    const name = this.user()?.name?.trim() ?? '';
    if (!name) return 'SH';
    return name
      .split(/\s+/)
      .slice(0, 2)
      .map((part) => part[0]?.toUpperCase() ?? '')
      .join('');
  });
  isAdmin = computed(() => this.auth.isAdminRole());
  isHotelOwner = computed(() => this.user()?.role === 'hotel_owner');
  isTransportOperator = computed(() => this.user()?.role === 'transport_operator');

  bookings = signal<BookingRequest[]>([]);
  bookingsLoading = signal(true);
  bookingsError = signal('');
  cancelling = signal<number | null>(null);

  transportRequests = signal<TransportRequest[]>([]);
  transportLoading = signal(true);
  transportError = signal('');
  cancellingTransport = signal<number | null>(null);

  trips = signal<SavedTrip[]>([]);
  tripsLoading = signal(true);
  tripsError = signal('');
  deletingTrip = signal<number | null>(null);

  // Module 8: save ki jagahen, khabrein aur mere reviews.
  favourites = signal<Favourite[]>([]);
  favouritesLoading = signal(true);
  notifications = signal<AppNotification[]>([]);
  myReviews = signal<Review[]>([]);
  communityError = signal('');

  ngOnInit() {
    this.loadBookings();
    this.loadTransportRequests();
    this.loadTrips();
    this.loadCommunity();
  }

  loadCommunity() {
    this.favouritesLoading.set(true);
    this.community.myFavourites().subscribe({
      next: (rows) => {
        this.favourites.set(rows);
        this.favouritesLoading.set(false);
      },
      error: () => {
        this.favouritesLoading.set(false);
        this.communityError.set('Save ki jagahen load nahi hueen.');
      },
    });
    this.community.notifications(5).subscribe({
      next: (res) => this.notifications.set(res.notifications),
      error: () => this.communityError.set('Khabrein load nahi hueen.'),
    });
    this.community.myReviews().subscribe({
      next: (rows) => this.myReviews.set(rows),
      error: () => this.communityError.set('Reviews load nahi hue.'),
    });
  }

  removeFavourite(fav: Favourite) {
    if (fav.destination_id) this.community.toggleDestination(fav.destination_id);
    else if (fav.hotel_id) this.community.toggleHotel(fav.hotel_id);
    this.favourites.update((rows) => rows.filter((row) => row.id !== fav.id));
  }

  reviewStatusLabel(review: Review): string {
    return review.status === 'approved'
      ? 'Publish hai'
      : review.status === 'pending'
        ? 'Moderator ki nazar mein'
        : 'Publish nahi hua';
  }

  stars(rating: number): boolean[] {
    return starStates(rating);
  }

  loadTrips() {
    this.tripsLoading.set(true);
    this.plannerApi.myTrips().subscribe({
      next: (t) => {
        this.trips.set(t);
        this.tripsLoading.set(false);
      },
      error: () => {
        this.tripsLoading.set(false);
        this.tripsError.set('Trip plans load nahi hue.');
      },
    });
  }

  deleteTrip(trip: SavedTrip) {
    if (!confirm(`"${trip.title}" wala plan delete karein?`)) return;
    this.deletingTrip.set(trip.id);
    this.plannerApi.deleteTrip(trip.id).subscribe({
      next: () => {
        this.deletingTrip.set(null);
        this.loadTrips();
      },
      error: (e) => {
        this.deletingTrip.set(null);
        this.tripsError.set(apiErrorMessage(e, 'Plan delete nahi hua.'));
      },
    });
  }

  loadBookings() {
    this.bookingsLoading.set(true);
    this.hotelApi.myBookingRequests().subscribe({
      next: (b) => {
        this.bookings.set(b);
        this.bookingsLoading.set(false);
      },
      error: () => {
        this.bookingsLoading.set(false);
        this.bookingsError.set('Booking requests load nahi hueen.');
      },
    });
  }

  statusLabel(status: BookingStatus): string {
    return BOOKING_STATUS_LABELS[status];
  }

  cancelBooking(booking: BookingRequest) {
    if (!confirm(`${booking.hotel_name} ki booking request cancel karein?`)) return;
    this.cancelling.set(booking.id);
    this.hotelApi.cancelMyBookingRequest(booking.id).subscribe({
      next: () => {
        this.cancelling.set(null);
        this.loadBookings();
      },
      error: (e) => {
        this.cancelling.set(null);
        this.bookingsError.set(apiErrorMessage(e, 'Cancel nahi hua.'));
      },
    });
  }

  loadTransportRequests() {
    this.transportLoading.set(true);
    this.transportApi.myRequests().subscribe({
      next: (r) => {
        this.transportRequests.set(r);
        this.transportLoading.set(false);
      },
      error: () => {
        this.transportLoading.set(false);
        this.transportError.set('Transport requests load nahi hueen.');
      },
    });
  }

  transportStatusLabel(status: TransportRequestStatus): string {
    return TRANSPORT_STATUS_LABELS[status];
  }

  estimateLabel(req: TransportRequest): string {
    return fareLabel({
      fare_min: req.fare_estimate_min,
      fare_max: req.fare_estimate_max,
      fare_type: req.fare_type,
    });
  }

  cancelTransportRequest(req: TransportRequest) {
    if (!confirm(`${req.from_place} se ${req.to_place} ki transport request cancel karein?`)) return;
    this.cancellingTransport.set(req.id);
    this.transportApi.cancelMyRequest(req.id).subscribe({
      next: () => {
        this.cancellingTransport.set(null);
        this.loadTransportRequests();
      },
      error: (e) => {
        this.cancellingTransport.set(null);
        this.transportError.set(apiErrorMessage(e, 'Cancel nahi hua.'));
      },
    });
  }

  logout() {
    this.auth.logout();
    this.router.navigate(['/']);
  }
}
