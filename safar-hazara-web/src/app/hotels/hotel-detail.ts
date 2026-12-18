import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { DatePipe, DecimalPipe } from '@angular/common';
import { FormControl, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { AuthApi } from '../auth/auth-api';
import {
  BOOKING_STATUS_LABELS,
  BookingRequest,
  HOTEL_TYPE_LABELS,
  HotelApi,
  HotelDetail,
  HotelRoom,
} from './hotel-api';
import { Reviews } from '../community/reviews';
import { FavouriteButton } from '../community/favourite-button';
import { NotificationBell } from '../community/notification-bell';
import { ratingLabel } from '../community/community-api';
import { HotelPhoto, hotelPhotos } from './hotel-photos';
import { Icon } from '../shared/icon';
import { apiErrorMessage } from '../shared/error-message';
import { isoDate } from '../shared/date';

// Hotel detail: kamray indicative qeematon ke saath, aur booking request
// form. Request pakki booking nahi — hotel confirm karega, payment
// hotel par hogi. Ye baat form ke upar saaf likhi hai.
@Component({
  selector: 'app-hotel-detail',
  imports: [Icon, RouterLink, DecimalPipe, DatePipe, ReactiveFormsModule, Reviews, FavouriteButton, NotificationBell],
  templateUrl: './hotel-detail.html',
  styleUrls: ['./hotels-shared.css', './hotel-detail.css'],
})
export class HotelDetailPage implements OnInit {
  private hotelApi = inject(HotelApi);
  private auth = inject(AuthApi);
  private route = inject(ActivatedRoute);

  currentUser = this.auth.currentUser;

  ratingText(h: HotelDetail): string {
    return ratingLabel(h.rating_average, h.rating_count);
  }
  hotel = signal<HotelDetail | null>(null);
  selectedPhoto = signal(0);

  // Hotel ki asal tasaveer ki gallery; tasdeeq shuda tasveer na ho to
  // jagah ki tasveer (API image_url) ek hi rehti hai.
  photos = computed<HotelPhoto[]>(() => {
    const h = this.hotel();
    if (!h) return [];
    const own = hotelPhotos(h.name);
    return own.length ? own : [{ src: h.image_url || '/naran.jpg', srcset: '' }];
  });

  hasOwnPhotos = computed(() => {
    const h = this.hotel();
    return !!h && hotelPhotos(h.name).length > 0;
  });

  currentPhoto = computed<HotelPhoto | null>(
    () => this.photos()[this.selectedPhoto()] ?? this.photos()[0] ?? null,
  );
  loading = signal(true);
  errorMessage = signal('');
  submitting = signal(false);
  submitError = signal('');
  submitted = signal<BookingRequest | null>(null);

  today = isoDate(0);

  form = new FormGroup({
    room_id: new FormControl<number | null>(null),
    check_in: new FormControl(isoDate(7), { nonNullable: true, validators: [Validators.required] }),
    check_out: new FormControl(isoDate(9), { nonNullable: true, validators: [Validators.required] }),
    guests: new FormControl(2, { nonNullable: true, validators: [Validators.required, Validators.min(1), Validators.max(50)] }),
    rooms_requested: new FormControl(1, { nonNullable: true, validators: [Validators.required, Validators.min(1), Validators.max(20)] }),
    guest_name: new FormControl('', { nonNullable: true, validators: [Validators.required, Validators.minLength(2)] }),
    guest_phone: new FormControl('', {
      nonNullable: true,
      validators: [Validators.required, Validators.pattern(/^\+?[0-9][0-9\s-]{6,18}$/)],
    }),
    guest_email: new FormControl('', { nonNullable: true, validators: [Validators.email] }),
    message: new FormControl('', { nonNullable: true, validators: [Validators.maxLength(1000)] }),
  });

  // Form ki halat signal mein, taake andaza (estimate) foran badle.
  private formTick = signal(0);

  nights = computed(() => {
    this.formTick();
    const { check_in, check_out } = this.form.getRawValue();
    const ms = Date.parse(check_out) - Date.parse(check_in);
    return Number.isFinite(ms) ? Math.round(ms / 86400000) : 0;
  });

  selectedRoom = computed<HotelRoom | null>(() => {
    this.formTick();
    const roomId = this.form.getRawValue().room_id;
    return this.hotel()?.rooms.find((r) => r.id === roomId) ?? null;
  });

  estimate = computed(() => {
    this.formTick();
    const hotel = this.hotel();
    if (!hotel || this.nights() <= 0) return null;
    const perNight = this.selectedRoom()?.price_normal ?? hotel.price_min;
    return perNight * this.nights() * this.form.getRawValue().rooms_requested;
  });

  ngOnInit() {
    this.form.valueChanges.subscribe(() => this.formTick.update((n) => n + 1));
    const user = this.currentUser();
    if (user) {
      this.form.patchValue({
        guest_name: user.name ?? '',
        guest_phone: user.phone ?? '',
        guest_email: user.email ?? '',
      });
    }
    this.load();
  }

  load() {
    const id = Number(this.route.snapshot.paramMap.get('id'));
    if (!Number.isInteger(id) || id <= 0) {
      this.loading.set(false);
      this.errorMessage.set('This hotel was not found.');
      return;
    }
    this.loading.set(true);
    this.errorMessage.set('');
    this.hotelApi.getHotel(id).subscribe({
      next: (hotel) => {
        this.hotel.set(hotel);
        this.selectedPhoto.set(0);
        this.loading.set(false);
        if (hotel.rooms.length === 1) {
          this.form.patchValue({ room_id: hotel.rooms[0].id });
        }
      },
      error: (e) => {
        this.loading.set(false);
        this.errorMessage.set(
          e?.status === 404
            ? 'This hotel was not found.'
            : 'The hotel could not be loaded. The server could not be reached.',
        );
      },
    });
  }

  typeLabel(hotel: HotelDetail): string {
    return HOTEL_TYPE_LABELS[hotel.hotel_type] ?? 'Hotel';
  }

  servicesList(hotel: HotelDetail): string[] {
    return (hotel.services ?? '').split(',').map((s) => s.trim()).filter(Boolean);
  }

  amenitiesList(room: HotelRoom): string[] {
    return (room.amenities ?? '').split(',').map((s) => s.trim()).filter(Boolean);
  }

  chooseRoom(room: HotelRoom) {
    this.form.patchValue({ room_id: room.id });
    document.getElementById('booking')?.scrollIntoView({ behavior: 'smooth' });
  }

  statusLabel(status: BookingRequest['status']): string {
    return BOOKING_STATUS_LABELS[status];
  }

  submit() {
    const hotel = this.hotel();
    if (!hotel || this.submitting()) return;
    this.submitError.set('');
    if (this.form.getRawValue().check_in < this.today) {
      this.submitError.set('Check-in cannot be before today.');
      return;
    }
    if (this.nights() <= 0) {
      this.submitError.set('Check-out must be after check-in.');
      return;
    }
    if (this.form.invalid) {
      this.form.markAllAsTouched();
      this.submitError.set('Some fields in the form need fixing — look for the red marks.');
      return;
    }
    const v = this.form.getRawValue();
    this.submitting.set(true);
    this.hotelApi
      .createBookingRequest(hotel.id, {
        room_id: v.room_id ? Number(v.room_id) : null,
        guest_name: v.guest_name.trim(),
        guest_phone: v.guest_phone.trim(),
        guest_email: v.guest_email.trim() || null,
        check_in: v.check_in,
        check_out: v.check_out,
        guests: v.guests,
        rooms_requested: v.rooms_requested,
        message: v.message.trim() || null,
      })
      .subscribe({
        next: (booking) => {
          this.submitting.set(false);
          this.submitted.set(booking);
          document.getElementById('booking')?.scrollIntoView({ behavior: 'smooth' });
        },
        error: (e) => {
          this.submitting.set(false);
          this.submitError.set(
            apiErrorMessage(
              e,
              'The request was not sent. Please try again or call the hotel.',
            ),
          );
        },
      });
  }

  newRequest() {
    this.submitted.set(null);
    this.submitError.set('');
  }
}
