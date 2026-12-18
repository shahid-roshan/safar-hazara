import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { DatePipe, DecimalPipe } from '@angular/common';
import { FormControl, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';
import { Router, RouterLink } from '@angular/router';
import { AuthApi } from '../auth/auth-api';
import { Destination, DestinationApi } from '../destinations/destination-api';
import {
  BOOKING_STATUS_LABELS,
  BookingRequest,
  BookingStatus,
  HOTEL_TYPE_LABELS,
  HotelApi,
  HotelDetail,
  HotelForm,
  HotelRoom,
  HotelType,
  RoomForm,
} from './hotel-api';
import { Icon } from '../shared/icon';
import { apiErrorMessage } from '../shared/error-message';

// Hotel owner ka panel: sirf apne hotels, un ke kamray aur un par aayi
// booking requests. Dusre owner ka data yahan nazar hi nahi aata —
// backend har request par ownership check karta hai.
@Component({
  selector: 'app-owner-hotels',
  imports: [Icon, RouterLink, DecimalPipe, DatePipe, ReactiveFormsModule],
  templateUrl: './owner-hotels.html',
  styleUrls: ['./hotels-shared.css', './owner-hotels.css'],
})
export class OwnerHotels implements OnInit {
  private hotelApi = inject(HotelApi);
  private destinationApi = inject(DestinationApi);
  private auth = inject(AuthApi);
  private router = inject(Router);

  currentUser = this.auth.currentUser;
  hotels = signal<HotelDetail[]>([]);
  destinations = signal<Destination[]>([]);
  bookings = signal<BookingRequest[]>([]);
  bookingFilter = signal<BookingStatus | ''>('');
  loading = signal(true);
  errorMessage = signal('');
  notice = signal('');

  editingHotel = signal<number | null>(null);
  showHotelForm = signal(false);
  savingHotel = signal(false);
  roomHotelId = signal<number | null>(null);
  editingRoom = signal<number | null>(null);
  savingRoom = signal(false);
  deciding = signal<number | null>(null);

  typeOptions = Object.entries(HOTEL_TYPE_LABELS).map(([value, label]) => ({
    value: value as HotelType,
    label,
  }));

  pendingCount = computed(() => this.bookings().filter((b) => b.status === 'pending').length);

  hotelForm = new FormGroup({
    destination_id: new FormControl<number | null>(null, Validators.required),
    name: new FormControl('', { nonNullable: true, validators: [Validators.required, Validators.minLength(2)] }),
    hotel_type: new FormControl<HotelType>('hotel', { nonNullable: true }),
    description: new FormControl('', { nonNullable: true }),
    price_min: new FormControl<number | null>(null, [Validators.required, Validators.min(0)]),
    price_max: new FormControl<number | null>(null, [Validators.required, Validators.min(0)]),
    services: new FormControl('', { nonNullable: true }),
    phone: new FormControl('', { nonNullable: true }),
    whatsapp: new FormControl('', { nonNullable: true }),
    address: new FormControl('', { nonNullable: true }),
    check_in_time: new FormControl('', { nonNullable: true }),
    check_out_time: new FormControl('', { nonNullable: true }),
    family_policy: new FormControl('', { nonNullable: true }),
    cancellation_policy: new FormControl('', { nonNullable: true }),
  });

  roomForm = new FormGroup({
    name: new FormControl('', { nonNullable: true, validators: [Validators.required, Validators.minLength(2)] }),
    capacity_adults: new FormControl(2, { nonNullable: true, validators: [Validators.required, Validators.min(1)] }),
    capacity_children: new FormControl(0, { nonNullable: true, validators: [Validators.min(0)] }),
    beds: new FormControl('', { nonNullable: true }),
    price_normal: new FormControl<number | null>(null, [Validators.required, Validators.min(0)]),
    price_weekend: new FormControl<number | null>(null),
    price_peak: new FormControl<number | null>(null),
    amenities: new FormControl('', { nonNullable: true }),
    total_units: new FormControl<number | null>(null),
    status: new FormControl('published', { nonNullable: true }),
  });

  ngOnInit() {
    this.destinationApi.getDestinations().subscribe({
      next: (d) => this.destinations.set(d),
      error: () => undefined,
    });
    this.load();
  }

  load() {
    this.loading.set(true);
    this.errorMessage.set('');
    this.hotelApi.ownerHotels().subscribe({
      next: (hotels) => {
        this.hotels.set(hotels);
        this.loading.set(false);
      },
      error: (e) => {
        this.loading.set(false);
        this.errorMessage.set(apiErrorMessage(e, 'Hotels could not be loaded.'));
      },
    });
    this.loadBookings();
  }

  loadBookings() {
    const filter = this.bookingFilter();
    this.hotelApi.ownerBookingRequests(filter || undefined).subscribe({
      next: (b) => this.bookings.set(b),
      error: () => this.errorMessage.set('Booking requests could not be loaded.'),
    });
  }

  onBookingFilter(event: Event) {
    this.bookingFilter.set((event.target as HTMLSelectElement).value as BookingStatus | '');
    this.loadBookings();
  }

  typeLabel(hotel: HotelDetail): string {
    return HOTEL_TYPE_LABELS[hotel.hotel_type] ?? 'Hotel';
  }

  statusLabel(status: BookingStatus): string {
    return BOOKING_STATUS_LABELS[status];
  }

  private done(message: string) {
    this.notice.set(message);
    this.load();
  }

  // ---------- Hotel add / edit ----------

  newHotel() {
    this.editingHotel.set(null);
    this.hotelForm.reset({ hotel_type: 'hotel' });
    this.showHotelForm.set(true);
  }

  editHotel(hotel: HotelDetail) {
    this.editingHotel.set(hotel.id);
    this.hotelForm.setValue({
      destination_id: hotel.destination_id,
      name: hotel.name,
      hotel_type: hotel.hotel_type,
      description: hotel.description ?? '',
      price_min: hotel.price_min,
      price_max: hotel.price_max,
      services: hotel.services ?? '',
      phone: hotel.phone ?? '',
      whatsapp: hotel.whatsapp ?? '',
      address: hotel.address ?? '',
      check_in_time: hotel.check_in_time ?? '',
      check_out_time: hotel.check_out_time ?? '',
      family_policy: hotel.family_policy ?? '',
      cancellation_policy: hotel.cancellation_policy ?? '',
    });
    this.showHotelForm.set(true);
    document.getElementById('hotel-form')?.scrollIntoView({ behavior: 'smooth' });
  }

  cancelHotelForm() {
    this.showHotelForm.set(false);
    this.editingHotel.set(null);
  }

  saveHotel() {
    if (this.savingHotel()) return;
    if (this.hotelForm.invalid) {
      this.hotelForm.markAllAsTouched();
      return;
    }
    const v = this.hotelForm.getRawValue();
    if ((v.price_max ?? 0) < (v.price_min ?? 0)) {
      this.errorMessage.set('The maximum price cannot be lower than the minimum price.');
      return;
    }
    const data: HotelForm = {
      destination_id: v.destination_id!,
      name: v.name.trim(),
      hotel_type: v.hotel_type,
      description: v.description.trim() || null,
      price_min: v.price_min!,
      price_max: v.price_max!,
      services: v.services.trim() || null,
      phone: v.phone.trim() || null,
      whatsapp: v.whatsapp.trim() || null,
      address: v.address.trim() || null,
      check_in_time: v.check_in_time.trim() || null,
      check_out_time: v.check_out_time.trim() || null,
      family_policy: v.family_policy.trim() || null,
      cancellation_policy: v.cancellation_policy.trim() || null,
      // Form mein na hone wale khaane purani value par rahein, mitein nahi.
      image_url: this.hotels().find((h) => h.id === this.editingHotel())?.image_url ?? null,
      star_category:
        this.hotels().find((h) => h.id === this.editingHotel())?.star_category ?? null,
      latitude: this.hotels().find((h) => h.id === this.editingHotel())?.latitude ?? null,
      longitude:
        this.hotels().find((h) => h.id === this.editingHotel())?.longitude ?? null,
    };
    const id = this.editingHotel();
    this.savingHotel.set(true);
    const request = id === null
      ? this.hotelApi.ownerCreateHotel(data)
      : this.hotelApi.ownerUpdateHotel(id, data);
    request.subscribe({
      next: () => {
        this.savingHotel.set(false);
        this.cancelHotelForm();
        this.done(
          id === null
            ? 'Hotel added. An admin will verify and publish it, then it will appear on the public site.'
            : 'Hotel updated.',
        );
      },
      error: (e) => {
        this.savingHotel.set(false);
        this.errorMessage.set(apiErrorMessage(e, 'The hotel could not be saved.'));
      },
    });
  }

  // ---------- Rooms ----------

  newRoom(hotel: HotelDetail) {
    this.roomHotelId.set(hotel.id);
    this.editingRoom.set(null);
    this.roomForm.reset({ capacity_adults: 2, capacity_children: 0, status: 'published' });
  }

  editRoom(hotel: HotelDetail, room: HotelRoom) {
    this.roomHotelId.set(hotel.id);
    this.editingRoom.set(room.id);
    this.roomForm.setValue({
      name: room.name,
      capacity_adults: room.capacity_adults,
      capacity_children: room.capacity_children,
      beds: room.beds ?? '',
      price_normal: room.price_normal,
      price_weekend: room.price_weekend,
      price_peak: room.price_peak,
      amenities: room.amenities ?? '',
      total_units: room.total_units,
      status: room.status,
    });
  }

  cancelRoomForm() {
    this.roomHotelId.set(null);
    this.editingRoom.set(null);
  }

  saveRoom() {
    if (this.savingRoom()) return;
    const hotelId = this.roomHotelId();
    if (hotelId === null || this.roomForm.invalid) {
      this.roomForm.markAllAsTouched();
      return;
    }
    const v = this.roomForm.getRawValue();
    const data: RoomForm = {
      name: v.name.trim(),
      capacity_adults: v.capacity_adults,
      capacity_children: v.capacity_children,
      beds: v.beds.trim() || null,
      price_normal: v.price_normal!,
      price_weekend: v.price_weekend,
      price_peak: v.price_peak,
      amenities: v.amenities.trim() || null,
      total_units: v.total_units,
      status: v.status,
      sort_order:
        this.hotels()
          .flatMap((h) => h.rooms)
          .find((r) => r.id === this.editingRoom())?.sort_order ?? 0,
    };
    const roomId = this.editingRoom();
    this.savingRoom.set(true);
    const request = roomId === null
      ? this.hotelApi.ownerCreateRoom(hotelId, data)
      : this.hotelApi.ownerUpdateRoom(hotelId, roomId, data);
    request.subscribe({
      next: () => {
        this.savingRoom.set(false);
        this.cancelRoomForm();
        this.done(roomId === null ? 'Room added.' : 'Room updated.');
      },
      error: (e) => {
        this.savingRoom.set(false);
        this.errorMessage.set(apiErrorMessage(e, 'The room could not be saved.'));
      },
    });
  }

  deleteRoom(hotel: HotelDetail, room: HotelRoom) {
    if (!confirm(`Delete "${room.name}"? Past booking requests will be kept safe.`)) return;
    this.hotelApi.ownerDeleteRoom(hotel.id, room.id).subscribe({
      next: () => this.done('Room deleted.'),
      error: (e) => this.errorMessage.set(apiErrorMessage(e, 'The room could not be deleted.')),
    });
  }

  // ---------- Booking decisions ----------

  decide(booking: BookingRequest, status: 'confirmed' | 'rejected' | 'cancelled') {
    const labels = { confirmed: 'confirm', rejected: 'reject', cancelled: 'cancel' };
    const note = prompt(
      `${labels[status][0].toUpperCase() + labels[status].slice(1)} ${booking.guest_name}’s request?\nNote for the guest (optional):`,
      '',
    );
    if (note === null) return;
    this.deciding.set(booking.id);
    this.hotelApi.ownerDecideBooking(booking.id, status, note.trim() || undefined).subscribe({
      next: () => {
        this.deciding.set(null);
        this.done(`Request ${status}. Please also let the guest know by phone.`);
      },
      error: (e) => {
        this.deciding.set(null);
        this.errorMessage.set(apiErrorMessage(e, 'The decision could not be saved.'));
      },
    });
  }

  logout() {
    this.auth.logout();
    this.router.navigate(['/']);
  }
}
