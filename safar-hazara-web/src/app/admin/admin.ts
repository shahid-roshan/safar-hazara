import { Component, inject, OnInit, signal } from '@angular/core';
import { DatePipe } from '@angular/common';
import { FormControl, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';
import { Router } from '@angular/router';
import { DestinationApi, Destination } from '../destinations/destination-api';
import { Hotel } from '../destinations/hotel-api';
import { AdminApi, AdminReport, Stats, DestinationForm, HotelForm } from './admin-api';
import { AuthApi } from '../auth/auth-api';

interface ApiError {
  status?: number;
  error?: { detail?: string };
}

@Component({
  selector: 'app-admin',
  imports: [ReactiveFormsModule, DatePipe],
  templateUrl: './admin.html',
  styleUrl: './admin.css',
})
export class Admin implements OnInit {
  private adminApi = inject(AdminApi);
  private destinationApi = inject(DestinationApi);
  private auth = inject(AuthApi);
  private router = inject(Router);

  stats = signal<Stats | null>(null);
  destinations = signal<Destination[]>([]);
  hotels = signal<Hotel[]>([]);
  reports = signal<AdminReport[]>([]);
  message = signal('');
  errorMessage = signal('');
  editingDestination = signal<number | null>(null);
  editingHotel = signal<number | null>(null);

  destinationForm = new FormGroup({
    name: new FormControl('', { nonNullable: true, validators: [Validators.required, Validators.minLength(2)] }),
    slug: new FormControl('', {
      nonNullable: true,
      validators: [Validators.required, Validators.pattern(/^[a-z0-9-]+$/)],
    }),
    description: new FormControl('', { nonNullable: true, validators: [Validators.required, Validators.minLength(5)] }),
    latitude: new FormControl('', { nonNullable: true, validators: [Validators.required] }),
    longitude: new FormControl('', { nonNullable: true, validators: [Validators.required] }),
    best_season: new FormControl('', { nonNullable: true }),
    transport: new FormControl('', { nonNullable: true }),
    packing_tips: new FormControl('', { nonNullable: true }),
    local_tips: new FormControl('', { nonNullable: true }),
    image_url: new FormControl('', { nonNullable: true }),
  });

  hotelForm = new FormGroup({
    destination_id: new FormControl('', { nonNullable: true, validators: [Validators.required] }),
    name: new FormControl('', { nonNullable: true, validators: [Validators.required, Validators.minLength(2)] }),
    description: new FormControl('', { nonNullable: true }),
    price_min: new FormControl('', { nonNullable: true, validators: [Validators.required] }),
    price_max: new FormControl('', { nonNullable: true, validators: [Validators.required] }),
    services: new FormControl('', { nonNullable: true }),
    phone: new FormControl('', { nonNullable: true }),
    image_url: new FormControl('', { nonNullable: true }),
  });

  ngOnInit() {
    this.loadAll();
  }

  loadAll() {
    this.adminApi.stats().subscribe({
      next: (s) => this.stats.set(s),
      error: (e) => this.fail(e),
    });
    this.destinationApi.getDestinations().subscribe({
      next: (d) => this.destinations.set(d),
      error: () => this.errorMessage.set('Server se data nahi aaya. Backend chal raha hai?'),
    });
    this.adminApi.getAllHotels().subscribe({
      next: (h) => this.hotels.set(h),
      error: () => this.errorMessage.set('Server se data nahi aaya. Backend chal raha hai?'),
    });
    this.adminApi.getReports().subscribe({
      next: (r) => this.reports.set(r),
      error: (e) => this.fail(e),
    });
  }

  // 401 aaye to token khatam ho chuka hai - wapas login par bhejo
  private fail(err: ApiError) {
    if (err?.status === 401) {
      this.auth.logout();
      this.router.navigate(['/login']);
      return;
    }
    this.errorMessage.set(err?.error?.detail || 'Kuch ghalat ho gaya. Dobara koshish karein.');
  }

  private done(text: string) {
    this.message.set(text);
    this.errorMessage.set('');
    this.loadAll();
  }

  destinationName(id: number): string {
    return this.destinations().find((d) => d.id === id)?.name || '';
  }

  // ---------- Destinations ----------

  editDestination(d: Destination) {
    this.editingDestination.set(d.id);
    this.destinationForm.setValue({
      name: d.name,
      slug: d.slug,
      description: d.description,
      latitude: String(d.latitude),
      longitude: String(d.longitude),
      best_season: d.best_season ?? '',
      transport: d.transport ?? '',
      packing_tips: d.packing_tips ?? '',
      local_tips: d.local_tips ?? '',
      image_url: d.image_url ?? '',
    });
  }

  cancelDestinationEdit() {
    this.editingDestination.set(null);
    this.destinationForm.reset();
  }

  saveDestination() {
    if (this.destinationForm.invalid) {
      this.destinationForm.markAllAsTouched();
      return;
    }
    const v = this.destinationForm.getRawValue();
    const data: DestinationForm = {
      name: v.name,
      slug: v.slug,
      description: v.description,
      latitude: Number(v.latitude),
      longitude: Number(v.longitude),
      best_season: v.best_season || null,
      transport: v.transport || null,
      packing_tips: v.packing_tips || null,
      local_tips: v.local_tips || null,
      image_url: v.image_url || null,
    };
    const id = this.editingDestination();
    const request =
      id === null
        ? this.adminApi.createDestination(data)
        : this.adminApi.updateDestination(id, data);
    request.subscribe({
      next: () => {
        this.cancelDestinationEdit();
        this.done(id === null ? 'Jagah add ho gayi.' : 'Jagah update ho gayi.');
      },
      error: (e) => this.fail(e),
    });
  }

  deleteDestination(d: Destination) {
    if (!confirm(`"${d.name}" delete karein? Us ke hotels aur reports bhi delete ho jayenge.`)) {
      return;
    }
    this.adminApi.deleteDestination(d.id).subscribe({
      next: () => this.done('Jagah delete ho gayi.'),
      error: (e) => this.fail(e),
    });
  }

  // ---------- Hotels ----------

  editHotel(h: Hotel) {
    this.editingHotel.set(h.id);
    this.hotelForm.setValue({
      destination_id: String(h.destination_id),
      name: h.name,
      description: h.description ?? '',
      price_min: String(h.price_min),
      price_max: String(h.price_max),
      services: h.services ?? '',
      phone: h.phone ?? '',
      image_url: h.image_url ?? '',
    });
  }

  cancelHotelEdit() {
    this.editingHotel.set(null);
    this.hotelForm.reset();
  }

  saveHotel() {
    if (this.hotelForm.invalid) {
      this.hotelForm.markAllAsTouched();
      return;
    }
    const v = this.hotelForm.getRawValue();
    const data: HotelForm = {
      destination_id: Number(v.destination_id),
      name: v.name,
      description: v.description || null,
      price_min: Number(v.price_min),
      price_max: Number(v.price_max),
      services: v.services || null,
      phone: v.phone || null,
      image_url: v.image_url || null,
    };
    const id = this.editingHotel();
    const request = id === null ? this.adminApi.createHotel(data) : this.adminApi.updateHotel(id, data);
    request.subscribe({
      next: () => {
        this.cancelHotelEdit();
        this.done(id === null ? 'Hotel add ho gaya.' : 'Hotel update ho gaya.');
      },
      error: (e) => this.fail(e),
    });
  }

  deleteHotel(h: Hotel) {
    if (!confirm(`"${h.name}" delete karein?`)) {
      return;
    }
    this.adminApi.deleteHotel(h.id).subscribe({
      next: () => this.done('Hotel delete ho gaya.'),
      error: (e) => this.fail(e),
    });
  }

  // ---------- Reports ----------

  deleteReport(r: AdminReport) {
    if (!confirm('Yeh road report delete karein?')) {
      return;
    }
    this.adminApi.deleteReport(r.id).subscribe({
      next: () => this.done('Report delete ho gayi.'),
      error: (e) => this.fail(e),
    });
  }

  logout() {
    this.auth.logout();
    this.router.navigate(['/']);
  }
}
